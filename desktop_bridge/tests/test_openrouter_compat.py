"""OpenRouter parameter compatibility (D-51/D-52): policy, routing, history, healing, metadata reads."""
import json
import types
import urllib.error
import urllib.request

import pytest

from desktop_bridge.errors import BridgeError
from desktop_bridge.management import ManagementServer
from desktop_bridge.service import ApiServer, Runtime, ignored_header
from desktop_bridge.store import Store

CLAUDE, CODEX = "anthropic/claude-haiku-4.5", "openai/gpt-6-astra"
BASE = {"model": CODEX, "messages": [{"role": "user", "content": "synthetic"}]}


def call(api, key, body=None, path="/api/v1/chat/completions"):
    req = urllib.request.Request(f"http://127.0.0.1:{api.port}" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, json.loads(r.read()), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), dict(e.headers)


def make(tmp_path, policy="strict", reply="PONG", fail=()):
    store = Store(tmp_path)
    if policy != "strict":
        with store.lock, store.db:
            store.db.execute("insert or replace into settings values (?,?)", ("parameter_policy", json.dumps(policy)))
    _, key = store.create_key("compat")
    calls = []
    def runner(spec, settings, cancel):
        calls.append(spec)
        if spec.model["id"] in fail:
            raise BridgeError(503, fail[spec.model["id"]], "synthetic failure")
        return reply, {"prompt_tokens": 10, "completion_tokens": 2}, "stop"
    rt = Runtime(store, runner)
    api = ApiServer(rt, 0)
    api.start()
    return store, rt, api, key, calls


@pytest.fixture
def env(tmp_path, request):
    params = getattr(request, "param", {})
    store, rt, api, key, calls = make(tmp_path, **params)
    yield store, rt, api, key, calls
    rt.stop(); api.stop(); store.close()


@pytest.mark.parametrize("env", [{"policy": "openrouter"}], indirect=True)
def test_openrouter_policy_drops_and_reports(env):
    store, rt, api, key, calls = env
    status, body, headers = call(api, key, {**BASE, "temperature": .2, "max_tokens": 50, "seed": 1, "top_p": None})
    assert status == 200 and len(calls) == 1
    assert headers["X-Bridge-Ignored-Parameters"] == "temperature,max_tokens,seed"
    # require_parameters restores the strict refusal per request, like OpenRouter.
    status, body, _ = call(api, key, {**BASE, "temperature": .2, "provider": {"require_parameters": True}})
    assert status == 400 and body["error"]["metadata"]["parameter"] == "temperature" and len(calls) == 1
    for blocked in ({"stream": True}, {"unknown": 1}, {"plugins": [{"id": "web"}]}, {"model": CODEX + ":online"}):
        assert call(api, key, {**BASE, **blocked})[0] == 400
    status, body, _ = call(api, key, {**BASE, "temperature": 1}, "/bridge/v1/preflight")
    assert status == 200 and body["ignored_parameters"] == ["temperature"]


def test_strict_policy_is_default(env):
    store, rt, api, key, calls = env
    assert store.get("parameter_policy") == "strict"
    status, body, _ = call(api, key, {**BASE, "temperature": .2})
    assert status == 400 and body["error"]["metadata"]["error_type"] == "unsupported_parameter" and not calls


def test_compatible_fields_accepted_in_strict(env):
    store, rt, api, key, calls = env
    body = {**BASE, "cache_control": {"type": "ephemeral"}, "trace": {"trace_id": "t"}, "stream": False,
            "stream_options": {"include_usage": True}, "route": "fallback", "plugins": [{"id": "response-healing"}],
            "provider": {"order": ["openai"], "sort": "price", "data_collection": "deny"},
            "messages": [{"role": "system", "name": "ops", "content": [{"type": "text", "text": "S", "cache_control": {"type": "ephemeral"}}]},
                         {"role": "user", "name": "amy", "content": [{"type": "text", "text": "U", "cache_control": {"type": "ephemeral"}}]}]}
    status, result, headers = call(api, key, body)
    assert status == 200 and "X-Bridge-Ignored-Parameters" not in headers
    assert result["provider"] == "OpenAI" and result["choices"][0]["native_finish_reason"] == "stop"
    assert result["usage"]["is_byok"] is False and headers["X-Generation-Id"] == result["id"]


