from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import hashlib
import re
import select
import socket
import sys
import threading
import time
import urllib.parse
import uuid

from .capacity import STANDARD_CONCURRENCY
from .schema_guard import validate_instances
from .execution_budget import Budget, scope, timed

from . import __version__, providers, transcription
from .contract import validate, for_model, drop_undeclared, heal_json, provider_allows, PROVIDER_NAMES, PROVIDER_SLUGS
from .errors import BridgeError
from .limits import MAX_REQUEST_BYTES
from .pricing import Catalog, combine_usage
from .model_catalog import ModelCatalog
from .decision_contract import DecisionSpec, strict_loads, validate as validate_decisions
from .decisions import answer as decision_answer

# Failures raised before a candidate model produced usage; only these move to the next `models` entry (D-52).
FALLBACK_ERRORS = {'provider_authentication', 'rate_limit_exceeded', 'model_not_found', 'pricing_unavailable',
    'cli_missing', 'provider_unavailable', 'codex_profile_unavailable', 'codex_context_unavailable',
    'session_isolation', 'profile_isolation'}
# D-65: the documented remedy is changing the prompt, not asking another model.
NO_FALLBACK_REFUSALS = {'reasoning_extraction', 'general_harms'}


# D-66: these break the whole source, so a device default on the same source would fail the same way.
SOURCE_ERRORS = {'provider_authentication', 'cli_missing', 'session_isolation', 'profile_isolation'}


def can_fall_back(error, spec, target):
    if spec.device_fallback and error.category in SOURCE_ERRORS and target['provider'] == spec.model['provider']:
        return False
    return (error.category in FALLBACK_ERRORS
            or error.category == 'content_refusal' and error.refusal not in NO_FALLBACK_REFUSALS)


def empty_answer(spec, text):
    """A Claude text answer with nothing in it (D-70); JSON formats already fail their own validation."""
    return spec.model['provider'] == 'claude' and spec.format == 'text' and not spec.schema and not text.strip()


OPENROUTER_GETS = {'/api/v1/generation', '/api/v1/key', '/api/v1/tools'}
ENDPOINTS_PATH = re.compile(r'/api/v1/models/([A-Za-z0-9][A-Za-z0-9_.-]{0,63})/([A-Za-z0-9][A-Za-z0-9_.:-]{0,127})/endpoints')


def request_protocol(body):
    """Request kind of a shared endpoint (jobs, preflight), told apart by body shape."""
    if transcription.is_body(body):return 'transcription'
    return 'decisions' if isinstance(body,dict) and ('state' in body or 'questions' in body) else 'chat'


def ignored_header(names):
    """Comma list of dropped field names, bounded for the relay's 200-character header allowlist."""
    value = ''
    for name in names:
        candidate = (value + ',' + name) if value else name
        if len(candidate) > 196:
            return value + ',...'
        value = candidate
    return value


@dataclass
class Task:
    id: str
    key_id: str
    created: float
    done: threading.Event = field(default_factory=threading.Event)
    cancel: threading.Event = field(default_factory=threading.Event)
    result: dict | None = None
    error: BridgeError | None = None
    completed: float | None = None
    pricing_headers: dict = field(default_factory=dict)
    deadline: float | None = None
    protocol: str = "chat"
    usage: dict | None = None
    cache_discount: float | None = None
    calls_started: int = 0
    calls_completed: int = 0
    refused: bool = False  # A classifier declined at least one call (D-65).
    budget: Budget | None = None
    phase: str = 'validating'
    enqueued: float | None = None
    disconnected: object = None
    routing: dict = field(default_factory=dict)
    synchronous: bool = True
    key_profile: object = None  # The caller key's isolated CLI profile.


