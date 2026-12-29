"""D-65: a declined request is reported as such, and only caller-listed models may take over."""
import json
from types import SimpleNamespace

import pytest

from desktop_bridge import providers
from desktop_bridge.contract import Inference
from desktop_bridge.errors import BridgeError
from desktop_bridge.service import ApiServer, Runtime
from desktop_bridge.store import Store
from desktop_bridge.tests.isolation_helpers import isolated
from desktop_bridge.tests.test_openrouter_compat import BASE, CLAUDE, CODEX, call

INIT = {"type": "system", "subtype": "init", "model": "expected"}
RESULT = {"type": "result", "result": "synthetic", "usage": {"input_tokens": 1, "output_tokens": 1}}


def switched(category):
    return [INIT, {"type": "system", "subtype": "model_refusal_fallback", "original_model": "expected",
                   "fallback_model": "other", "api_refusal_category": category},
            {**RESULT, "modelUsage": {"expected": {}, "other": {}}}]


def run_claude(tmp_path, monkeypatch, events, returncode=0):
    raw = b"".join((json.dumps(e) + "\n").encode() for e in events)
    monkeypatch.setattr(providers, "status", lambda *_, **k: {"ready": True})
    monkeypatch.setattr(providers, "executable", lambda *_: "test-cli")
    monkeypatch.setattr(providers, "Child", lambda *_: SimpleNamespace(
        proc=SimpleNamespace(returncode=returncode), communicate=lambda *_: raw, close=lambda: None))
    spec = isolated(Inference({"provider": "claude", "native": "expected", "id": "alias"},
        [{"role": "user", "parts": [{"type": "text", "text": "synthetic"}]}], "", None, "text", None))
    return providers.call_claude(spec, {"timeout_s": 1}, None, tmp_path)


@pytest.mark.parametrize("events,returncode,category", [
    (switched("cyber"), 0, "cyber"),
    (switched(None), 0, "unspecified"),
    (switched("synthetic new value"), 0, "other"),
    ([INIT, {"type": "system", "subtype": "model_refusal_no_fallback", "api_refusal_category": "bio"},
      {**RESULT, "is_error": True, "result": "authentication 401"}], 1, "bio"),
    ([INIT, {"type": "assistant", "message": {"stop_reason": "refusal", "stop_details": {"category": "reasoning_extraction"}}},
      {**RESULT, "is_error": True}], 1, "reasoning_extraction"),
    ([INIT, {**RESULT, "stop_reason": "refusal"}], 0, "unspecified"),
])
def test_cli_refusal_is_not_a_model_mismatch(tmp_path, monkeypatch, events, returncode, category):
    with pytest.raises(BridgeError) as caught:
        run_claude(tmp_path, monkeypatch, events, returncode)
    error = caught.value
    assert (error.status, error.category, error.refusal) == (403, "content_refusal", category)
    assert error.body()["error"]["metadata"] == {"error_type": "content_refusal", "refusal_category": category}
    assert "synthetic" not in json.dumps(error.body())


def test_normal_answer_and_unexplained_switch_are_unchanged(tmp_path, monkeypatch):
    normal = [INIT, {"type": "assistant", "message": {"stop_reason": "end_turn"}}, {**RESULT, "stop_reason": "end_turn"}]
    assert run_claude(tmp_path, monkeypatch, normal)[0] == "synthetic"
    with pytest.raises(BridgeError) as caught:
        run_claude(tmp_path, monkeypatch, [INIT, {**RESULT, "modelUsage": {"expected": {}, "other": {}}}])
    assert caught.value.category == "model_mismatch"


@pytest.fixture
def env(tmp_path, request):
    store = Store(tmp_path)
    _, key = store.create_key("refusal")
    calls = []
    def runner(spec, settings, cancel):
        calls.append(spec.model["id"])
        if spec.model["id"] in request.param:
            raise BridgeError(403, "content_refusal", "declined", refusal=request.param[spec.model["id"]])
        return "PONG", {"prompt_tokens": 10, "completion_tokens": 2}, "stop"
    rt = Runtime(store, runner); api = ApiServer(rt, 0); api.start()
    yield store, api, key, calls
    rt.stop(); api.stop(); store.close()


@pytest.mark.parametrize("env", [{CODEX: "cyber"}], indirect=True)
def test_refusal_without_listed_models_is_final(env):
    store, api, key, calls = env
    status, body, _ = call(api, key, BASE)
    assert status == 403 and body["error"]["metadata"] == {"error_type": "content_refusal", "refusal_category": "cyber"}
    row = store.logs()[0]
    assert calls == [CODEX] and row["error_code"] == "content_refusal" and row["billing_complete"] == 0
    assert (row["refusal_category"], row["refused_model"]) == ("cyber", CODEX)


@pytest.mark.parametrize("env", [{CODEX: "cyber"}, {CODEX: "unspecified"}], indirect=True)
def test_listed_model_answers_after_refusal(env):
    store, api, key, calls = env
    status, body, headers = call(api, key, {**BASE, "models": [CLAUDE]})
    assert status == 200 and body["model"] == CLAUDE and body["provider"] == "Anthropic"
    assert calls == [CODEX, CLAUDE] and headers["X-Bridge-Pricing-Model"] == CLAUDE
    row = store.logs()[0]
    assert (row["status"], row["model"], row["refused_model"]) == ("completed", CLAUDE, CODEX)
    # The declined call's usage is unknown, so the receipt must not claim complete billing.
    assert row["billing_complete"] == 0 and (row["calls_started"], row["calls_completed"]) == (2, 1)


@pytest.mark.parametrize("env", [{CODEX: "reasoning_extraction"}, {CODEX: "general_harms"}], indirect=True)
def test_prompt_problems_do_not_move_to_another_model(env):
    store, api, key, calls = env
    assert call(api, key, {**BASE, "models": [CLAUDE]})[0] == 403 and calls == [CODEX]


@pytest.mark.parametrize("env", [{CODEX: "cyber", CLAUDE: "bio"}], indirect=True)
def test_every_listed_model_may_decline(env):
    store, api, key, calls = env
    status, body, _ = call(api, key, {**BASE, "models": [CLAUDE]})
    assert status == 403 and body["error"]["metadata"]["refusal_category"] == "bio" and calls == [CODEX, CLAUDE]
