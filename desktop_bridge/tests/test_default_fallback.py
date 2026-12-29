"""D-66: the owner's per-source default takes over only when the caller left the choice open."""
import pytest

from desktop_bridge.errors import BridgeError
from desktop_bridge.service import ApiServer, Runtime
from desktop_bridge.store import Store
from desktop_bridge.tests.test_management import console, request  # noqa: F401 (fixture)
from desktop_bridge.tests.test_openrouter_compat import BASE, CLAUDE, CODEX, call

OTHER = "openai/gpt-6.1-sol"
MODELS = [{"id": CLAUDE, "provider": "claude", "native": "claude-haiku-4-5-20251001"},
          {"id": CODEX, "provider": "codex", "native": "gpt-6-astra"},
          {"id": OTHER, "provider": "codex", "native": "gpt-6.1-sol"}]


def refuse(category="cyber"):
    return BridgeError(403, "content_refusal", "declined", refusal=category)


def fail(category, status=503):
    return BridgeError(status, category, "synthetic failure")


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path)
    store.set("models", MODELS)
    _, key = store.create_key("fallback")
    calls, errors = [], {}
    def runner(spec, settings, cancel):
        calls.append(spec.model["id"])
        if spec.model["id"] in errors: raise errors[spec.model["id"]]
        return "PONG", {"prompt_tokens": 10, "completion_tokens": 2}, "stop"
    rt = Runtime(store, runner); api = ApiServer(rt, 0); api.start()
    yield store, api, key, calls, errors
    rt.stop(); api.stop(); store.close()


def use(store, codex="", claude=""):
    store.set("default_fallbacks", {"claude": claude, "codex": codex})


def test_off_by_default(env):
    store, api, key, calls, errors = env
    assert store.get("default_fallbacks") == {"claude": "", "codex": ""}
    errors[CODEX] = refuse()
    assert call(api, key, BASE)[0] == 403 and calls == [CODEX]


@pytest.mark.parametrize("error", [refuse(), fail("rate_limit_exceeded", 429), fail("provider_authentication"), fail("model_not_found", 400)])
def test_default_answers_and_is_visible(env, error):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE); errors[CODEX] = error
    status, body, headers = call(api, key, BASE)
    assert status == 200 and body["model"] == CLAUDE and body["provider"] == "Anthropic"
    assert calls == [CODEX, CLAUDE] and headers["X-Bridge-Pricing-Model"] == CLAUDE
    row = store.logs()[0]
    assert (row["model"], row["requested_model"], row["provider"]) == (CLAUDE, CODEX, "claude")


def test_healthy_model_never_switches(env):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE)
    assert call(api, key, BASE)[1]["model"] == CODEX and calls == [CODEX]
    assert store.logs()[0]["requested_model"] is None


@pytest.mark.parametrize("error", [fail("timeout", 408), fail("provider_error", 502), fail("model_mismatch", 502),
                                   refuse("reasoning_extraction"), refuse("general_harms")])
def test_unknown_execution_and_prompt_problems_stay_errors(env, error):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE); errors[CODEX] = error
    assert call(api, key, BASE)[0] == error.status and calls == [CODEX]


@pytest.mark.parametrize("extra", [{"models": [OTHER]}, {"provider": {"allow_fallbacks": False}},
                                   {"provider": {"only": ["openai"]}}, {"provider": {"ignore": ["anthropic"]}}])
def test_caller_choice_wins(env, extra):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE); errors[CODEX] = refuse(); errors[OTHER] = refuse()
    assert call(api, key, {**BASE, **extra})[0] == 403 and CLAUDE not in calls


def test_key_scope_and_excluded_or_unknown_primary(env):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE); errors[CODEX] = refuse()
    _, narrow = store.create_key("codex only", ["codex"])
    assert call(api, narrow, BASE)[0] == 403 and calls == [CODEX]
    calls.clear()
    assert call(api, key, {**BASE, "provider": {"only": ["anthropic"]}})[0] == 404
    assert call(api, key, {**BASE, "model": "openai/typo"})[1]["error"]["metadata"]["error_type"] == "model_not_found"
    assert not calls


def test_same_source(env):
    store, api, key, calls, errors = env
    use(store, codex=OTHER)
    errors[CODEX] = fail("provider_authentication")
    assert call(api, key, BASE)[0] == 503 and calls == [CODEX]
    calls.clear(); errors[CODEX] = fail("rate_limit_exceeded", 429)
    assert call(api, key, BASE)[1]["model"] == OTHER and calls == [CODEX, OTHER]
    # The default itself has nothing to fall back to.
    calls.clear(); errors[OTHER] = refuse()
    assert call(api, key, {**BASE, "model": OTHER})[0] == 403 and calls == [OTHER]


def test_switches_once(env):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE, claude=OTHER)
    errors[CODEX] = refuse(); errors[CLAUDE] = refuse("bio")
    status, body, _ = call(api, key, BASE)
    assert status == 403 and body["error"]["metadata"]["refusal_category"] == "bio" and calls == [CODEX, CLAUDE]


def test_decisions_and_probe_test_the_named_model(env):
    store, api, key, calls, errors = env
    use(store, codex=CLAUDE); errors[CODEX] = refuse()
    question = {"model": CODEX, "state": "s", "questions": {"q": {"type": "noul", "instructions": "?"}}}
    assert call(api, key, question, "/api/alpha/decisions")[0] == 403
    assert call(api, key, {"model": CODEX, "protocol": "chat"}, "/bridge/v1/models/probe")[0] == 403
    assert calls == [CODEX, CODEX]


def test_console_saves_validates_and_clears(console):
    manager, _ = console
    save = lambda value: request(manager, "/manage/settings", {"default_fallbacks": value})[0]
    assert save({"claude": CODEX, "codex": CLAUDE}) == 200
    assert request(manager)[1]["settings"]["default_fallbacks"] == {"claude": CODEX, "codex": CLAUDE}
    for bad in ({"claude": "x/unregistered", "codex": ""}, {"claude": ""}, [], {"claude": None, "codex": ""}):
        assert save(bad) == 400
    settings = request(manager)[1]["settings"]
    kept = [m for m in settings["models"] if m["id"] == CLAUDE]
    assert request(manager, "/manage/settings", {**settings, "startup": False, "models": kept})[0] == 200
    assert manager.store.get("default_fallbacks") == {"claude": "", "codex": CLAUDE}