def test_claude_history_serialization_keeps_roles_names_and_images(env):
    store, rt, api, key, calls = env
    image = "data:image/png;base64,iVBORw0KGgo="
    body = {"model": CLAUDE, "messages": [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "name": "amy", "content": [{"type": "text", "text": "look"}, {"type": "image_url", "image_url": {"url": image}}]},
        {"role": "assistant", "content": "a cat"},
        {"role": "user", "content": "colour?"}]}
    assert call(api, key, body)[0] == 200
    spec = calls[-1]
    text = spec.messages[0]["parts"][0]["text"]
    conversation = json.loads(text)["conversation"]
    assert [t["role"] for t in conversation] == ["user", "assistant", "user"]
    assert conversation[0] == {"role": "user", "content": "look\n[image 1]", "name": "amy"}
    assert spec.messages[0]["parts"][1]["image_url"]["url"] == image
    assert spec.system.startswith("Be brief.") and "serialized conversation" in spec.system


@pytest.mark.parametrize("env", [{"fail": {CODEX: "provider_authentication"}}], indirect=True)
def test_models_fallback_only_before_usage(env):
    store, rt, api, key, calls = env
    status, result, headers = call(api, key, {**BASE, "models": [CLAUDE]})
    assert status == 200 and result["model"] == CLAUDE and result["provider"] == "Anthropic"
    assert [c.model["id"] for c in calls] == [CODEX, CLAUDE]
    assert headers["X-Bridge-Pricing-Model"] == CLAUDE
    assert store.logs()[0]["model"] == CLAUDE


@pytest.mark.parametrize("env", [{"fail": {CODEX: "provider_error"}}], indirect=True)
def test_models_fallback_not_used_for_unknown_execution(env):
    store, rt, api, key, calls = env
    assert call(api, key, {**BASE, "models": [CLAUDE]})[0] == 503
    assert [c.model["id"] for c in calls] == [CODEX]


def test_provider_preferences_filter_candidates(env):
    store, rt, api, key, calls = env
    status, result, _ = call(api, key, {"model": CLAUDE, "models": [CODEX], "messages": BASE["messages"],
                                        "provider": {"only": ["openai"]}})
    assert status == 200 and result["model"] == CODEX
    assert call(api, key, {**BASE, "provider": {"ignore": ["OpenAI"]}})[0] == 404
    assert call(api, key, {**BASE, "provider": {"zdr": True}})[1]["error"]["metadata"]["error_type"] == "no_endpoints_found"
    assert call(api, key, {**BASE, "provider": {"quantizations": ["fp8"]}})[0] == 404
    assert call(api, key, {**BASE, "provider": {"quantizations": ["unknown"]}})[0] == 200
    # Test catalog: $1 per million prompt tokens, $2 per million completion tokens.
    assert call(api, key, {**BASE, "provider": {"max_price": {"prompt": 0.5}}})[0] == 404
    assert call(api, key, {**BASE, "provider": {"max_price": {"prompt": 1, "completion": "2"}}})[0] == 200
    assert call(api, key, {**BASE, "provider": {"allow_fallbacks": False, "order": ["anthropic"]}})[0] == 404
    for bad in ({"order": "openai"}, {"zdr": "yes"}, {"max_price": {"prompt": -1}}, {"nope": 1}, {"sort": "random"}):
        assert call(api, key, {**BASE, "provider": bad})[0] == 400


@pytest.mark.parametrize("env", [{"policy": "openrouter"}], indirect=True)
def test_reasoning_and_variants(env):
    store, rt, api, key, calls = env
    assert call(api, key, {**BASE, "model": CODEX + ":thinking"})[0] == 200 and calls[-1].effort == "medium"
    assert call(api, key, {**BASE, "reasoning": {"enabled": True, "exclude": True}})[0] == 200
    assert calls[-1].effort == "medium" and calls[-1].reasoning_exclude
    status, _, headers = call(api, key, {**BASE, "model": CODEX + ":nitro", "reasoning": {"max_tokens": 100, "summary": "auto"}})
    assert status == 200 and headers["X-Bridge-Ignored-Parameters"] == "model:nitro,reasoning.max_tokens,reasoning.summary"
    assert call(api, key, {**BASE, "reasoning": {"effort": "high", "max_tokens": 10}})[0] == 400
    assert call(api, key, {**BASE, "reasoning_effort": "minimal"})[2]["X-Bridge-Ignored-Parameters"] == "reasoning.effort"


def test_variant_refused_in_strict(env):
    store, rt, api, key, calls = env
    assert call(api, key, {**BASE, "model": CODEX + ":nitro"})[0] == 400
    assert call(api, key, {**BASE, "model": CODEX + ":thinking"})[0] == 200


