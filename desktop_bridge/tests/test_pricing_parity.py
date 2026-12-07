"""OpenRouter price parity (D-55): override rules, verbatim listings, lifetime key usage, response shapes."""
import json
import time
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from desktop_bridge.errors import BridgeError
from desktop_bridge.pricing import Catalog, Quote, RETRY, TTL, clean_listing, clean_rates
from desktop_bridge.store import Store
from desktop_bridge.tests.test_openrouter_compat import BASE, CODEX, call, env  # noqa: F401  (fixture)

MODEL = {"id": CODEX, "provider": "codex", "native": "gpt-6-astra"}
# Required fields from OpenRouter's published OpenAPI document (openrouter.ai/openapi.json).
KEY_FIELDS = {"label", "limit", "usage", "usage_daily", "usage_weekly", "usage_monthly", "byok_usage",
    "byok_usage_daily", "byok_usage_weekly", "byok_usage_monthly", "is_free_tier", "is_management_key",
    "is_provisioning_key", "limit_remaining", "limit_reset", "include_byok_in_limit", "budgets",
    "effective_budget", "creator_user_id", "organization_id", "workspace_id", "allowed_data_regions",
    "free_model_daily_requests", "rate_limit"}
GENERATION_FIELDS = {"id", "upstream_id", "total_cost", "cache_discount", "upstream_inference_cost", "created_at",
    "model", "app_id", "streamed", "cancelled", "provider_name", "latency", "moderation_latency", "generation_time",
    "finish_reason", "service_tier", "tokens_prompt", "tokens_completion", "native_tokens_prompt",
    "native_tokens_completion", "native_tokens_completion_images", "native_tokens_reasoning", "native_tokens_cached",
    "num_media_prompt", "num_input_audio_prompt", "num_media_completion", "num_search_results", "num_fetches",
    "web_search_engine", "origin", "usage", "is_byok", "native_finish_reason", "external_user", "api_type",
    "preset_id", "router", "provider_responses", "user_agent", "http_referer", "data_region", "workspace_id"}
MODEL_FIELDS = {"id", "canonical_slug", "name", "created", "pricing", "context_length", "architecture",
    "top_provider", "per_request_limits", "supported_parameters", "default_parameters", "supported_voices",
    "links", "endpoints"}
ENDPOINT_FIELDS = {"name", "model_id", "model_name", "context_length", "pricing", "provider_name", "tag",
    "service_tier", "quantization", "max_completion_tokens", "max_prompt_tokens", "supported_parameters",
    "supports_tool_choice", "uptime_last_30m", "uptime_last_5m", "uptime_last_1d", "supports_implicit_caching",
    "native_tools", "supports_diarization", "latency_last_30m", "throughput_last_30m"}


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


def cost(rates, prompt, moment):
    return Quote("m", 1, clean_rates(rates)).usage({"prompt_tokens": prompt, "completion_tokens": 0}, at=moment)["cost"]


def test_later_override_wins_and_order_is_not_resorted():
    rates = {"prompt": "1", "completion": "0", "overrides": [
        {"min_prompt_tokens": 10, "prompt": "3"}, {"min_prompt_tokens": 5, "prompt": "2"}]}
    assert cost(rates, 11, 0) == 22  # both apply; the later entry (2) wins, as OpenRouter documents
    assert cost(rates, 6, 0) == 12 and cost(rates, 5, 0) == 5


def test_utc_window_wraps_midnight_and_days_scope_it():
    rates = {"prompt": "1", "completion": "0", "overrides": [
        {"utc_start": 1500, "utc_end": 100, "prompt": "0.5"},
        {"utc_days": ["saturday"], "prompt": "0.25"}]}
    assert cost(rates, 4, at("2026-12-07T15:00:00")) == 2  # Monday, window start is inclusive
    assert cost(rates, 4, at("2026-12-08T00:59:00")) == 2
    assert cost(rates, 4, at("2026-12-08T01:00:00")) == 4  # end is exclusive
    assert cost(rates, 4, at("2026-12-12T10:00:00")) == 1  # Saturday, outside the window


@pytest.mark.parametrize("row", [{"unknown_condition": 1, "prompt": "1"}, {"utc_start": 100, "prompt": "1"},
    {"utc_days": ["someday"], "prompt": "1"}, {"min_prompt_tokens": -1, "prompt": "1"}])
def test_unverifiable_override_leaves_model_unpriced(row):
    with pytest.raises(ValueError):
        clean_rates({"prompt": "1", "completion": "1", "overrides": [row]})


def test_cache_discount_matches_cache_pricing():
    rates = {"prompt": "0.000002", "completion": "0", "input_cache_read": "0.0000002", "input_cache_write": "0.0000025"}
    quote = Quote("m", 1, rates)
    usage, discount = quote.bill({"prompt_tokens": 1000, "completion_tokens": 0,
                                  "prompt_tokens_details": {"cached_tokens": 600, "cache_write_tokens": 100}})
    expected = Decimal(700) * Decimal("0.000002") - (Decimal(600) * Decimal("0.0000002") + Decimal(100) * Decimal("0.0000025"))
    assert discount == float(expected) and discount > 0
    assert quote.bill({"prompt_tokens": 10, "completion_tokens": 1})[1] is None


