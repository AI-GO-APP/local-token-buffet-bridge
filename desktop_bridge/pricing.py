"""OpenRouter list-price equivalents; no inference or credentials go to OpenRouter."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import copy
import json
import math
import os
from pathlib import Path
import re
import ssl
import threading
import time
import urllib.request

import certifi

from .errors import BridgeError
from .execution_budget import current, check, locked

CATALOG_URL='https://openrouter.ai/api/v1/models'
TTL=900
RATE_KEYS={'prompt','completion','request','input_cache_read','input_cache_write','input_cache_write_1h'}
# Public price keys for modalities or tools the CLIs never run here; listed verbatim, never billed.
UNBILLED_KEYS={'audio','audio_output','image','image_output','image_token','input_audio_cache','internal_reasoning','web_search'}
# OpenRouter override conditions (D-55): strict prompt-token threshold and UTC day/time windows.
CONDITIONS={'min_prompt_tokens','utc_days','utc_start','utc_end'}
DAYS=('monday','tuesday','wednesday','thursday','friday','saturday','sunday')
RETRY=60


def amount(value):
    try:result=Decimal(str(value))
    except (InvalidOperation,ValueError,TypeError):raise ValueError('Invalid catalog price') from None
    if not result.is_finite() or result<0:raise ValueError('Invalid catalog price')
    return result


def catalog_model(model):
    native=model['native']
    if model['provider']=='codex':return 'openai/'+native
    # Any Claude family the account lists (D-59), e.g. claude-fable-5-2 -> anthropic/claude-fable-5.2.
    match=re.fullmatch(r'claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?',native)
    if match:return 'anthropic/claude-'+match[1]+'-'+match[2]+('.'+match[3] if match[3] else '')
    if model['provider']=='claude' and native==model['id'].removeprefix('anthropic/'):return model['id']
    raise BridgeError(503,'pricing_unavailable','無法對應實際 CLI 模型的 OpenRouter 牌價；未執行推論。','model')


def fetch_catalog():
    opener=urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
    request=urllib.request.Request(CATALOG_URL,headers={'User-Agent':'local-token-buffet-bridge-pricing/1.0','Accept':'application/json'})
    budget=current()
    with opener.open(request,timeout=min(12,budget.remaining()) if budget else 12) as response:
        raw=response.read(20_000_001)
    check()
    if len(raw)>20_000_000:raise ValueError('Catalog too large')
    return json.loads(raw)


def number(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
        raise ValueError('Invalid catalog number')
    return value


def conditions(row):
    """Validated override conditions; an unknown key makes the whole price unverifiable."""
    if set(row)-RATE_KEYS-UNBILLED_KEYS-CONDITIONS:raise ValueError('Unknown override condition')
    result={}
    if 'min_prompt_tokens' in row:result['min_prompt_tokens']=number(row['min_prompt_tokens'])
    if 'utc_days' in row:
        days=row['utc_days']
        if not isinstance(days,list) or not days or any(d not in DAYS for d in days):raise ValueError('Invalid days')
        result['utc_days']=list(days)
    if ('utc_start' in row)!=('utc_end' in row):raise ValueError('Half-open window')
    for key in ('utc_start','utc_end'):
        if key in row:
            value=number(row[key])
            if value!=int(value) or value>=2400 or value%100>=60:raise ValueError('Invalid clock')
            result[key]=int(value)
    return result


def applies(row,prompt,at):
    """OpenRouter semantics: every condition must hold; min_prompt_tokens is strictly greater."""
    if 'min_prompt_tokens' in row and not prompt>row['min_prompt_tokens']:return False
    moment=datetime.fromtimestamp(at,timezone.utc)
    if 'utc_days' in row and DAYS[moment.weekday()] not in row['utc_days']:return False
    if 'utc_start' in row:
        clock=moment.hour*100+moment.minute;start,end=row['utc_start'],row['utc_end']
        inside=start<=clock<end if start<=end else (clock>=start or clock<end)
        if not inside:return False
    return True


def clean_rates(data):
    if not isinstance(data,dict) or not {'prompt','completion'}<=set(data):raise ValueError('Missing rates')
    rates={key:str(amount(value)) for key,value in data.items() if key in RATE_KEYS}
    overrides=[]
    for row in data.get('overrides',[]):
        if not isinstance(row,dict):raise ValueError('Invalid tier')
        # Order is kept: among applicable entries the later one wins per key.
        overrides.append({**conditions(row),**{k:str(amount(v)) for k,v in row.items() if k in RATE_KEYS}})
    if overrides:rates['overrides']=overrides
    return rates


def clean_listing(data):
    """The public pricing object as OpenRouter lists it: original strings, no reformatting."""
    if not isinstance(data,dict) or not {'prompt','completion'}<=set(data):raise ValueError('Missing rates')
    def row(item):
        result={}
        for key,value in item.items():
            if not isinstance(key,str) or not 0<len(key)<=40:raise ValueError('Invalid key')
            if key=='overrides' and item is data:
                if not isinstance(value,list) or len(value)>32:raise ValueError('Invalid overrides')
                result[key]=[{**row(r),**conditions(r)} for r in value]
            elif key in CONDITIONS:continue
            elif isinstance(value,str):amount(value);result[key]=value
            elif key=='discount':result[key]=number(value)
        return result
    return row(data)


@dataclass(frozen=True)
class Quote:
    model: str
    fetched_at: float
    pricing: dict

    @property
    def headers(self):
        return {'X-Bridge-Cost-Source':'openrouter-list-price-estimate',
                'X-Bridge-Pricing-Model':self.model,
                'X-Bridge-Pricing-Fetched-At':str(int(self.fetched_at))}

    def usage(self,usage,at=None):
        return self.bill(usage,at)[0]

    def bill(self,usage,at=None):
        """Priced usage plus OpenRouter's cache_discount (USD saved by cache pricing; null when no
        cache tokens). Overrides are evaluated at the request instant `at`."""
        at=time.time() if at is None else at
        if not isinstance(usage,dict) or not {'prompt_tokens','completion_tokens'}<=set(usage):
            raise BridgeError(502,'usage_unavailable','CLI 未回報完整 token 用量，無法換算牌價。')
        def count(value):
            if isinstance(value,bool) or not isinstance(value,int) or value<0:raise ValueError('Invalid usage')
            return value
        try:
            prompt=count(usage['prompt_tokens']);completion=count(usage['completion_tokens'])
            detail=usage.get('prompt_tokens_details') or {}
            cached=count(detail.get('cached_tokens',0));written=count(detail.get('cache_write_tokens',0))
            long_write=count(detail.get('cache_write_1h_tokens',0))
            if cached+written>prompt or long_write>written:raise ValueError('Inconsistent token counts')
            rates=dict(self.pricing)
            for tier in rates.pop('overrides',[]):
                if applies(tier,prompt,at):rates.update({k:v for k,v in tier.items() if k in RATE_KEYS})
            base=amount(rates['prompt']);out=amount(rates['completion'])
            cache=cached*amount(rates.get('input_cache_read',base))
            cache+=(written-long_write)*amount(rates.get('input_cache_write',base))
            cache+=long_write*amount(rates.get('input_cache_write_1h',rates.get('input_cache_write',base)))
            cost=(prompt-cached-written)*base+cache+completion*out+amount(rates.get('request',0))
            discount=None if cached+written==0 else float(((cached+written)*base-cache).quantize(Decimal('0.000000000001')))
            result={'prompt_tokens':prompt,'completion_tokens':completion,'total_tokens':prompt+completion,
                    'cost':float(cost.quantize(Decimal('0.000000000001')))}
            if detail:
                # OpenRouter's public detail names; the 1h split is only an internal billing input.
                result['prompt_tokens_details']={'cached_tokens':cached,'cache_write_tokens':written}
            if 'completion_tokens_details' in usage:
                reasoning=count(usage['completion_tokens_details'].get('reasoning_tokens',0))
                if reasoning>completion:raise ValueError('Inconsistent reasoning count')
                result['completion_tokens_details']={'reasoning_tokens':reasoning}
            return result,discount
        except (ValueError,TypeError,InvalidOperation,AttributeError):
            raise BridgeError(502,'usage_unavailable','CLI token 明細無法核對，未捏造金額。') from None


def combine_usage(previous, current):
    """Aggregate already priced calls; request fees and tiered rates apply per call."""
    if previous is None: return dict(current)
    result = {key: previous[key]+current[key] for key in ('prompt_tokens','completion_tokens','total_tokens')}
    result['cost'] = float(Decimal(str(previous['cost']))+Decimal(str(current['cost'])))
    for field in ('prompt_tokens_details','completion_tokens_details'):
        a, b = previous.get(field,{}), current.get(field,{})
        if a or b: result[field] = {k:a.get(k,0)+b.get(k,0) for k in set(a)|set(b)}
    return result


class Catalog:
    def __init__(self,directory,*,loader=None,clock=time.time):
        self.path=Path(directory)/'openrouter-pricing.json';self.loader=loader or fetch_catalog
        self.clock=clock;self.lock=threading.RLock();self.models={};self.listings={};self.fetched_at=0
        self.failed_at=None;self.listed=False
        try:
            saved=json.loads(self.path.read_text(encoding='utf-8'))
            if saved.get('source')==CATALOG_URL:
                self.fetched_at=float(saved['fetched_at'])
                self.models={key:clean_rates(value) for key,value in saved['models'].items()}
                # A cache from before listings existed is refreshed on the next model listing.
                self.listings={key:clean_listing(value) for key,value in saved.get('listings',{}).items()}
                self.listed='listings' in saved
        except (OSError,ValueError,TypeError,KeyError,AttributeError):self.models={};self.listings={};self.fetched_at=0

    def _fresh(self,now):
        return bool(self.models) and 0<=now-self.fetched_at<TTL

    def _refresh(self,now):
        try:
            data=self.loader();models={};listings={}
            for item in data['data']:
                try:models[item['id']]=clean_rates(item['pricing'])
                except (ValueError,KeyError,TypeError):continue
                try:listings[item['id']]=clean_listing(item['pricing'])
                except (ValueError,KeyError,TypeError):pass
            if not models:raise ValueError('Empty price catalog')
            self.models=models;self.listings=listings;self.listed=True;self.fetched_at=now;self.failed_at=None
            # Only public price metadata is persisted; never a request, response or key.
            saved={'source':CATALOG_URL,'fetched_at':now,'models':models,'listings':listings}
            self.path.parent.mkdir(parents=True,exist_ok=True)
            pending=self.path.with_suffix('.pending')
            pending.write_text(json.dumps(saved,separators=(',',':')),encoding='utf-8');os.replace(pending,self.path)
        except Exception:
            check()
            self.failed_at=now
            raise BridgeError(503,'pricing_unavailable','OpenRouter 牌價暫時不可用；未執行推論，請稍後再試。') from None

    def refresh(self):
        """Fetch OpenRouter's prices now (D-59: together with every model-list refresh). A failure
        keeps the last saved prices and is retried as usual."""
        with locked(self.lock):
            self._refresh(self.clock())

    def listing(self,model):
        """OpenRouter's public pricing object for a model listing, refreshed like inference quotes.
        A failed refresh keeps the last fetched object (or null) and retries after RETRY seconds."""
        try:name=catalog_model(model)
        except BridgeError:return None
        with locked(self.lock):
            now=self.clock()
            if not (self._fresh(now) and self.listed) and not (
                    self.failed_at is not None and 0<=now-self.failed_at<RETRY):
                try:self._refresh(now)
                except BridgeError as error:
                    if error.category!='pricing_unavailable':raise
            listing=self.listings.get(name)
        return copy.deepcopy(listing) if listing else None

    def quote(self,model):
        name=catalog_model(model)
        with locked(self.lock):
            now=self.clock()
            if not self._fresh(now):self._refresh(now)
            if name not in self.models:
                raise BridgeError(503,'pricing_unavailable','OpenRouter 沒有此實際模型的可用牌價；未執行推論。','model')
            return Quote(name,self.fetched_at,dict(self.models[name]))
