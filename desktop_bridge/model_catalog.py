"""Caller-scoped metadata discovery. A picker catalog is not an entitlement proof."""
from __future__ import annotations

import copy
import re
import threading
import time

from . import providers
from .execution_budget import locked, check
from .errors import BridgeError

TTL = 30
REFRESH_MIN_INTERVAL = 5
EVIDENCE_TTL = 60
NATIVE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
PROVIDER_NAMES = {"claude": "Anthropic", "codex": "OpenAI"}
SUPPORTED_PARAMETERS = ("response_format", "structured_outputs", "reasoning", "reasoning_effort", "tools",
    "tool_choice", "parallel_tool_calls")
API_PATHS = ("/api/v1/chat/completions",)


class ModelCatalog:
    def __init__(self, store, *, discover=None, generation=None, clock=time.time):
        self.store = store
        self.discover = discover or providers.model_snapshot
        self.generation = generation or providers.auth_generation
        self.clock = clock
        self.lock = threading.RLock()
        self.snapshots = {}
        self.evidence = {}

    def key_generation(self, provider, key_profile=None):
        """Login generation as one key's CLI child sees it; keys never share evidence."""
        if key_profile is None:
            return self.generation(provider, self.store)
        return self.generation(provider, self.store, key_profile)

    def _key_profile(self, caller):
        profile_id = caller.get("profile_id") if isinstance(caller, dict) else None
        return self.store.key_profile(profile_id) if profile_id else None

    def _snapshot(self, provider, refresh, key_profile=None):
        generation = self.key_generation(provider, key_profile)
        now = self.clock()
        slot = (provider, key_profile.profile_id if key_profile else None)
        with locked(self.lock):
            cached = self.snapshots.get(slot)
            if cached and cached[0] == generation and 0 <= now-cached[1] < (REFRESH_MIN_INTERVAL if refresh else TTL):
                return cached
            try:
                snapshot = (self.discover(provider, self.store) if key_profile is None
                            else self.discover(provider, self.store, key_profile))
            except Exception:
                check()
                snapshot = {"ready": None, "models": None, "source": "discovery_unavailable"}
            check()
            current_generation = self.key_generation(provider, key_profile)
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
            generation, checked, snapshot = self._snapshot(provider, refresh, key_profile)
            models = {m["id"]: dict(m) for m in registered if m["provider"] == provider}
            native_ids = snapshot.get("models")
            if provider == "codex" and native_ids is not None:
                for native in native_ids:
                    if isinstance(native, str) and NATIVE_ID.fullmatch(native):
                        model_id = "openai/" + native
                        if not any(m["id"] == model_id for m in registered):
                            models[model_id] = {"id": model_id, "provider": provider, "native": native}
            for model in models.values():
                state, reason = "unverified", snapshot.get("source", "registration")
                observed_at, expires_at = checked, checked + TTL
                if snapshot.get("ready") is False:
                    state, reason = "unavailable", "provider_authentication"
                # A bundled picker catalog's absence is not a model permission denial.
                with locked(self.lock):
                    proofs = [(p, self.evidence.get((provider, model["native"], p, owner))) for p in ("chat", "decisions")]
                current = [(p, v) for p, v in proofs if v and v[0] == generation and 0 <= self.clock()-v[1] < EVIDENCE_TTL]
                if current and snapshot.get("ready") is not False:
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

    def routing_models(self, caller):
        return [{k: m[k] for k in ("id", "provider", "native")} for m in self.capabilities(caller)["data"]
                if m["availability"]["state"] != "unavailable"]
