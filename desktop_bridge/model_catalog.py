"""Caller-scoped metadata discovery. A picker catalog is not an entitlement proof."""
from __future__ import annotations

import copy
import re
import threading
import time

from . import providers
from .execution_budget import locked, check
from .errors import BridgeError

# D-59: the account's model list comes from each official CLI. It is refreshed at start, every 24 hours,
# on a manual refresh and when the login changes; a failed discovery is retried after FAILURE_TTL.
TTL = 24 * 3600
FAILURE_TTL = 300
REFRESH_MIN_INTERVAL = 5
EVIDENCE_TTL = 60
NATIVE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
PROVIDER_NAMES = {"claude": "Anthropic", "codex": "OpenAI"}
SUPPORTED_PARAMETERS = ("response_format", "structured_outputs", "reasoning", "reasoning_effort", "tools",
    "tool_choice", "parallel_tool_calls")
API_PATHS = ("/api/v1/chat/completions",)


CLAUDE_NATIVE = re.compile(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?")


def model_id_for(provider, native):
    """OpenRouter-style ID for a model an account lists: ``openai/<native>`` for Codex and
    ``anthropic/claude-<family>-<major>.<minor>`` for Claude (claude-opus-5-5 -> claude-opus-5.5)."""
    if not isinstance(native, str) or not NATIVE_ID.fullmatch(native):
        return None
    if provider == "codex":
        return "openai/" + native
    match = CLAUDE_NATIVE.fullmatch(native)
    if not match:
        return None
    return "anthropic/claude-" + match[1] + "-" + match[2] + ("." + match[3] if match[3] else "")


def _account_rows(provider, snapshot, registered):
    """Registered models of one provider plus every model its account lists (D-59), once each."""
    models = {m["id"]: dict(m) for m in registered if m["provider"] == provider}
    for native in snapshot.get("models") or ():
        model_id = model_id_for(provider, native)
        if model_id and model_id not in models and not any(m["native"] == native for m in models.values()):
            models[model_id] = {"id": model_id, "provider": provider, "native": native}
    return list(models.values())


def _in_account(model, snapshot):
    """D-59: Codex lists every model the account may use (hidden ones too) and refuses the rest with
    a ChatGPT account, so a registered model missing there is not offered. Claude's list only adds."""
    if not snapshot.get("authoritative") or snapshot.get("models") is None:
        return True
    return model["native"] in set(snapshot["models"]) | set(snapshot.get("hidden") or ())


class ModelCatalog:
    def __init__(self, store, *, discover=None, generation=None, clock=time.time):
        self.store = store
        self.discover = discover or providers.model_snapshot
        self.generation = generation or providers.auth_generation
        self.clock = clock
        self.lock = threading.RLock()
        self.snapshots = {}
        self.evidence = {}
        self.stopped = threading.Event()
        self.worker = None

    def device_profile(self):
        """D-56: Codex and Claude accounts belong to the device, so one model list serves every key;
        it is read from the scratch profile, never the owner's own CLI homes."""
        from .key_profiles import PROBE_ID
        return self.store.key_profile(PROBE_ID)

    def refresh(self, pricing=None):
        """Re-read every provider's account model list now, and the OpenRouter prices with it."""
        for provider in ("claude", "codex"):
            try: self._snapshot(provider, True)
            except Exception: pass  # Never let one provider's discovery stop the other or the caller.
        if pricing is not None:
            try: pricing.refresh()
            except Exception: pass

    def start(self, pricing=None):
        """Refresh once now (in the background) and then every TTL until stop()."""
        if self.worker: return
        def loop():
            while not self.stopped.is_set():
                self.refresh(pricing)
                if self.stopped.wait(TTL): break
        self.worker = threading.Thread(target=loop, daemon=True, name="model-catalog-refresh")
        self.worker.start()

    def stop(self):
        self.stopped.set()

    def key_generation(self, provider, key_profile=None):
        """Login generation as one key's CLI child sees it; keys never share evidence."""
        if key_profile is None:
            return self.generation(provider, self.store)
        return self.generation(provider, self.store, key_profile)

    def _key_profile(self, caller):
        profile_id = caller.get("profile_id") if isinstance(caller, dict) else None
        return self.store.key_profile(profile_id) if profile_id else None

    def _snapshot(self, provider, refresh):
        device = self.device_profile()
        generation = self.key_generation(provider, device)
        now = self.clock()
        slot = provider
        with locked(self.lock):
            cached = self.snapshots.get(slot)
            if cached and cached[0] == generation:
                listed = cached[2].get("source") == "cli_catalog" or cached[2].get("ready") is False
                if 0 <= now-cached[1] < (REFRESH_MIN_INTERVAL if refresh else TTL if listed else FAILURE_TTL):
                    return cached
            try:
                snapshot = self.discover(provider, self.store, device)
            except Exception:
                check()
                snapshot = {"ready": None, "models": None, "source": "discovery_unavailable"}
            check()
            current_generation = self.key_generation(provider, device)
            if generation != current_generation:
                snapshot = {"ready": None, "models": None, "source": "account_changed"}
                generation = current_generation
            result = (generation, now, snapshot)
            self.snapshots[slot] = result
            return result

    def observe(self, model, protocol, generation, error=None, *, key_profile=None):
        if generation != self.key_generation(model["provider"], key_profile):
            return
        if error and error.category not in {"model_not_found", "provider_authentication"}:
            return
        owner = key_profile.profile_id if key_profile else None
        try:
            with locked(self.lock):
                self.evidence[(model["provider"], model["native"], protocol, owner)] = (
                    generation, self.clock(), error.category if error else None)
        except BridgeError:
            # Optional RAM evidence must not hide the original error on expiry.
            return

    def capabilities(self, caller, *, refresh=False):
        registered = self.store.get("models")
        result = []
        key_profile = self._key_profile(caller)
        owner = key_profile.profile_id if key_profile else None
        for provider in sorted(set(caller["providers"]) & {"claude", "codex"}):
            _, checked, snapshot = self._snapshot(provider, refresh)
            generation = self.key_generation(provider, key_profile)  # Evidence belongs to one key.
            native_ids = snapshot.get("models")
            for model in _account_rows(provider, snapshot, registered):
                state, reason = "unverified", snapshot.get("source", "registration")
                observed_at, expires_at = checked, checked + TTL
                if snapshot.get("ready") is False:
                    state, reason = "unavailable", "provider_authentication"
                elif not _in_account(model, snapshot):
                    state, reason = "unavailable", "not_in_account_catalog"
                with locked(self.lock):
                    proofs = [(p, self.evidence.get((provider, model["native"], p, owner))) for p in ("chat", "decisions")]
                current = [(p, v) for p, v in proofs if v and v[0] == generation and 0 <= self.clock()-v[1] < EVIDENCE_TTL]
                if current and snapshot.get("ready") is not False and reason != "not_in_account_catalog":
                    _, latest = max(current, key=lambda item: item[1][1])
                    observed_at, expires_at = latest[1], latest[1]+EVIDENCE_TTL
                    state, reason = ("unavailable", latest[2]) if latest[2] else ("verified", "inference_succeeded")
                decisions_verified = any(p == "decisions" and not v[2] for p, v in current) and state == "verified"
                result.append({**model, "availability": {"state": state, "reason": reason,
                    "checked_at": observed_at, "expires_at": expires_at},
                    "catalog_listed": None if native_ids is None else model["native"] in native_ids,
                    "decisions": {"mode": "emulated", "verified": decisions_verified,
                                  "question_types": ["noul", "choice", "score"]}})
        return {"object": "list", "data": copy.deepcopy(result), "inference_performed": False}

    def models(self, caller, pricing=None):
        """OpenRouter-shaped model list. Pricing is OpenRouter's own public object for the mapped
        model, verbatim (D-55); unknown is null, never invented. supported_parameters lists what has
        real behavior (D-51)."""
        data = []
        for m in self.capabilities(caller)["data"]:
            if m["availability"]["state"] == "unavailable":
                continue
            data.append({"id": m["id"], "canonical_slug": m["id"], "name": m["id"], "object": "model",
                "owned_by": m["provider"], "provider_name": PROVIDER_NAMES[m["provider"]], "created": 0,
                "description": "", "context_length": None,
                "architecture": {"modality": "text+image->text", "input_modalities": ["text", "image"],
                                 "output_modalities": ["text"], "tokenizer": "Claude" if m["provider"] == "claude" else "GPT",
                                 "instruct_type": None},
                "pricing": pricing.listing(m) if pricing is not None else None,
                "top_provider": {"context_length": None, "max_completion_tokens": None, "is_moderated": False},
                "per_request_limits": None, "supported_parameters": list(SUPPORTED_PARAMETERS),
                "default_parameters": None, "supported_voices": None,
                "links": {"details": "/api/v1/models/" + m["id"] + "/endpoints"},
                "endpoints": list(API_PATHS)})
        return {"object": "list", "data": data}

    def account_models(self, providers=("claude", "codex")):
        """Models this device's accounts can use, from the cached lists only (no evidence, no
        inference): registered ones they list, then the ones they add. Codex first."""
        registered = self.store.get("models")
        result = []
        for provider in [p for p in ("codex", "claude") if p in providers]:
            _, _, snapshot = self._snapshot(provider, False)
            if snapshot.get("ready") is False:
                continue
            result += [m for m in _account_rows(provider, snapshot, registered) if _in_account(m, snapshot)]
        return result

    def cached_account_models(self, providers=("claude", "codex")):
        """account_models() from the lists already read, never starting discovery (safe for the
        console's frequent state polls). None until no provider list has been read yet."""
        registered = self.store.get("models")
        snapshots = {p: self.snapshots.get(p) for p in providers}
        if not any(snapshots.values()):
            return None
        result = []
        for provider in [p for p in ("codex", "claude") if p in providers]:
            cached = snapshots.get(provider)
            snapshot = cached[2] if cached else {"models": None}
            if snapshot.get("ready") is False:
                continue
            result += [m for m in _account_rows(provider, snapshot, registered) if _in_account(m, snapshot)]
        return result

    def default_model(self, providers=("claude", "codex")):
        """The owner's default model when the accounts can use it; otherwise the first usable one."""
        chosen = self.store.get("default_model")
        usable = self.account_models(providers)
        if not usable or any(m["id"] == chosen for m in usable):
            return chosen
        return usable[0]["id"]

    def routing_models(self, caller):
        return [{k: m[k] for k in ("id", "provider", "native")} for m in self.capabilities(caller)["data"]
                if m["availability"]["state"] != "unavailable"]