@pytest.mark.parametrize("env", [{"reply": '```json\n{"a": 1,}\n```'}], indirect=True)
def test_response_healing_repairs_syntax_once(env):
    store, rt, api, key, calls = env
    body = {**BASE, "response_format": {"type": "json_object"}}
    assert call(api, key, body)[0] == 502
    status, result, _ = call(api, key, {**body, "plugins": [{"id": "response-healing"}]})
    assert status == 200 and json.loads(result["choices"][0]["message"]["content"]) == {"a": 1}


@pytest.mark.parametrize("env", [{"reply": '說明 {"a": 1} 結束'}], indirect=True)
def test_text_around_the_object_is_dropped_only_for_json_object(env):
    store, rt, api, key, calls = env
    status, result, _ = call(api, key, {**BASE, "response_format": {"type": "json_object"}})
    assert status == 200 and result["choices"][0]["message"]["content"] == '{"a":1}'
    schema = {"type": "json_schema", "json_schema": {"name": "s", "schema": {"type": "object"}}}
    assert call(api, key, {**BASE, "response_format": schema})[0] == 502


def test_tool_mode_accepts_names_and_cache_control(env):
    store, rt, api, key, calls = env
    rt.runner = lambda spec, settings, cancel: ('{"content":"hi","calls":[]}', {"prompt_tokens": 5, "completion_tokens": 1}, "stop")
    tools = [{"type": "function", "cache_control": {"type": "ephemeral"},
              "function": {"name": "sum", "parameters": {"type": "object", "properties": {}}}}]
    body = {**BASE, "tools": tools, "messages": [
        {"role": "system", "content": [{"type": "text", "text": "S", "cache_control": {"type": "ephemeral"}}]},
        {"role": "user", "name": "amy", "content": "hello"}]}
    status, result, _ = call(api, key, body)
    assert status == 200 and result["choices"][0]["message"]["content"] == "hi"


def test_openrouter_metadata_reads(env):
    store, rt, api, key, calls = env
    _, result, _ = call(api, key, BASE)
    status, generation, _ = call(api, key, path="/api/v1/generation?id=" + result["id"])
    assert status == 200 and generation["data"]["id"] == result["id"]
    assert generation["data"]["total_cost"] == result["usage"]["cost"] and generation["data"]["provider_name"] == "OpenAI"
    assert call(api, key, path="/api/v1/generation?id=gen-" + "0" * 32)[0] == 404
    assert call(api, key, path="/api/v1/generation?id=nope")[0] == 400
    _, other = store.create_key("other")
    assert call(api, other, path="/api/v1/generation?id=" + result["id"])[0] == 404
    status, info, _ = call(api, key, path="/api/v1/key")
    assert status == 200 and info["data"]["label"] == "compat" and info["data"]["usage"] == result["usage"]["cost"]
    assert call(api, key, path="/api/v1/tools")[1] == {"data": []}
    status, models, _ = call(api, key, path="/api/v1/models")
    model = next(m for m in models["data"] if m["id"] == CODEX)
    assert model["pricing"]["prompt"] == "0.000001" and model["architecture"]["output_modalities"] == ["text"]
    status, endpoints, _ = call(api, key, path="/api/v1/models/" + CODEX + "/endpoints")
    assert status == 200 and endpoints["data"]["endpoints"][0]["provider_name"] == "OpenAI"
    assert call(api, key, path="/api/v1/models/openai/missing/endpoints")[0] == 404


def test_policy_setter_is_narrow(tmp_path):
    store = Store(tmp_path)
    try:
        fake = types.SimpleNamespace(store=store, runtime=None)
        ManagementServer.save_settings(fake, {"parameter_policy": "openrouter"})
        assert store.get("parameter_policy") == "openrouter"
        with pytest.raises(ValueError):
            ManagementServer.save_settings(fake, {"parameter_policy": "loose"})
        assert store.get("parameter_policy") == "openrouter"
    finally:
        store.close()


def test_ignored_header_stays_within_relay_allowlist():
    value = ignored_header(["reasoning.max_tokens"] * 30)
    assert len(value) <= 200 and value.endswith(",...")


def test_relay_allows_only_validated_metadata_paths():
    from desktop_bridge.relay import allowed_path
    gen = "/api/v1/generation?id=gen-" + "a" * 32
    assert allowed_path("GET", gen) and allowed_path("GET", "/api/v1/key") and allowed_path("GET", "/api/v1/tools")
    assert allowed_path("GET", "/api/v1/models/openai/gpt-6-astra/endpoints")
    for path in ("/api/v1/generation?id=x", gen + "&a=1", "/api/v1/models/a/b/c/endpoints"):
        assert not allowed_path("GET", path)
    assert not allowed_path("POST", gen)
