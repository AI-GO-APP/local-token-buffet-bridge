"""D-64: keys forbidden by the caller's schema are dropped before the unchanged validation."""
import copy
import json

import pytest

from desktop_bridge.contract import drop_undeclared
from desktop_bridge.tests.test_openrouter_compat import BASE, call, env  # noqa: F401


def obj(properties, **more):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False, **more}


S = {"type": "string"}
SCHEMA = obj({"symbol": {"type": "string", "enum": ["", "001"]}, "rows": {"type": "array", "items": obj({"n": {"type": "integer"}})}})
GOOD = {"symbol": "001", "rows": [{"n": 1}]}


def body(schema):
    return {**BASE, "response_format": {"type": "json_schema", "json_schema": {"name": "t", "strict": True, "schema": schema}}}


@pytest.mark.parametrize("value,schema,expected", [
    ({**GOOD, "symbol_note": ""}, SCHEMA, GOOD),
    ({"symbol": "001", "rows": [{"n": 1, "why": "x"}]}, SCHEMA, GOOD),
    ({"a": "x", "b": 1}, {"type": "object", "properties": {"a": S}}, {"a": "x", "b": 1}),
    ({"a": "x", "b": 1}, {"type": "object", "properties": {"a": S}, "additionalProperties": {"type": "integer"}}, {"a": "x", "b": 1}),
    ({"k": {"a": "x", "b": 1}}, {"type": "object", "additionalProperties": obj({"a": S})}, {"k": {"a": "x"}}),
    ({"o": {"a": "x", "b": 1}}, obj({"o": {"anyOf": [obj({"a": S}), {"type": "null"}]}}), {"o": {"a": "x"}}),
    ({"o": {"a": "x", "b": 1}}, obj({"o": obj({"a": S}, type=["object", "null"])}), {"o": {"a": "x"}}),
    # Two object branches: which one was meant is unknown, so nothing is touched.
    ({"o": {"a": "x", "b": 1}}, obj({"o": {"anyOf": [obj({"a": S}), obj({"b": S})]}}), {"o": {"a": "x", "b": 1}}),
    ({"o": [{"a": "x", "b": 1}, {"a": "y", "b": 2}]}, obj({"o": {"type": "array", "prefixItems": [obj({"a": S})], "items": obj({"b": S})}}),
     {"o": [{"a": "x"}, {"b": 2}]}),
    ({"x-1": 1, "b": 1}, {"type": "object", "patternProperties": {"^x-": {}}, "additionalProperties": False}, {"x-1": 1, "b": 1}),
    ({"a": "x", "b": 1}, {"allOf": [obj({"a": S})]}, {"a": "x"}),
])
def test_only_forbidden_keys_are_dropped(value, schema, expected):
    before = copy.deepcopy(value)
    assert drop_undeclared(value, schema) == expected
    assert value == before


@pytest.mark.parametrize("env", [{"reply": json.dumps({**GOOD, "symbol_note": "", "rows": [{"n": 1, "why": "x"}]})}], indirect=True)  # noqa: F811
def test_surplus_keys_no_longer_fail_the_request(env):  # noqa: F811
    store, rt, api, key, calls = env
    status, result, _ = call(api, key, body(SCHEMA))
    assert status == 200 and json.loads(result["choices"][0]["message"]["content"]) == GOOD and len(calls) == 1


@pytest.mark.parametrize("env", [{"reply": json.dumps(v)} for v in (  # noqa: F811
    {"rows": [], "symbol_note": ""}, {"symbol": "V", "rows": [], "x": 1}, {"symbol": "001", "rows": [{"n": "1", "x": 1}]})], indirect=True)
def test_wrong_answers_are_still_refused(env):  # noqa: F811
    store, rt, api, key, calls = env
    status, result, _ = call(api, key, body(SCHEMA))
    assert status == 502 and result["error"]["metadata"]["error_type"] == "invalid_structured_output"


@pytest.mark.parametrize("env", [{"reply": '{ "symbol": "001", "rows": [ {"n": 1} ] }'}], indirect=True)  # noqa: F811
def test_conforming_reply_is_returned_untouched(env):  # noqa: F811
    store, rt, api, key, calls = env
    _, result, _ = call(api, key, body(SCHEMA))
    assert result["choices"][0]["message"]["content"] == '{ "symbol": "001", "rows": [ {"n": 1} ] }'
