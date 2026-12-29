"""D-67/D-68/D-69: Claude's structured output, with the schema sent through stdin only."""
import json
import threading
from types import SimpleNamespace

import pytest

from desktop_bridge import native_schema, providers
from desktop_bridge.contract import Inference, heal_json
from desktop_bridge.tests.isolation_helpers import isolated
from desktop_bridge.tool_contract import proposal_request

S = {"type": "string"}
OPUS, HAIKU = "anthropic/claude-opus-5.5", "anthropic/claude-haiku-5.5"


def obj(properties, **more):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False, **more}


SCHEMA = obj({"private_field": S})
USAGE = {"input_tokens": 1, "output_tokens": 1}
IMAGE = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA", "detail": "auto"}}
DECLINED = {"type": "result", "is_error": True, "result": "API Error: 400 tools.1.custom.input_schema: synthetic"}


def result(**more):
    return {"type": "result", "result": "", "usage": USAGE, "modelUsage": {"test": {}}, **more}


def run(monkeypatch, tmp_path, schema, *replies, parts=None, fmt="json_schema", model=OPUS):
    calls, replies = [], list(replies)

    class Child:
        def __init__(self, command, *_):
            self.command, self.proc = command, SimpleNamespace(returncode=0)

        def communicate(self, payload, *_):
            calls.append((self.command, payload.decode()))
            reply = replies.pop(0)
            self.proc.returncode = int(bool(reply.get("is_error")))
            return json.dumps(reply).encode()

        def close(self): pass

    monkeypatch.setattr(providers, "status", lambda *_, **__: {"ready": True})
    monkeypatch.setattr(providers, "executable", lambda *_: "synthetic-cli")
    monkeypatch.setattr(providers, "Child", Child)
    spec = isolated(Inference({"provider": "claude", "native": "test", "id": model},
                              [{"role": "user", "parts": parts or [{"type": "text", "text": "private-text"}]}],
                              "private-system", None, fmt, schema))
    return calls, lambda: providers.call_claude(spec, {"timeout_s": 2}, threading.Event(), tmp_path)


@pytest.mark.parametrize("parts", [None, [{"type": "text", "text": "private-text"}, IMAGE]])
def test_schema_and_content_travel_only_through_stdin(monkeypatch, tmp_path, parts):
    calls, infer = run(monkeypatch, tmp_path, {**SCHEMA, "$schema": "synthetic"},
                       result(structured_output={"private_field": "x"}), parts=parts)
    assert infer()[0] == '{"private_field":"x"}'
    (command, payload), = calls
    assert "private" not in " ".join(command) and "--json-schema" not in command
    assert command[command.index("--input-format") + 1] == "stream-json"
    assert command[command.index("--max-turns") + 1] == "3" and command[command.index("--tools") + 1] == ""
    first, message = map(json.loads, payload.splitlines())
    assert first["request"] == {"subtype": "initialize", "jsonSchema": SCHEMA}
    assert "private-text" in json.dumps(message) and "private-system" in json.dumps(message)
    assert [p["type"] for p in message["message"]["content"]].count("image") == (1 if parts else 0)


def test_schema_declined_by_the_api_uses_the_prompt_path_once(monkeypatch, tmp_path):
    calls, infer = run(monkeypatch, tmp_path, SCHEMA, DECLINED, result(result='{"private_field":"x"}'))
    assert infer()[0] == '{"private_field":"x"}' and len(calls) == 2
    assert "initialize" not in calls[1][1] and "--input-format" not in calls[1][0]


def test_other_errors_are_not_retried(monkeypatch, tmp_path):
    calls, infer = run(monkeypatch, tmp_path, SCHEMA, {**DECLINED, "result": "API Error: 500 synthetic"})
    with pytest.raises(providers.BridgeError):
        infer()
    assert len(calls) == 1