class Runtime:
    def __init__(self,store,runner=None,pricing=None,model_catalog=None,*,max_workers=None,max_pending=None,transcriber=None):
        self.store=store
        self.runner=runner or providers.infer
        self.pricing=pricing or Catalog(store.directory)
        self.models=model_catalog or ModelCatalog(store)
        self.status_reads=providers.StatusReads()
        self.launch_pacer=providers.LaunchPacer()
        workers=store.get('inference_workers') if max_workers is None else max_workers
        pending=store.get('inference_pending') if max_pending is None else max_pending
        self.validate_capacity(workers,pending)
        self.max_workers,self.max_pending=workers,pending
        self.slots=threading.BoundedSemaphore(pending)
        self.lock=threading.RLock()
        self.condition=threading.Condition(self.lock)
        self.waiting=deque()
        self.worker_threads=[]
        self.running_tasks=0
        self.stop_event=threading.Event()
        self.tasks={}
        self.rate=defaultdict(deque)
        self.stopped=False
        self.transcriber=transcriber or transcription.run
        resident=store.get('inference_resident')
        self.validate_resident(resident,workers)
        if resident and sys.platform != 'darwin':
            raise ValueError('Resident CLI currently requires macOS.')
        # A prewarmed CLI would start before the caller's key is known, so it could
        # not live in that key's isolated profile. Per-key profiles therefore run
        # every Codex root cold (still counted by the pool); a stored resident
        # setting is kept but not applied.
        resident=0
        self.cli_pool=None
        if runner is None:
            from .warm_pool import SingleUsePool
            from .warm_runtime import CodexResource
            from .inference_profile import resident_profiles
            self.cli_pool=SingleUsePool(lambda cancel,deadline,**owner: CodexResource(store,cancel,deadline,**owner),
                lambda:providers.auth_generation('codex',store),target=resident,limit=workers,
                paused=not store.get('accepting'),refill_allowed=self._can_refill,
                profile_factory=lambda cancel,deadline,profile,**owner: (CodexResource(store,cancel,deadline,**owner)
                    if profile == 'standard' else CodexResource(store,cancel,deadline,profile=profile,**owner)),
                resident_profiles=lambda:resident_profiles(store,self.stop_event))
        self.monitor=threading.Thread(target=self._monitor,daemon=True,name='bridge-queue-monitor')
        self.monitor.start()

    def _can_refill(self):
        with self.lock:
            return (not self.stopped and not self.waiting and self.running_tasks<self.max_workers
                    and not any(t.phase=='validating' for t in self.tasks.values()))

    @staticmethod
    def validate_capacity(workers,pending):
        if type(workers) is not int or not 1<=workers<=STANDARD_CONCURRENCY:
            raise ValueError('inference_workers must be an integer from 1 to 64.')
        if type(pending) is not int or not workers<=pending<=STANDARD_CONCURRENCY:
            raise ValueError('inference_pending must be an integer between workers and 64.')

    @staticmethod
    def validate_resident(resident,workers):
        if type(resident) is not int or not 0<=resident<=workers:
            raise ValueError('Require integer 0 <= inference_resident <= inference_workers.')

    def capacity(self):
        with self.lock:
            return {'max_concurrent_requests':self.max_pending,'max_execution_workers':self.max_workers,
                    'queued_requests':sum(t.phase in {'validating','queued'} for t in self.tasks.values()),
                    'running_requests':sum(t.phase=='running' for t in self.tasks.values()),
                    'shared_provider_capacity':True,
                    'transcription':self.transcription_state(),
                    'relay_transport': self.relay.snapshot() if getattr(self,'relay',None) else None,
                    'claude_metadata_rechecks': self.status_reads.snapshot(),
                    'warm_pool':self.cli_pool.snapshot() if self.cli_pool else {'resident_target':0,'idle':0,'total':0},
                    # Per-key CLI profiles: no key-less prewarmed CLI on any platform.
                    'warm_supported_providers':[]}

    def transcription_state(self):
        with self.lock:
            pending=sum(t.protocol=='transcription' and not t.done.is_set() for t in self.tasks.values())
        return {'available':self.transcriber is not transcription.run or transcription.component(self.store.directory) is not None,
                'model':transcription.MODEL,'pending':pending,'max_pending':transcription.MAX_PENDING}

    def capabilities(self,caller,refresh=False):
        """Chat models plus the transcription engine, which has no provider or list price."""
        state=self.transcription_state()
        return {**self.models.capabilities(caller,refresh=refresh),
                'transcription':{'model':state['model'],'available':state['available'],'diarization':True,
                                 'max_speakers':8,'max_seconds':transcription.MAX_SECONDS,
                                 'max_sync_seconds':transcription.MAX_SYNC_SECONDS}}

    def configure_capacity(self,workers,pending,resident=None):
        self.validate_capacity(workers,pending)
        if resident is None:resident=self.store.get('inference_resident')
        self.validate_resident(resident,workers)
        if resident and sys.platform!='darwin':raise ValueError('Resident CLI requires macOS.')
        if resident:raise ValueError('Per-key CLI profiles cannot prewarm a CLI before the caller key is known.')
        with self.condition:
            if self.stopped or self.store.get('accepting') or any(not t.done.is_set() for t in self.tasks.values()):
                raise ValueError('Pause and drain before changing inference capacity.')
            if self.cli_pool:
                self.cli_pool.pause()
                with self.cli_pool.condition:
                    until=time.monotonic()+4
                    while self.cli_pool.entries and time.monotonic()<until:
                        self.cli_pool.condition.wait(.05)
                    if self.cli_pool.entries:raise ValueError('CLI pool has not drained.')
            # No outstanding reservation: settings and live limits change together.
            previous=(self.cli_pool.target,self.cli_pool.limit) if self.cli_pool else None
            try:
                with self.store.lock,self.store.db:
                    self.store.db.executemany('insert or replace into settings values (?,?)',
                        [('inference_workers',json.dumps(workers)),('inference_pending',json.dumps(pending)),('inference_resident',json.dumps(resident))])
                    if self.cli_pool:self.cli_pool.configure(resident,workers)
            except BaseException:
                if self.cli_pool and (self.cli_pool.target,self.cli_pool.limit)!=previous:
                    self.cli_pool.configure(*previous)
                raise
            self.max_workers,self.max_pending=workers,pending
            self.slots=threading.BoundedSemaphore(pending)
            self.condition.notify_all()

    def _runnable(self):
        """Oldest request that may start now. The GPU takes one transcription at a time (D-63);
        later ones stay queued without holding an execution slot, so other requests pass them."""
        if self.running_tasks>=self.max_workers:return None
        gpu_busy=any(t.phase=='running' and t.protocol=='transcription' for t in self.tasks.values())
        return next((item for item in self.waiting if not (gpu_busy and item[0].protocol=='transcription')),None)

    def _worker(self):
        while True:
            with self.condition:
                while not self.stopped and (item:=self._runnable()) is None:
                    self.condition.wait()
                if self.stopped:return
                self.waiting.remove(item);task,spec=item;item=None
                task.phase='running'
                self.running_tasks+=1
                task.budget.timings['queue_wait_ms']=time.monotonic()-task.enqueued
            self.execute(task,spec)
            # Idle workers must not retain a caller's previous spec/result.
            task=spec=None

    def _monitor(self):
        while not self.stop_event.wait(.05):
            if self.cli_pool and not self.stopped:
                try:
                    if self.store.get('accepting'):
                        if self.cli_pool.paused and not self.cli_pool.stop_event.is_set():self.cli_pool.resume()
                    elif not self.cli_pool.paused:self.cli_pool.pause()
                except Exception:
                    # Pool cleanup quarantines its slot and fails closed. Keep
                    # monitoring request cancellation/deadlines independently.
                    pass
            with self.condition:
                for task in list(self.tasks.values()):
                    if task.done.is_set():continue
                    if task.disconnected:
                        try:
                            if task.disconnected():task.cancel.set()
                        except (OSError,ValueError):task.cancel.set()
                    if task.phase!='queued':continue
                    try:self.check_execution(task,task.deadline)
                    except BridgeError as error:
                        self._fail(task,error)

    def _finish(self,task,**terminal):
        with self.condition:
            if task.done.is_set():return
            if task.enqueued is not None and task.phase=='queued':
                task.budget.timings['queue_wait_ms']=time.monotonic()-task.enqueued
                self.waiting=deque((t,s) for t,s in self.waiting if t is not task)
            task.budget.timings['total_ms']=time.monotonic()-task.budget.started
            try:
                self.store.update_request(task.id,**task.routing,**task.budget.metadata(),**terminal)
            except Exception:
                # A failed receipt write must neither strand capacity nor report
                # success. Keep durable billing as-is; never replay this request.
                task.error=BridgeError(503,'metadata_unavailable','無法保存工作終態；請查詢原收據，勿自動重送。')
                task.result=None
            if task.phase=='running':self.running_tasks-=1
            task.phase='done';task.disconnected=None
            task.completed=time.time();task.done.set();self.slots.release()
            if self.stopped:self.condition.notify_all()
            else:self.condition.notify(1)

    def _fail(self,task,error,*,rejected=False):
        # Store a fresh diagnostic: a raised exception's traceback retains caller frames.
        task.error=BridgeError(error.status,error.category,error.message,error.parameter,error.refusal)
        self._finish(task,status='rejected' if rejected else 'cancelled' if error.category=='cancelled' else 'failed',
            http_status=error.status,error_code=error.category,finished_ts=time.time())

    def authorize(self,header):
        token=header[7:] if header.startswith("Bearer ") else ""
        caller=self.store.authenticate(token)
        if caller is None: raise BridgeError(401,"authentication","Key 無效或已撤銷。")
        return caller

    def validate_request(self,body,caller,protocol,synchronous=True):
        if protocol=='transcription':
            spec=transcription.validate(body,synchronous)
            if not self.transcription_state()['available']:raise transcription.not_installed()
            return spec
        validator=validate_decisions if protocol=="decisions" else validate
        settings=self.store
        if isinstance(body,dict) and body.get("model") in (None,"auto","openrouter/auto") and not body.get("models"):
            # D-59: an omitted/auto model uses the owner's default only while the accounts can use it.
            try: default=self.models.default_model(caller["providers"])
            except Exception: default=None
            if default and default!=self.store.get("default_model"):
                store=self.store
                class DefaultSettings:
                    def get(self,name): return default if name=="default_model" else store.get(name)
                settings=DefaultSettings()
        try: return self.with_device_fallback(self.route(validator(body,settings,caller)),body,caller)
        except BridgeError as error:
            if error.category!="model_not_found": raise
        # Discovered native IDs can be called without mutating the owner's model registry.
        registered=self.store.get('models')
        merged=registered+[m for m in self.models.routing_models(caller) if not any(r['id']==m['id'] for r in registered)]
        base=settings
        class RoutingSettings:
            def get(self,name): return merged if name=='models' else base.get(name)
        return self.with_device_fallback(self.route(validator(body,RoutingSettings(),caller)),body,caller)

    def route(self,spec):
        """Apply OpenRouter provider preferences to the candidate models (D-52)."""
        if isinstance(spec,DecisionSpec) or not spec.provider_preferences:return spec
        candidates=[m for m in [spec.model,*spec.fallbacks] if self.allowed(m,spec.provider_preferences)]
        if not candidates:
            raise BridgeError(404,'no_endpoints_found','沒有符合 provider 偏好的模型端點。','provider')
        spec.model,spec.fallbacks=candidates[0],candidates[1:]
        return spec

    def allowed(self,model,preferences):
        rates=None
        if preferences.get('max_price'):
            try:rates=self.pricing.quote(model).pricing
            except BridgeError:pass  # Pricing failure is reported at execution, before inference.
        return provider_allows(model,preferences,rates)

    def with_device_fallback(self,spec,body,caller):
        """Add the owner's default for this source when the caller chose no `models` (D-66).
        Runs after route(), so it never stands in for a model the caller's preferences excluded."""
        if isinstance(spec,DecisionSpec) or body.get('models') is not None:return spec
        preferences=spec.provider_preferences or {}
        if preferences.get('allow_fallbacks') is False:return spec
        wanted=self.store.get('default_fallbacks').get(spec.model['provider'])
        target=next((m for m in self.store.get('models') if m['id']==wanted),None)
        if (target and target['id']!=spec.model['id'] and target['provider'] in caller['providers']
                and self.allowed(target,preferences)):
            spec.fallbacks,spec.device_fallback=[target],True
        return spec

    def run_chat(self,task,spec,quote,deadline,generation):
        """Run the chat spec, moving to the next `models` entry only before any usage exists (D-52),
        or after a safety classifier declined the content (D-65). The list is the caller's, or the
        owner's single default for the source (D-66)."""
        fallbacks=list(spec.fallbacks)
        primary=spec.model
        spec=for_model(spec,spec.model)
        while True:
            before=task.usage
            try:
                text,usage,finish=self.run_call(task,spec,quote,deadline,generation)
                if empty_answer(spec,text):
                    # D-70: the model stopped after thinking. Ask once more; both calls are billed.
                    text,usage,finish=self.run_call(task,spec,quote,deadline,generation)
                    if empty_answer(spec,text):
                        raise BridgeError(502,'empty_response','模型兩次都沒有回傳任何文字。可稍後重試，或改用其他模型。')
                return text,usage,finish,spec,quote,generation
            except BridgeError as error:
                if not fallbacks or not can_fall_back(error,spec,fallbacks[0]) or task.usage is not before:
                    if spec.model is not primary:
                        # The caller's except block observes the primary model only.
                        self.models.observe(spec.model,task.protocol,generation,error,key_profile=task.key_profile)
                        error.observed=True
                    raise
                self.models.observe(spec.model,task.protocol,generation,error,key_profile=task.key_profile)
            spec=for_model(spec,fallbacks.pop(0))
            task.routing.update(model=spec.model['id'],provider=spec.model['provider'])
            self.store.update_request(task.id,requested_model=primary['id'])
            generation=self.models.key_generation(spec.model['provider'],task.key_profile)
            quote=self.pricing.quote(spec.model)

    def preflight(self,body,caller,deadline=None):
        protocol=request_protocol(body)
        if self.stopped or not self.store.get("accepting"):
            raise BridgeError(503,"device_paused","服務目前暫停接單。")
        with self.lock:
            if sum(not t.done.is_set() for t in self.tasks.values())>=self.max_pending:
                raise BridgeError(429,"queue_full","同時推論已達裝置容量。")
        seconds=min(90,self.store.get('timeout_s'),(deadline-time.time()) if deadline else 90)
        budget=Budget(time.monotonic()+seconds,threading.Event())
        with scope(budget):
            budget.check()
            spec=self.validate_request(body,caller,protocol)
            budget.check()
        return spec

    def submit(self,body,caller,input_bytes,request_id=None,deadline=None,protocol="chat",*,synchronous=True,disconnected=None):
        with self.lock:
            if self.stopped or not self.store.get("accepting"):
                raise BridgeError(503,"device_paused","本機目前暫停接單。")
            self.cleanup()
            if request_id:
                try: request_id=str(uuid.UUID(request_id))
                except (ValueError,TypeError): raise BridgeError(400,"invalid_request","請求識別碼無效。") from None
                digest=hashlib.sha256((caller["id"]+protocol+json.dumps(body,sort_keys=protocol!="decisions",separators=(",",":"))).encode()).hexdigest()
                with self.store.lock:
                    row=self.store.db.execute("select id,request_digest from requests where key_id=? and client_request_id=?",(caller["id"],request_id)).fetchone()
                if row:
                    if row["request_digest"]!=digest:raise BridgeError(409,"request_conflict","請求識別碼已用於其他內容。")
                    task=self.tasks.get(row["id"])
                    if task:return task
                    raise BridgeError(409,"request_already_processed","請求已受理，不會重新執行。")
            if protocol=='transcription' and self.transcription_state()['pending']>=transcription.MAX_PENDING:
                raise BridgeError(429,"queue_full","等待轉錄的工作已滿，請稍後再試。")
            now=time.monotonic(); history=self.rate[caller["id"]]
            while history and history[0]<now-60: history.popleft()
            if len(history)>=caller["rpm"]: raise BridgeError(429,"rate_limit_exceeded","這把 Key 已達每分鐘上限。")
            if not self.slots.acquire(blocking=False): raise BridgeError(429,"queue_full","同時推論已達裝置容量。")
            rid=uuid.uuid4().hex
            limit=transcription.TIMEOUT_SECONDS if protocol=='transcription' else self.store.get('timeout_s')
            seconds=min(limit,90 if synchronous else float('inf'))
            fixed_deadline=min(deadline if deadline is not None else float('inf'),time.time()+seconds)
            task=Task(rid,caller['id'],time.time(),deadline=fixed_deadline,protocol=protocol,disconnected=disconnected,
                      synchronous=synchronous,key_profile=self.key_profile(caller))
            task.budget=Budget(time.monotonic()+max(0,fixed_deadline-time.time()),task.cancel)
            try:
                self.store.insert_request({"id":rid,"key_id":caller["id"],
                    "created_ts":task.created,"status":"queued","input_bytes":input_bytes,"protocol":protocol,
                    "question_count":0,
                    "calls_started":0,"calls_completed":0,"billing_complete":1},(request_id,digest) if request_id else None)
                self.tasks[rid]=task
            except Exception:
                self.tasks.pop(rid,None); self.slots.release(); raise
        try:
            with scope(task.budget),timed('validation_ms'):
                task.budget.check()
                spec=self.validate_request(body,caller,protocol,synchronous)
                self.check_execution(task,task.deadline)
            with self.condition:
                # stop() can race the validation thread after its last check.
                self.check_execution(task,task.deadline)
                now=time.monotonic();history=self.rate[caller['id']]
                while history and history[0]<now-60:history.popleft()
                if len(history)>=caller['rpm']:
                    raise BridgeError(429,'rate_limit_exceeded','這把 Key 已達每分鐘上限。')
                history.append(now)
                task.routing=({'model':transcription.MODEL,'provider':transcription.PROVIDER} if protocol=='transcription' else
                    {'model':spec.model['id'],'provider':spec.model['provider'],
                     'question_count':len(spec.questions) if isinstance(spec,DecisionSpec) else 0})
                task.enqueued=time.monotonic();task.phase='queued'
                self.waiting.append((task,spec))
                needed=min(self.max_workers,sum(t.phase in {'queued','running'} for t in self.tasks.values()))
                while len(self.worker_threads)<needed:
                    thread=threading.Thread(target=self._worker,
                        daemon=True,name='bridge-inference-'+str(len(self.worker_threads)))
                    thread.start();self.worker_threads.append(thread)
                self.condition.notify(1)
        except BridgeError as error:
            self._fail(task,error,rejected=error.status not in {408,499})
            if error.status not in {408,499}:
                error.recorded=True
                raise
        except Exception:
            self._fail(task,BridgeError(500,'server','服務無法受理此請求。'))
            raise
        return task

    def check_execution(self,task,deadline):
        if task.cancel.is_set() or self.stopped: raise BridgeError(499,"cancelled","請求已取消。")
        task.budget.check()
        with self.store.lock:
            key=self.store.db.execute("select revoked_ts from api_keys where id=?",(task.key_id,)).fetchone()
        if key is None or key[0] is not None: raise BridgeError(401,"authentication","Key 已撤銷。")

    def key_profile(self,caller):
        profile_id=caller.get('profile_id') if isinstance(caller,dict) else None
        return self.store.key_profile(profile_id) if profile_id else None

    def run_call(self,task,spec,quote,deadline,generation):
        self.check_execution(task,deadline)
        # Every key infers only inside its own profile (home, CLI state, workspace).
        spec.key_profile=task.key_profile
        if generation!=self.models.key_generation(spec.model['provider'],task.key_profile):
            raise BridgeError(503,'provider_authentication','推論期間登入或 CLI 設定已變更；不切換來源繼續執行。')
        store=self.store
        class DeadlineSettings:
            status_reads=self.status_reads
            launch_pacer=self.launch_pacer
            cli_pool=self.cli_pool
            def get(self,name):
                return max(.001,min(store.get(name),task.budget.remaining())) if name=="timeout_s" else store.get(name)
        task.calls_started+=1
        self.store.update_request(task.id,calls_started=task.calls_started,billing_complete=0)
        try:result=self.runner(spec,DeadlineSettings(),task.cancel)
        except BridgeError as error:
            if error.category=='content_refusal':
                # The declined call may have used tokens the CLI does not attribute; never claim complete billing.
                task.refused=True
                self.store.update_request(task.id,refusal_category=error.refusal,refused_model=spec.model['id'])
            raise
        text,usage,finish=result[:3]
        if len(result)==4 and result[3]!=spec.model['native']:
            # Never price a silently substituted model using the requested model's rates.
            raise BridgeError(502,'model_mismatch','CLI 使用的模型與請求不同；此呼叫用量尚未完成核對。')
        usage,discount=quote.bill(usage,at=task.created)
        task.usage=combine_usage(task.usage,usage)
        if discount is not None:task.cache_discount=round((task.cache_discount or 0)+discount,12)
        task.calls_completed+=1
        # Save known usage before validating content, cancellation, or later questions.
        self.store.update_request(task.id,prompt_tokens=task.usage['prompt_tokens'],completion_tokens=task.usage['completion_tokens'],
            cost_usd=task.usage['cost'],pricing_model=quote.model,pricing_fetched_ts=quote.fetched_at,
            cached_tokens=task.usage.get('prompt_tokens_details',{}).get('cached_tokens'),
            cache_write_tokens=task.usage.get('prompt_tokens_details',{}).get('cache_write_tokens'),
            reasoning_tokens=task.usage.get('completion_tokens_details',{}).get('reasoning_tokens'),
            cache_discount=task.cache_discount,calls_completed=task.calls_completed,billing_complete=int(not task.refused))
        self.check_execution(task,deadline)
        if not isinstance(text,str): raise BridgeError(502,"invalid_provider_response","模型未返回文字內容。")
        return text,task.usage,finish

    def execute(self,task,spec):
        with scope(task.budget):
            if task.protocol=='transcription':self._transcribe(task,spec)
            else:self._execute(task,spec)

    def _transcribe(self,task,spec):
        """One recording, one worker process, one at a time; never falls back to a paid model (D-63)."""
        start=time.monotonic();terminal={}
        try:
            self.check_execution(task,task.deadline)
            self.store.update_request(task.id,status='running',started_ts=time.time(),calls_started=1,**task.routing)
            with timed('inference_ms'):
                value=self.transcriber(spec,self.store.directory,task.cancel,task.budget.remaining())
            self.check_execution(task,task.deadline)
            task.result=transcription.response(spec,value)
            task.pricing_headers={'X-Generation-Id':'gen-'+task.id}
            terminal=dict(status='completed',http_status=200,finished_ts=time.time(),calls_completed=1,cost_usd=0,
                duration_ms=round((time.monotonic()-start)*1000),output_bytes=len(task.result['text'].encode()),finish_reason='stop')
        except BridgeError as error:
            task.error=BridgeError(error.status,error.category,error.message,error.parameter,error.refusal)
            terminal=dict(status='cancelled' if error.category=='cancelled' else 'failed',http_status=error.status,
                error_code=error.category,finished_ts=time.time(),duration_ms=round((time.monotonic()-start)*1000))
        except Exception:
            task.error=BridgeError(500,'server','服務無法完成此請求；請檢查本機狀態。')
            terminal=dict(status='failed',http_status=500,error_code='server',finished_ts=time.time())
        finally:
            spec=value=None
            self._finish(task,**terminal)

    def _execute(self,task,spec):
        start=time.monotonic()
        generation=None
        terminal={}
        try:
            deadline=task.deadline
            self.check_execution(task,deadline)
            self.store.update_request(task.id,status="running",started_ts=time.time(),**task.routing)
            generation=self.models.key_generation(spec.model['provider'],task.key_profile)
            quote=self.pricing.quote(spec.model)
            if isinstance(spec,DecisionSpec):
                answers={}
                for name,question in spec.questions.items():
                    inference=spec.inference(question)
                    text,usage,finish=self.run_call(task,inference,quote,deadline,generation)
                    if finish!='stop': raise BridgeError(502,'invalid_structured_output','Decisions 推論未完整完成。')
                    with timed('output_validation_ms'):
                        answers[name]=decision_answer(text,question,inference.schema,task.cancel)
                    self.check_execution(task,deadline)
                task.result={'id':'gen-'+task.id,'model':spec.model['id'],'provider':spec.model['provider'],
                    'answers':answers,'usage':{'input_tokens':usage['prompt_tokens'],
                                              'output_tokens':usage['completion_tokens'],'cost':usage['cost']}}
                text=json.dumps(answers,ensure_ascii=False)
            else:
                text,usage,finish,spec,quote,generation=self.run_chat(task,spec,quote,deadline,generation)
            if not isinstance(spec,DecisionSpec) and spec.format in {"json_object","json_schema"}:
                try:
                    with timed('output_validation_ms'):
                        try:value=json.loads(text)
                        except ValueError:
                            # response-healing: one syntax repair, then the same schema validation.
                            # D-68: json_object always drops text around the object, without repairing it.
                            value=heal_json(text,repair=spec.healing) if spec.healing or spec.format=="json_object" else None
                            if value is None:raise
                            text=json.dumps(value,ensure_ascii=False,separators=(",",":"))
                        if not isinstance(value,dict): raise ValueError()
                        if spec.schema:
                            # D-64: a surplus key the schema forbids is dropped; everything else still has to validate.
                            kept=drop_undeclared(value,spec.schema)
                            if kept!=value:
                                value=kept
                                text=json.dumps(value,ensure_ascii=False,separators=(",",":"))
                        if spec.schema and not validate_instances([[spec.schema,value]],task.cancel):raise ValueError()
                except ValueError:
                    raise BridgeError(502,"invalid_structured_output","模型輸出未符合 JSON 格式或指定 schema。") from None
            prompt=usage['prompt_tokens'];completion=usage['completion_tokens']
            task.pricing_headers=quote.headers
            if not isinstance(spec,DecisionSpec):
                if finish not in {"stop","length","content_filter"}: finish="stop"
                message={"role":"assistant","content":text}
                if spec.tool_proposals:
                    from .tool_contract import proposal_message
                    with timed('output_validation_ms'):
                        message,finish=proposal_message(json.loads(text),spec.tool_schemas)
                task.result={"id":"gen-"+task.id,"object":"chat.completion","created":int(task.created),"model":spec.model["id"],
                    "provider":PROVIDER_NAMES[spec.model["provider"]],"system_fingerprint":None,
                    "choices":[{"index":0,"message":message,"finish_reason":finish,"native_finish_reason":finish}],
                    "usage":{**usage,"is_byok":False}}
                task.pricing_headers={**quote.headers,'X-Generation-Id':'gen-'+task.id}
                if spec.ignored:task.pricing_headers['X-Bridge-Ignored-Parameters']=ignored_header(spec.ignored)
            self.check_execution(task,deadline)
            self.models.observe(spec.model,task.protocol,generation,key_profile=task.key_profile)
            self.check_execution(task,deadline)
            terminal=dict(status="completed",http_status=200,finished_ts=time.time(),
                duration_ms=round((time.monotonic()-start)*1000),output_bytes=len(text.encode()),prompt_tokens=prompt,completion_tokens=completion,
                cost_usd=usage['cost'],pricing_model=quote.model,pricing_fetched_ts=quote.fetched_at,
                cached_tokens=usage.get('prompt_tokens_details',{}).get('cached_tokens'),
                cache_write_tokens=usage.get('prompt_tokens_details',{}).get('cache_write_tokens'),
                reasoning_tokens=usage.get('completion_tokens_details',{}).get('reasoning_tokens'),
                cache_discount=task.cache_discount,finish_reason=finish if not isinstance(spec,DecisionSpec) else 'stop')
        except BridgeError as error:
            if generation is not None and not getattr(error,'observed',False): self.models.observe(spec.model,task.protocol,generation,error,key_profile=task.key_profile)
            task.error=BridgeError(error.status,error.category,error.message,error.parameter,error.refusal)
            terminal=dict(status="cancelled" if error.category=="cancelled" else "failed",http_status=error.status,
                error_code=error.category,finished_ts=time.time(),duration_ms=round((time.monotonic()-start)*1000))
        except Exception:
            # No exception text, traceback, local path, prompt, header or native event is logged.
            task.error=BridgeError(500,"server","服務無法完成此請求；請檢查 CLI 狀態。")
            terminal=dict(status="failed",http_status=500,error_code="server",finished_ts=time.time())
        finally:
            spec=None
            self._finish(task,**terminal)

    def get_job(self,rid,caller):
        row=self.store.request(rid,caller["id"])
        if row is None: raise BridgeError(404,"not_found","找不到工作。")
        with self.lock:
            self.cleanup(); task=self.tasks.get(rid)
            result={"id":rid,"status":row["status"],"created":int(row["created_ts"])}
            if task and task.done.is_set():
                if task.error: result.update(task.error.body())
                elif task.result is not None: result["result"]=task.result
            elif row["status"]=="completed":
                result.update({"status":"expired","error":{"code":410,"message":"結果已從記憶體清除；本機未保存內容。"}})
            elif row["status"] in {"interrupted","failed","cancelled"}:
                result["error"]={"code":row["http_status"] or 503,"message":"工作已結束或因程序重啟中斷；本機不保存原始內容。"}
            return result

    def receipt(self,request_id,caller):
        try:request_id=str(uuid.UUID(request_id))
        except ValueError:raise BridgeError(404,"not_found","找不到請求。") from None
        with self.store.lock:
            row=self.store.db.execute('select * from requests where key_id=? and client_request_id=?',
                                      (caller['id'],request_id)).fetchone()
        if row is None:raise BridgeError(404,"not_found","找不到請求。")
        result=self.get_job(row['id'],caller)
        terminal=row['status'] not in {'queued','running'}
        if not terminal:
            # Billing and state must use the same snapshot, even if the task just finished.
            result['status']=row['status'];result.pop('result',None)
        result['execution']={name:row[name] or 0 for name in ('warm_hits','cold_starts')}
        result['execution'].update({name:row[name] for name in ('inference_profile','profile_reason')
                                    if row[name] is not None})
        result['billing_status']={'complete':bool(row['billing_complete']) and terminal,
                                  'calls_started':row['calls_started'],'calls_completed':row['calls_completed']}
        if row['cost_usd'] is not None:
            result['billing']={'generation_id':'gen-'+row['id'],'model':row['pricing_model'],
                               'usage':{'prompt_tokens':row['prompt_tokens'],'completion_tokens':row['completion_tokens'],
                                        'cost':row['cost_usd']}}
        return result

    def openrouter_get(self,path,query,caller):
        """OpenRouter-shaped metadata reads from the allowlisted SQLite receipts; no content (D-51)."""
        if path=='/api/v1/tools':
            return {'data':[]}  # No server tools yet; see docs/OPENROUTER-GAP.md.
        if path=='/api/v1/key':
            # OpenRouter's key object (D-55). Bridge has no credit limit, budget, BYOK or workspace.
            usage=self.store.key_usage(caller['id'])
            return {'data':{'label':caller['label'],'limit':None,'limit_remaining':None,'limit_reset':None,
                **usage,'byok_usage':0,'byok_usage_daily':0,'byok_usage_weekly':0,'byok_usage_monthly':0,
                'include_byok_in_limit':False,'is_free_tier':False,'is_management_key':False,'is_provisioning_key':False,
                'budgets':[],'effective_budget':None,'expires_at':None,'creator_user_id':None,'organization_id':None,
                'workspace_id':None,'allowed_data_regions':['global'],
                'free_model_daily_requests':{'used':0,'limit':0,'remaining':0},
                'rate_limit':{'requests':caller['rpm'],'interval':'60s','note':'This field is deprecated and safe to ignore.'}}}
        if path=='/api/v1/generation':
            values=urllib.parse.parse_qs(query,max_num_fields=4)
            ident=(values.get('id') or [''])[0]
            if not re.fullmatch(r'gen-[0-9a-f]{32}',ident):
                raise BridgeError(400,'invalid_request','id 必須是 gen- 開頭的 generation id。','id')
            row=self.store.request(ident.removeprefix('gen-'),caller['id'])
            if row is None:raise BridgeError(404,'not_found','找不到 generation。')
            def iso(value):
                return None if value is None else time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(value))
            # Every field OpenRouter documents as required; null or zero where the CLI has no such data.
            return {'data':{'id':ident,'upstream_id':None,'request_id':None,'total_cost':row['cost_usd'],
                'cache_discount':row['cache_discount'],'upstream_inference_cost':None,
                'created_at':iso(row['created_ts']),'model':row['model'],'app_id':None,'streamed':False,
                'cancelled':row['status']=='cancelled','provider_name':PROVIDER_NAMES.get(row['provider']),
                'latency':row['duration_ms'],'moderation_latency':None,
                'generation_time':row['inference_ms'] if row['inference_ms'] is not None else row['duration_ms'],
                'finish_reason':row['finish_reason'],'native_finish_reason':row['finish_reason'],'service_tier':None,
                'tokens_prompt':row['prompt_tokens'],'tokens_completion':row['completion_tokens'],
                'native_tokens_prompt':row['prompt_tokens'],'native_tokens_completion':row['completion_tokens'],
                'native_tokens_completion_images':None,'native_tokens_reasoning':row['reasoning_tokens'],
                'native_tokens_cached':row['cached_tokens'],'num_media_prompt':None,'num_input_audio_prompt':0,
                'num_media_completion':0,'num_search_results':0,'num_fetches':0,'web_search_engine':None,
                'origin':'','usage':row['cost_usd'],'is_byok':False,'external_user':None,
                'api_type':'completions' if row['protocol'] not in ('decisions','transcription') else None,'preset_id':None,'router':None,
                'provider_responses':None,'user_agent':None,'http_referer':None,'data_region':'global',
                'workspace_id':None,'session_id':None,'response_cache_source_id':None,'billed_duration_ms':None}}
        match=ENDPOINTS_PATH.fullmatch(path)
        model=next((m for m in self.models.models(caller,self.pricing)['data'] if match and m['id']==match[1]+'/'+match[2]),None)
        if model is None:raise BridgeError(404,'not_found','找不到模型。')
        provider=model['owned_by']
        # pricing is the model's OpenRouter list price plus OpenRouter's per-endpoint discount field.
        pricing=None if model['pricing'] is None else {**model['pricing'],'discount':0}
        return {'data':{'id':model['id'],'name':model['name'],'created':model['created'],'description':model['description'],
            'architecture':model['architecture'],'endpoints':[{'name':model['provider_name']+' | '+model['id'],
                'model_id':model['id'],'model_name':model['name'],'provider_name':model['provider_name'],
                'tag':PROVIDER_SLUGS[provider],'context_length':model['context_length'],'pricing':pricing,
                'service_tier':None,'quantization':'unknown','max_completion_tokens':None,'max_prompt_tokens':None,
                'supported_parameters':model['supported_parameters'],
                'supports_tool_choice':{'none':True,'auto':True,'required':True,'function':True},
                'status':0,'uptime_last_30m':None,'uptime_last_5m':None,'uptime_last_1d':None,
                'supports_implicit_caching':True,'native_tools':{},'supports_diarization':False,
                'latency_last_30m':None,'throughput_last_30m':None}]}}

    def cleanup(self):
        for rid,task in list(self.tasks.items()):
            if task.completed and task.completed<time.time()-600:
                del self.tasks[rid]

    def cancel_key(self,kid):
        with self.lock:
            for task in self.tasks.values():
                if task.key_id==kid and not task.done.is_set(): task.cancel.set()

    def stop(self):
        if hasattr(self.models,'stop'): self.models.stop()
        with self.condition:
            self.stopped=True
            for task in self.tasks.values():
                if not task.done.is_set(): task.cancel.set()
            self.waiting.clear()
            for task in self.tasks.values():
                if task.phase=='queued':self._fail(task,BridgeError(499,'cancelled','請求已取消。'))
            self.condition.notify_all()
            while any(t.phase=='validating' for t in self.tasks.values()):self.condition.wait(.05)
        if self.cli_pool:self.cli_pool.pause()
        for thread in self.worker_threads:thread.join()
        if self.cli_pool:self.cli_pool.close()
        self.stop_event.set();self.monitor.join()
        self.tasks.clear()


