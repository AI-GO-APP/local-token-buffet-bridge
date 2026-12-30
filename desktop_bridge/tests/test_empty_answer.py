"""D-70: Claude sometimes stops after thinking; an empty answer is asked once more, then reported."""
import pytest

from desktop_bridge.errors import BridgeError
from desktop_bridge.service import ApiServer, Runtime
from desktop_bridge.store import Store
from desktop_bridge.tests.test_openrouter_compat import BASE, CLAUDE, CODEX, call

ASK = {**BASE, "model": CLAUDE}


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path)
    _, key = store.create_key("empty")
    calls, replies = [], []
    def runner(spec, settings, cancel):
        calls.append(spec.model["id"])
        reply = replies.pop(0)
        if isinstance(reply, Exception): raise reply
        return reply, {"prompt_tokens": 10, "completion_tokens": 2}, "stop"
    rt = Runtime(store, runner); api = ApiServer(rt, 0); api.start()
    yield store, api, key, calls, replies
    rt.stop(); api.stop(); store.close()


def counts(store):
    row = store.logs()[0]
    return row["calls_started"], row["calls_completed"], row["billing_complete"]


@pytest.mark.parametrize("empty", ["", " \n"])
def test_empty_answer_is_retried_once_and_both_calls_are_billed(env, empty):
    store, api, key, calls, replies = env
    replies += [empty, "PONG"]
    status, body, _ = call(api, key, ASK)
    assert status == 200 and body["choices"][0]["message"]["content"] == "PONG"
    assert calls == [CLAUDE] * 2 and counts(store) == (2, 2, 1)
    assert (body["usage"]["prompt_tokens"], body["usage"]["completion_tokens"]) == (20, 4)


def test_second_empty_answer_is_an_error_without_a_model_switch(env):
    store, api, key, calls, replies = env
    replies += ["", ""]
    status, body, _ = call(api, key, {**ASK, "models": [CODEX]})
    assert status == 502 and body["error"]["metadata"]["error_type"] == "empty_response"
    row = store.logs()[0]
    assert calls == [CLAUDE] * 2 and counts(store) == (2, 2, 1)
    assert (row["status"], row["error_code"], row["prompt_tokens"]) == ("failed", "empty_response", 20)


def test_failure_during_the_retry_keeps_its_own_error_and_known_usage(env):
    store, api, key, calls, replies = env
    replies += ["", BridgeError(429, "rate_limit_exceeded", "synthetic")]
    assert call(api, key, {**ASK, "models": [CODEX]})[0] == 429
    assert calls == [CLAUDE] * 2 and counts(store) == (2, 1, 0) and store.logs()[0]["prompt_tokens"] == 10


def test_normal_codex_and_json_answers_are_never_retried(env):
    store, api, key, calls, replies = env
    replies += ["PONG", "", ""]
    assert call(api, key, ASK)[0] == 200
    assert call(api, key, BASE)[0] == 200
    status, body, _ = call(api, key, {**ASK, "response_format": {"type": "json_object"}})
    assert status == 502 and body["error"]["metadata"]["error_type"] == "invalid_structured_output"
    assert calls == [CLAUDE, CODEX, CLAUDE]