def test_exhausted_correction_keeps_usage_and_has_no_answer(monkeypatch, tmp_path):
    calls, infer = run(monkeypatch, tmp_path, SCHEMA, result(is_error=True, subtype="error_max_turns"))
    text, usage, *_ = infer()
    assert text == "" and usage["completion_tokens"] == 1 and len(calls) == 1


def test_cli_without_the_feature_still_answers(monkeypatch, tmp_path):
    calls, infer = run(monkeypatch, tmp_path, SCHEMA, result(result='```json\n{"private_field":"x"}\n```'))
    assert infer()[0] == '{"private_field":"x"}' and len(calls) == 1


def test_json_object_uses_an_open_object(monkeypatch, tmp_path):
    calls, infer = run(monkeypatch, tmp_path, None, result(structured_output={"客戶": "x"}), fmt="json_object")
    assert infer()[0] == '{"客戶":"x"}'
    assert json.loads(calls[0][1].splitlines()[0])["request"]["jsonSchema"] == {"type": "object"}


@pytest.mark.parametrize("model", [HAIKU, "anthropic/claude-haiku-4.5", "anthropic/claude-unmeasured-9"])
@pytest.mark.parametrize("schema,fmt", [(None, "json_object"), ({"type": "object"}, "json_schema"),
                                        ({"type": "object", "additionalProperties": S}, "json_schema")])
def test_unnamed_fields_need_a_measured_model(monkeypatch, tmp_path, model, schema, fmt):
    calls, infer = run(monkeypatch, tmp_path, schema, result(result='{"a":"x"}'), fmt=fmt, model=model)
    assert infer()[0] == '{"a":"x"}' and "initialize" not in calls[0][1]
    assert native_schema.supported(SCHEMA, model)


def test_plain_text_never_uses_it(monkeypatch, tmp_path):
    calls, infer = run(monkeypatch, tmp_path, None, result(result="hello"), fmt="text")
    assert infer()[0] == "hello" and "initialize" not in calls[0][1]


@pytest.mark.parametrize("text,value", [
    ('分析如下 {"a": {"b": 1}} 完成', {"a": {"b": 1}}),
    ('```json\n{"a": 1}\n```', {"a": 1}),
    ('{"a": 1,}', None),              # syntax repair stays opt-in
    ('{"a": 1} 或 {"a": 2}', None),   # two answers: do not choose for the caller
    ('結果 [{"a": 1}]', None),         # an array is not an object
    ("沒有 JSON", None),
])
def test_only_a_single_valid_object_is_extracted(text, value):
    assert heal_json(text, repair=False) == value


def test_tool_envelope_is_supported():
    body = proposal_request({"messages": [{"role": "user", "content": "x"}],
                             "tools": [{"type": "function", "function": {"name": "f"}}]})
    assert native_schema.supported(body["response_format"]["json_schema"]["schema"], HAIKU)


@pytest.mark.parametrize("schema,expected", [
    (obj({"rows": {"type": "array", "minItems": 1, "items": obj({"v": {"anyOf": [obj({"a": S}), {"type": "null"}]}})}}), True),
    ({"type": "object", "additionalProperties": {"type": "integer"}}, True),
    (obj({f"f{i}": S for i in range(20)}), True),
    (obj({f"f{i}": S for i in range(21)}), False),
    (obj({"客戶": S}), False),
    (obj({"o": obj({"a/b": S})}), False),
    ({"type": "object", "properties": {"a": S}, "anyOf": [{"required": ["a"]}]}, False),
    (obj({"a": {"type": "string", "pattern": "(?P<x>a)"}}), False),
    (obj({"a": True}), False),
    ({"type": "object", "patternProperties": {"^x": S}}, False),
])
def test_only_known_good_shapes_use_it(monkeypatch, tmp_path, schema, expected):
    assert native_schema.supported(schema, OPUS) is expected
    calls, infer = run(monkeypatch, tmp_path, schema, result(result="{}"))
    infer()
    assert ("initialize" in calls[0][1]) is expected