def test_listing_keeps_openrouter_strings_overrides_and_unbilled_prices():
    raw = {"prompt": "0.0000001", "completion": "0.00001", "web_search": "0.01", "input_cache_read": "0.0000001",
           "overrides": [{"min_prompt_tokens": 272000, "prompt": "0.000004"}], "nested": {"x": 1}}
    listing = clean_listing(raw)
    assert listing == {k: v for k, v in raw.items() if k != "nested"}
    assert clean_rates(raw)["prompt"] == "1E-7"  # billing form is internal only, never listed


def test_listing_refreshes_stale_or_legacy_cache_and_backs_off(tmp_path):
    clock = [1000.0]; calls = []
    def fetch():
        calls.append(1)
        return {"data": [{"id": CODEX, "pricing": {"prompt": "0.0000001", "completion": "0.000002"}}]}
    (tmp_path / "openrouter-pricing.json").write_text(json.dumps({"source": "https://openrouter.ai/api/v1/models",
        "fetched_at": clock[0], "models": {CODEX: {"prompt": "1E-7", "completion": "0.000002"}}}))
    catalog = Catalog(tmp_path, loader=fetch, clock=lambda: clock[0])
    assert catalog.listing(MODEL)["prompt"] == "0.0000001" and len(calls) == 1  # legacy cache had no listing
    catalog.listing(MODEL); catalog.listing({"id": "openai/unlisted", "provider": "codex", "native": "unlisted"})
    assert len(calls) == 1  # fresh: an unlisted model never triggers a refetch
    clock[0] += TTL
    catalog.loader = lambda: (_ for _ in ()).throw(OSError("offline"))
    assert catalog.listing(MODEL)["prompt"] == "0.0000001"  # last fetched object kept on failure
    catalog.loader = fetch
    clock[0] += RETRY - 1; catalog.listing(MODEL); assert len(calls) == 1
    clock[0] += 1; catalog.listing(MODEL); assert len(calls) == 2
    with pytest.raises(BridgeError):
        Catalog(tmp_path / "empty", loader=lambda: (_ for _ in ()).throw(OSError()), clock=lambda: 0).quote(MODEL)
    assert Catalog(tmp_path / "empty2", loader=lambda: (_ for _ in ()).throw(OSError()), clock=lambda: 0).listing(MODEL) is None


def test_key_usage_is_lifetime_across_retention_and_clear(tmp_path):
    store = Store(tmp_path)
    try:
        kid, _ = store.create_key("usage")
        now = at("2026-12-09T12:00:00")  # Wednesday
        rows = [("a", now - 3600, 1.0), ("b", at("2026-12-07T10:00:00"), 2.0), ("c", at("2026-12-01T10:00:00"), 4.0),
                ("d", at("2026-10-01T10:00:00"), 8.0)]
        with store.lock, store.db:
            for rid, created, spent in rows:
                store.db.execute("insert into requests (id,key_id,created_ts,status,cost_usd) values (?,?,?,?,?)",
                                 (rid, kid, created, "completed", spent))
        expected = {"usage": 15.0, "usage_daily": 1.0, "usage_weekly": 3.0, "usage_monthly": 7.0}
        assert store.key_usage(kid, now) == expected
        store.prune()  # 30-day retention removes the October receipt
        assert store.db.execute("select count(*) from requests").fetchone()[0] < 4
        assert store.key_usage(kid, now) == expected
        store.prune(all_finished=True)
        assert store.db.execute("select count(*) from requests").fetchone()[0] == 0
        assert store.key_usage(kid, now) == expected
        assert store.key_usage("other", now)["usage"] == 0
    finally:
        store.close()


def test_openrouter_response_fields_are_complete(env):  # noqa: F811
    store, rt, api, key, calls = env
    _, result, _ = call(api, key, BASE)
    generation = call(api, key, path="/api/v1/generation?id=" + result["id"])[1]["data"]
    assert GENERATION_FIELDS <= set(generation)
    assert generation["finish_reason"] == "stop" and generation["total_cost"] == result["usage"]["cost"]
    assert generation["cache_discount"] is None and generation["api_type"] == "completions"
    info = call(api, key, path="/api/v1/key")[1]["data"]
    assert KEY_FIELDS <= set(info) and info["usage"] == info["usage_daily"] == result["usage"]["cost"]
    models = call(api, key, path="/api/v1/models")[1]["data"]
    model = next(m for m in models if m["id"] == CODEX)
    assert MODEL_FIELDS <= set(model) and model["links"]["details"] == "/api/v1/models/" + CODEX + "/endpoints"
    assert model["pricing"] == {"prompt": "0.000001", "completion": "0.000002"}
    endpoint = call(api, key, path="/api/v1/models/" + CODEX + "/endpoints")[1]["data"]["endpoints"][0]
    assert ENDPOINT_FIELDS <= set(endpoint) and endpoint["pricing"]["discount"] == 0 and endpoint["tag"] == "openai"