class ApiServer:
    def __init__(self,runtime,port=None):
        self.runtime=runtime
        rt=runtime
        class Handler(BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            server_version="LLMBridge"
            def log_message(self,*_): pass
            def reply(self,status,value,extra_headers=None):
                raw=json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()
                self.send_response(status)
                self.send_header("Content-Type","application/json; charset=utf-8")
                self.send_header("Content-Length",str(len(raw)))
                self.send_header("Cache-Control","no-store")
                self.send_header("Connection","close")
                for name,value in (extra_headers or {}).items():self.send_header(name,value)
                if status==429: self.send_header("Retry-After","60")
                self.end_headers(); self.close_connection=True
                try: self.wfile.write(raw)
                except (BrokenPipeError,ConnectionResetError): pass
            def do_GET(self): self.dispatch(False)
            def do_POST(self): self.dispatch(True)
            def do_DELETE(self): self.reply(405,{"error":{"code":405,"message":"Method not allowed"}})
            def dispatch(self,is_post):
                task=None; caller=None; length=0
                try:
                    path=self.path.split("?",1)[0]
                    if not is_post and path=="/health":
                        return self.reply(200,{"ok":True,"version":__version__,"accepting":rt.store.get("accepting"),**rt.capacity()})
                    caller=rt.authorize(self.headers.get("Authorization",""))
                    if not is_post and path.startswith('/bridge/v1/receipts/'):
                        return self.reply(200,rt.receipt(path.removeprefix('/bridge/v1/receipts/'),caller))
                    if not is_post and path in {"/api/v1/models","/v1/models"}:
                        return self.reply(200,rt.models.models(caller,rt.pricing))
                    if not is_post and (path in OPENROUTER_GETS or ENDPOINTS_PATH.fullmatch(path)):
                        return self.reply(200,rt.openrouter_get(path,self.path.partition("?")[2],caller))
                    if not is_post and path=="/bridge/v1/model-capabilities":
                        return self.reply(200,rt.capabilities(caller))
                    if not is_post and path.startswith("/bridge/v1/jobs/"):
                        rid=path.removeprefix("/bridge/v1/jobs/")
                        if not len(rid)==32 or any(c not in "0123456789abcdef" for c in rid):
                            raise BridgeError(404,"not_found","找不到工作。")
                        return self.reply(200,rt.get_job(rid,caller))
                    if not is_post or path not in {"/api/v1/chat/completions","/v1/chat/completions","/api/alpha/decisions","/bridge/v1/jobs","/bridge/v1/preflight","/bridge/v1/models/refresh","/bridge/v1/models/probe",*transcription.PATHS}:
                        raise BridgeError(404,"not_found","找不到端點。")
                    if self.headers.get("Transfer-Encoding"):
                        raise BridgeError(400,"invalid_request","請使用 Content-Length，P1 不接受 chunked request。")
                    try: length=int(self.headers.get("Content-Length","0"))
                    except ValueError: raise BridgeError(400,"invalid_request","Content-Length 無效。") from None
                    if not 0<length<=MAX_REQUEST_BYTES: raise BridgeError(413,"request_too_large","Request body 上限為 32 MiB（同 Claude Code 請求上限）。")
                    if self.headers.get("Content-Type","").split(";",1)[0].strip()!="application/json":
                        raise BridgeError(415,"invalid_request","請使用 application/json。")
                    self.connection.settimeout(20)
                    raw=self.rfile.read(length)
                    if len(raw)!=length: raise BridgeError(400,"invalid_request","Request body 不完整。")
                    try: body=strict_loads(raw)
                    except (ValueError,UnicodeError,RecursionError): raise BridgeError(400,"invalid_request","Request body 不是合法 JSON。") from None
                    if path=="/bridge/v1/models/refresh":
                        if body!={}: raise BridgeError(400,"invalid_request","refresh body 必須是空 object。")
                        return self.reply(200,rt.capabilities(caller,refresh=True))
                    protocol='decisions' if path=='/api/alpha/decisions' else 'transcription' if path in transcription.PATHS else 'chat'
                    if path=='/bridge/v1/jobs':protocol=request_protocol(body)
                    if path=='/bridge/v1/models/probe':
                        if not isinstance(body,dict) or set(body)-{'model','protocol'} or not isinstance(body.get('model'),str):
                            raise BridgeError(400,'invalid_request','probe 僅接受 model 與可選 protocol。')
                        protocol=body.get('protocol','chat')
                        if protocol not in ('chat','decisions'): raise BridgeError(400,'invalid_request','probe protocol 支援 chat 或 decisions。','protocol')
                        model=body['model']
                        body=({'model':model,'state':'A synthetic object is blue.',
                               'questions':{'blue':{'type':'noul','instructions':'Is the object blue?'}}}
                              if protocol=='decisions' else {'model':model,'messages':[{'role':'user','content':'Reply exactly PONG.'}],
                              'provider':{'allow_fallbacks':False}})  # Probe this model, never its fallback (D-66).
                    deadline=None
                    if self.headers.get("X-Bridge-Deadline"):
                        try:
                            deadline=float(self.headers["X-Bridge-Deadline"])/1000
                            if not 0<deadline<1e14:raise ValueError()
                        except ValueError:raise BridgeError(400,"invalid_request","請求期限無效。") from None
                    if path=="/bridge/v1/preflight":
                        spec=rt.preflight(body,caller,deadline)
                        return self.reply(200,{"ready":True,"model":transcription.MODEL if isinstance(spec,transcription.TranscriptionSpec) else spec.model["id"],"subscription_verified":False,"expires_in_s":5,
                                               "ignored_parameters":list(getattr(spec,'ignored',[]))})
                    def disconnected():
                        return bool(select.select([self.connection],[],[],0)[0] and self.connection.recv(1,socket.MSG_PEEK)==b'')
                    task=rt.submit(body,caller,length,self.headers.get("X-AIEA-Request-Id"),deadline,protocol,
                        synchronous=path!='/bridge/v1/jobs',disconnected=disconnected if path!='/bridge/v1/jobs' else None)
                    raw=None; body=None
                    if path=="/bridge/v1/jobs":
                        return self.reply(202,{"id":task.id,"status":"queued","created":int(task.created)})
                    # Separate job API owns asynchronous semantics; chat always yields a completion/error.
                    while not task.done.wait(.2):
                        try:
                            if select.select([self.connection],[],[],0)[0] and self.connection.recv(1,socket.MSG_PEEK)==b"":
                                task.cancel.set(); return
                        except OSError: task.cancel.set(); return
                    if task.error:
                        error=task.error
                        raise BridgeError(error.status,error.category,error.message,error.parameter,error.refusal)
                    self.reply(200,task.result,task.pricing_headers)
                    if not self.headers.get("X-AIEA-Request-Id"):
                        with rt.lock: rt.tasks.pop(task.id,None)
                except BridgeError as error:
                    if is_post and task is None and not getattr(error,'recorded',False):
                        # Even rejected inference requests leave only fixed-category metadata.
                        try:
                            rt.store.insert_request({"id":uuid.uuid4().hex,"key_id":caller["id"] if caller else None,
                                "created_ts":time.time(),"finished_ts":time.time(),"status":"rejected",
                                "http_status":error.status,"error_code":error.category,"input_bytes":max(0,min(length,MAX_REQUEST_BYTES))})
                        except Exception: pass
                    error_body=error.body()
                    if task is not None and task.done.is_set() and error.status==408:
                        error_body['error']['metadata']['execution_state']='terminated'
                    self.reply(error.status,error_body)
                except (OSError,TimeoutError): pass
                except Exception: self.reply(500,BridgeError(500,"server","服務無法完成請求。請檢查本機狀態。").body())
        class Server(ThreadingHTTPServer):
            request_queue_size=128
            daemon_threads=True
            allow_reuse_address=True
            def handle_error(self,*_): pass
        self.server=Server(("127.0.0.1",rt.store.get("port") if port is None else port),Handler)
        self.port=self.server.server_port
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,name="bridge-http")
    def start(self): self.thread.start()
    def stop(self): self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=5)
