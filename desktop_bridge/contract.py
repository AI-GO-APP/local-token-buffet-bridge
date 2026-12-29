from __future__ import annotations

import base64
import dataclasses
import json
import re
from dataclasses import dataclass, field
from .schema_guard import check_schemas

from .errors import BridgeError
from .limits import CLAUDE_MAX_IMAGE_BASE64

# OpenRouter chat-completions top-level fields, grouped by what Bridge does with them.
# SUPPORTED: real behavior, or a no-op whose effect the CLI already provides (automatic caching).
SUPPORTED = {"messages", "model", "models", "route", "stream", "stream_options", "response_format", "reasoning",
    "reasoning_effort", "user", "metadata", "session_id", "provider", "plugins", "cache_control", "trace",
    "tools", "tool_choice", "parallel_tool_calls"}
# IGNORABLE: no equivalent CLI control (yet). parameter_policy decides: "strict" answers 400,
# "openrouter" drops them like OpenRouter does and reports their names (D-51).
IGNORABLE = {"frequency_penalty", "logit_bias", "logprobs", "max_completion_tokens", "max_tokens",
    "min_p", "prediction", "presence_penalty", "prompt_cache_key", "prompt_cache_options",
    "repetition_penalty", "seed", "service_tier", "stop", "temperature", "top_a", "top_k", "top_logprobs",
    "top_p", "verbosity", "modalities", "image_config", "debug", "deferred_tools", "stop_server_tools_when"}
KNOWN = SUPPORTED | IGNORABLE
POLICIES = {"strict", "openrouter"}
PROVIDER_SLUGS = {"claude": "anthropic", "codex": "openai"}
PROVIDER_NAMES = {"claude": "Anthropic", "codex": "OpenAI"}
# Variant suffixes with one endpoint per model: dropped and reported, never a different model.
DROPPABLE_SUFFIXES = {"free", "nitro", "floor", "exacto", "extended", "beta"}
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
ROUTER_PLUGINS = {"web", "auto-router", "auto-beta-router", "pareto-router", "fusion", "switchyard-router",
    "jev-router", "decisions-router"}
REPORTED_PLUGINS = {"context-compression", "moderation", "alignment", "armor"}
CONVERSATION_NOTE = ("The user content is a serialized conversation. Continue it: reply as the assistant to its "
    "final user message, using earlier turns as context. Do not mention the serialization.")
IMAGE_NOTE = (' Conversation turns may reference images as "[image N]"; those images are attached after the '
    'serialized conversation, in order (the first attached image is image 1).')


def bad(parameter, message="此參數目前沒有等價的 CLI 實作，請移除後重試。"):
    raise BridgeError(400, "unsupported_parameter", message, parameter)


def invalid(parameter, message):
    raise BridgeError(400, "invalid_request", message, parameter)


@dataclass
class Inference:
    model: dict
    messages: list
    system: str
    effort: str | None
    format: str
    schema: dict | None
    tool_proposals: bool = False
    tool_schemas: dict | None = None
    generated_schema: bool = False
    # OpenRouter compatibility (D-51/D-52); appended so positional construction stays valid.
    fallbacks: list = field(default_factory=list)
    device_fallback: bool = False  # fallbacks came from the owner's setting, not the caller (D-66).
    provider_preferences: dict = field(default_factory=dict)
    ignored: list = field(default_factory=list)
    healing: bool = False
    reasoning_exclude: bool = False
    key_profile: object | None = None  # The caller key's isolated CLI profile, set at execution.


class Fields:
    """Records dropped fields under the openrouter policy; refuses them under strict (D-51)."""
    def __init__(self, settings, body):
        self.strict = (settings.get("parameter_policy") or "strict") != "openrouter"
        provider = body.get("provider")
        self.required = isinstance(provider, dict) and provider.get("require_parameters") is True
        self.names = []

    def drop(self, name, message="此參數目前沒有等價的 CLI 實作，請移除後重試。"):
        if self.strict or self.required:
            bad(name, message)
        if name not in self.names:
            self.names.append(name)


def _string_list(value, name, limit=64):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(v, str) or not 0 < len(v) <= 128 for v in value):
        invalid(name, name + " 必須是字串陣列。")
    return value


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError()
    return float(value)


def parse_provider(provider):
    """Validate OpenRouter ProviderPreferences; the Runtime evaluates them against candidate models."""
    if provider is None:
        return {}
    if not isinstance(provider, dict):
        invalid("provider", "provider 必須是 object。")
    allowed = {"order", "only", "ignore", "allow_fallbacks", "require_parameters", "data_collection", "zdr",
               "enforce_distillable_text", "tee", "quantizations", "sort", "max_price", "preferred_max_latency",
               "preferred_min_throughput", "options"}
    for name in provider:
        if name not in allowed:
            invalid("provider." + name, "provider 沒有這個欄位。")
    clean = {}
    for name in ("order", "only", "ignore", "quantizations"):
        if provider.get(name) is not None:
            clean[name] = [v.lower() for v in _string_list(provider[name], "provider." + name)]
    for name in ("allow_fallbacks", "require_parameters", "zdr", "enforce_distillable_text", "tee"):
        if provider.get(name) is not None:
            if not isinstance(provider[name], bool):
                invalid("provider." + name, name + " 必須是 boolean 或 null。")
            clean[name] = provider[name]
    if provider.get("data_collection") is not None:
        if provider["data_collection"] not in ("deny", "allow"):
            invalid("provider.data_collection", "data_collection 必須是 deny 或 allow。")
        clean["data_collection"] = provider["data_collection"]
    sort = provider.get("sort")
    if sort is not None and not (sort in ("price", "throughput", "latency", "exacto")
                                 or isinstance(sort, dict) and isinstance(sort.get("by"), str)):
        invalid("provider.sort", "sort 必須是 price、throughput、latency、exacto 或 {by}。")
    for name in ("preferred_max_latency", "preferred_min_throughput"):
        value = provider.get(name)
        if value is None:
            continue
        try:
            if not all(_number(v) >= 0 for v in (value.values() if isinstance(value, dict) else [value])):
                raise ValueError()
        except ValueError:
            invalid("provider." + name, name + " 必須是非負數或百分位 object。")
    if provider.get("max_price") is not None:
        price = provider["max_price"]
        if not isinstance(price, dict) or set(price) - {"prompt", "completion", "request", "image", "audio"}:
            invalid("provider.max_price", "max_price 只接受 prompt、completion、request、image、audio。")
        try:
            clean["max_price"] = {k: _number(v) for k, v in price.items()}
            if not all(v >= 0 for v in clean["max_price"].values()):
                raise ValueError()
        except ValueError:
            invalid("provider.max_price", "max_price 必須是非負數。")
    if provider.get("options") is not None and not isinstance(provider["options"], dict):
        invalid("provider.options", "options 必須是 object。")
    return clean


def provider_allows(model, preferences, rates=None):
    """OpenRouter provider filters applied to Bridge's single endpoint per model (D-52)."""
    slug = PROVIDER_SLUGS[model["provider"]]
    if "only" in preferences and slug not in preferences["only"]:
        return False
    if slug in preferences.get("ignore", []):
        return False
    if preferences.get("allow_fallbacks") is False and "order" in preferences and slug not in preferences["order"]:
        return False
    # Guarantees the signed-in subscription cannot evidence are never claimed.
    if preferences.get("zdr") or preferences.get("tee") or preferences.get("enforce_distillable_text"):
        return False
    if "quantizations" in preferences and "unknown" not in preferences["quantizations"]:
        return False
    price = preferences.get("max_price") or {}
    if rates and price:
        # OpenRouter max_price is USD per million tokens (request: USD per request).
        actual = {"prompt": float(rates["prompt"]) * 1e6, "completion": float(rates["completion"]) * 1e6,
                  "request": float(rates.get("request", 0))}
        if any(name in price and actual[name] > price[name] for name in actual):
            return False
    return True


def _resolve(model_id, settings, caller, fields, parameter):
    if not isinstance(model_id, str):
        invalid(parameter, "model 必須是 string；可省略但不可 null。")
    if model_id in {"auto", "openrouter/auto"}:
        model_id = settings.get("default_model")
    models = settings.get("models")
    model = next((m for m in models if m["id"] == model_id), None)
    variant = None
    if model is None and ":" in model_id:
        base, _, suffix = model_id.rpartition(":")
        candidate = next((m for m in models if m["id"] == base), None)
        if candidate is not None:
            if suffix == "thinking":
                model, variant = candidate, "thinking"
            elif suffix in DROPPABLE_SUFFIXES:
                fields.drop("model:" + suffix, "Bridge 每個模型只有一個執行端點，不支援此模型變體。")
                model = candidate
            elif suffix == "online":
                bad("model:online", "網路搜尋尚未支援；請移除 :online。")
    if model is None:
        raise BridgeError(400, "model_not_found", "模型未設定；請先 GET /api/v1/models 查看可用模型。", parameter)
    if model["provider"] not in caller["providers"]:
        raise BridgeError(403, "forbidden", "這把 Key 未開放此模型來源。", parameter)
    return model, variant


def _content_parts(content, model, fields):
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if not isinstance(content, list) or not content:
        invalid("messages.content", "content 必須是 string 或非空 content parts。")
    parts = []
    for part in content:
        if not isinstance(part, dict):
            invalid("messages.content", "content part 必須是 object。")
        if part.get("cache_control") is not None and not isinstance(part["cache_control"], dict):
            invalid("messages.content.cache_control", "cache_control 必須是 object。")
        # The CLIs cache prompts automatically; a breakpoint has no separate control (D-51).
        keys = set(part) - {"cache_control"}
        if part.get("type") == "text" and keys == {"type", "text"} and isinstance(part["text"], str):
            parts.append({"type": "text", "text": part["text"]})
        elif part.get("type") == "image_url" and keys == {"type", "image_url"} and isinstance(part["image_url"], dict):
            image = part["image_url"]
            detail = image.get("detail", "auto")
            if set(image) - {"url", "detail"} or not isinstance(detail, str) or detail not in {"auto", "low", "high"}:
                bad("messages.content.image_url")
            if detail != "auto" and model["provider"] == "claude":
                fields.drop("messages.content.image_url.detail", "Claude 只支援 detail=auto。")
                detail = "auto"
            url = image.get("url")
            if not isinstance(url, str) or not re.fullmatch(r"data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+", url):
                bad("messages.content.image_url.url", "P1 圖片請使用 base64 data URL；不會下載遠端 URL 或建立本機圖片檔。")
            try:
                raw = base64.b64decode(url.split(",", 1)[1], validate=True)
            except ValueError:
                raise BridgeError(400, "invalid_request", "圖片 base64 無效。", "messages.content") from None
            if not raw:
                raise BridgeError(400, "invalid_request", "圖片內容不可為空。", "messages.content")
            # Per-image ceiling follows the provider (D-50): Claude API 10 MB base64;
            # Codex resizes images itself, so only the request ceiling applies.
            if model["provider"] == "claude" and len(url.split(",", 1)[1]) > CLAUDE_MAX_IMAGE_BASE64:
                raise BridgeError(413, "request_too_large", "Claude 單張圖片上限為 10 MB（base64 編碼後，同 Claude API）。")
            parts.append({"type": "image_url", "image_url": {"url": url, "detail": detail}})
        else:
            bad("messages.content", "P1 content 支援文字與 image_url。")
    return parts


def _reasoning(body, fields):
    effort = body.get("reasoning_effort")
    exclude = False
    reasoning = body.get("reasoning")
    if reasoning is not None:
        if not isinstance(reasoning, dict) or set(reasoning) - {"effort", "enabled", "exclude", "max_tokens", "summary", "context", "mode"}:
            bad("reasoning", "reasoning 支援 effort、enabled、exclude、max_tokens、summary、context、mode。")
        other = reasoning.get("effort")
        if effort is not None and other is not None and effort != other:
            invalid("reasoning", "reasoning 與 reasoning_effort 不可互相衝突。")
        effort = effort if effort is not None else other
        if reasoning.get("max_tokens") is not None:
            if effort is not None:
                invalid("reasoning", "reasoning.effort 與 reasoning.max_tokens 只能指定一個。")
            budget = reasoning["max_tokens"]
            if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
                invalid("reasoning.max_tokens", "reasoning.max_tokens 必須是非負整數。")
            fields.drop("reasoning.max_tokens", "CLI 沒有已驗證的思考 token 預算控制。")
        for name in ("summary", "context", "mode"):
            if reasoning.get(name) is not None:
                if not isinstance(reasoning[name], str):
                    invalid("reasoning." + name, "reasoning." + name + " 必須是 string。")
                fields.drop("reasoning." + name, "CLI 沒有已驗證的對應控制。")
        if reasoning.get("exclude") is not None:
            if not isinstance(reasoning["exclude"], bool):
                invalid("reasoning.exclude", "exclude 必須是 boolean。")
            exclude = reasoning["exclude"]
        enabled = reasoning.get("enabled")
        if enabled is not None:
            if not isinstance(enabled, bool):
                invalid("reasoning.enabled", "enabled 必須是 boolean。")
            if enabled and effort is None:
                effort = "medium"  # OpenRouter's default effort for enabled=true.
            if not enabled:
                fields.drop("reasoning.enabled", "CLI 無法完全關閉模型思考。")
    if effort is not None:
        if not isinstance(effort, str) or effort not in EFFORTS | {"minimal", "none"}:
            bad("reasoning_effort", "effort 支援 low、medium、high、xhigh、max。")
        if effort in {"minimal", "none"}:
            fields.drop("reasoning.effort", "CLI 尚未驗證 minimal／none effort。")
            effort = None
    return effort, exclude


def _plugins(plugins, fields):
    healing = False
    if plugins is None:
        return healing
    if not isinstance(plugins, list):
        invalid("plugins", "plugins 必須是陣列。")
    for plugin in plugins:
        if not isinstance(plugin, dict) or not isinstance(plugin.get("id"), str):
            invalid("plugins", "plugin 必須是含 id 的 object。")
        if plugin.get("enabled") is False:
            continue
        name = plugin["id"]
        if name == "response-healing":
            healing = True
        elif name == "file-parser":
            pass  # Parses file parts only; none are accepted yet, so there is nothing to parse.
        elif name in REPORTED_PLUGINS:
            fields.drop("plugins." + name, "此 plugin 尚未在 Bridge 實作。")
        elif name in ROUTER_PLUGINS:
            bad("plugins." + name, "此 plugin 會改變模型或需要網路搜尋，Bridge 尚未支援。")
        else:
            invalid("plugins", "未知的 plugin id。")
    return healing


def serialize_conversation(turns):
    """The Claude CLI has no native assistant-history injection: one serialized user turn (D-52)."""
    images, conversation = [], []
    for turn in turns:
        texts = []
        for part in turn["parts"]:
            if part["type"] == "text":
                texts.append(part["text"])
            else:
                images.append(part)
                texts.append(f"[image {len(images)}]")
        entry = {"role": turn["role"], "content": "\n".join(texts)}
        if turn.get("name"):
            entry["name"] = turn["name"]
        conversation.append(entry)
    text = json.dumps({"conversation": conversation}, ensure_ascii=False)
    return [{"role": "user", "parts": [{"type": "text", "text": text}, *images]}], bool(images)


def for_model(spec, model):
    """The spec adapted to one candidate model; Claude receives multi-turn history serialized."""
    adapted = dataclasses.replace(spec, model=model)
    if model["provider"] == "claude":
        adapted.messages = [{**t, "parts": [p if p["type"] == "text" else
            {"type": "image_url", "image_url": {**p["image_url"], "detail": "auto"}} for p in t["parts"]]}
            for t in spec.messages]
        if len(adapted.messages) > 1:
            adapted.messages, has_images = serialize_conversation(adapted.messages)
            note = CONVERSATION_NOTE + (IMAGE_NOTE if has_images else "")
            adapted.system = "\n\n".join(s for s in (spec.system, note) if s)
    return adapted


def heal_json(text, repair=True):
    """Take the one JSON object out of surrounding text. Never invents content.

    repair=True (response-healing plugin) also fixes common JSON syntax slips once.
    """
    candidate = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\n?```", candidate, re.S)
    if fenced:
        candidate = fenced[1].strip()
    start, end = candidate.find("{"), candidate.rfind("}")
    # An object inside an array is part of another answer, not the answer.
    if start < 0 or end <= start or candidate[:start].rstrip().endswith("["):
        return None
    candidate = candidate[start:end + 1]
    for attempt in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate))[:2 if repair else 1]:
        try:
            value = json.loads(attempt)
        except ValueError:
            continue
        return value if isinstance(value, dict) else None
    return None


def drop_undeclared(value, schema):
    """Remove only the object keys the caller's schema itself forbids (additionalProperties: false).

    Those keys can never validate, so nothing usable is lost. Missing, mistyped or out-of-enum
    values are left for the normal validation to refuse. Returns a new value; the input is unchanged.
    """
    if not isinstance(schema, dict):
        return value
    for branch in schema.get("allOf") or []:
        value = drop_undeclared(value, branch)
    kind = "object" if isinstance(value, dict) else "array" if isinstance(value, list) else None
    if kind is None:
        return value
    for word in ("anyOf", "oneOf"):
        # Follow a union only when a single branch can hold this value, such as "object or null".
        branches = [b for b in schema.get(word) or [] if b is not False and (not isinstance(b, dict)
                    or "type" not in b or b["type"] == kind or kind in b["type"] and isinstance(b["type"], list))]
        if len(branches) == 1:
            value = drop_undeclared(value, branches[0])
    if kind == "array":
        fixed = schema.get("prefixItems") or []
        return [drop_undeclared(v, fixed[i] if i < len(fixed) else schema.get("items")) for i, v in enumerate(value)]
    declared, extra = schema.get("properties") or {}, schema.get("additionalProperties")
    # patternProperties would mean running caller regexes here, outside the guarded validator.
    closed = extra is False and not schema.get("patternProperties")
    return {k: drop_undeclared(v, declared.get(k, extra)) for k, v in value.items() if k in declared or not closed}


def validate(body, settings, caller):
    if not isinstance(body, dict):
        raise BridgeError(400, "invalid_request", "Request 必須是 JSON object。")
    fields = Fields(settings, body)
    tools = body.get("tools")
    if not fields.strict and tools == []:
        tools = None  # OpenRouter treats an empty tool list as no tools.
    if tools is not None or ("tools" in body and fields.strict):
        from .tool_contract import proposal_request
        spec = validate(proposal_request({**body, "tools": tools}), settings, caller)
        spec.tool_proposals = True
        spec.tool_schemas = {t['function']['name']: t['function'].get('parameters', {'type': 'object'}) for t in tools}
        return spec
    for name, value in body.items():
        if name not in KNOWN:
            bad("unknown_field")
        if name in IGNORABLE and value is not None:
            fields.drop(name)
    for name in ("tool_choice", "parallel_tool_calls"):
        if body.get(name) is not None:
            fields.drop(name, "沒有 tools 時不接受工具選項。")
    if "stream" in body and not isinstance(body["stream"], bool):
        invalid("stream", "stream 必須是 boolean。")
    if body.get("stream"):
        bad("stream", "Bridge 只提供完整 JSON 回應；請設 stream=false。長工作可使用 /bridge/v1/jobs。")
    for name in ("stream_options", "cache_control", "trace"):
        if body.get(name) is not None and not isinstance(body[name], dict):
            invalid(name, name + " 必須是 object。")
    if body.get("route") is not None and body["route"] != "fallback":
        invalid("route", "route 只接受 fallback。")
    for name in ("user", "session_id"):
        if name in body and (not isinstance(body[name], str) or len(body[name]) > 256):
            raise BridgeError(400, "invalid_request", "識別欄位必須是最多 256 字的 string。", name)
    if "metadata" in body:
        m = body["metadata"]
        if not isinstance(m, dict) or len(m) > 16 or any(not isinstance(k, str) or len(k) > 64 or not isinstance(v, str) or len(v) > 512 for k, v in m.items()):
            raise BridgeError(400, "invalid_request", "metadata 最多 16 組；欄位名最多 64 字，string value 最多 512 字。", "metadata")
    # metadata, user, session_id, trace, stream_options and cache_control are validated, then discarded.
    preferences = parse_provider(body.get("provider"))
    healing = _plugins(body.get("plugins"), fields)
    if body.get("models") is not None:
        _string_list(body["models"], "models", 16)
        if not body["models"]:
            invalid("models", "models 不可為空陣列。")
    names = ([body["model"]] if "model" in body else []) + list(body.get("models") or [])
    candidates, variant = [], None
    for index, name in enumerate(names or [settings.get("default_model")]):
        model, kind = _resolve(name, settings, caller, fields, "model" if index == 0 and "model" in body else "models")
        if index == 0:
            variant = kind
        if all(c["id"] != model["id"] for c in candidates):
            candidates.append(model)
    model = candidates[0]
    messages = body.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 100:
        raise BridgeError(400, "invalid_request", "messages 為必填的非空陣列，最多 100 則。", "messages")
    system, turns = [], []
    for message in messages:
        if not isinstance(message, dict) or set(message) - {"role", "content", "name"}:
            bad("messages", "訊息只支援 role、content、name；工具歷史請搭配 tools。")
        if "name" in message and (not isinstance(message["name"], str) or len(message["name"]) > 64):
            invalid("messages.name", "name 必須是最多 64 字的 string。")
        role = message.get("role")
        if not isinstance(role, str) or role not in {"system", "developer", "user", "assistant"}:
            bad("messages.role", "支援 system、developer、user、assistant；tool role 請搭配 tools。")
        parts = _content_parts(message.get("content"), model, fields)
        if role in {"system", "developer"}:
            if any(p["type"] != "text" for p in parts):
                bad("messages.content", "system／developer 僅接受文字。")
            system.append("\n".join(p["text"] for p in parts))
        else:
            if role == "assistant" and any(p["type"] != "text" for p in parts):
                bad("messages.content", "assistant 歷史僅接受文字。")
            turn = {"role": role, "parts": parts}
            if message.get("name"):
                turn["name"] = message["name"]
            turns.append(turn)
    if not turns or turns[-1]["role"] != "user":
        bad("messages", "最後一則非 system 訊息必須是 user。")
    effort, exclude = _reasoning(body, fields)
    if variant == "thinking" and effort is None:
        effort = "medium"
    fmt, schema = "text", None
    if "response_format" in body:
        rf = body["response_format"]
        if not isinstance(rf, dict):
            raise BridgeError(400, "invalid_request", "response_format 必須是 object。", "response_format")
        fmt = rf.get("type")
        if fmt == "text" and set(rf) == {"type"}:
            pass
        elif fmt == "json_object" and set(rf) == {"type"}:
            system.append("Return only a valid JSON object, without Markdown fences.")
        elif fmt == "json_schema" and set(rf) == {"type", "json_schema"} and isinstance(rf["json_schema"], dict):
            js = rf["json_schema"]
            if set(js) - {"name", "description", "schema", "strict"} or not isinstance(js.get("name"), str) or not isinstance(js.get("schema"), dict) or ("strict" in js and not isinstance(js["strict"], bool)):
                raise BridgeError(400, "invalid_request", "json_schema 必須包含 name 與 schema。", "response_format")
            schema = js["schema"]
            check_schemas([schema], 'response_format')
            if schema.get("type") != "object" or re.search(r'"\$(?:dynamicRef|ref)"\s*:\s*"(?!#)', json.dumps(schema)):
                bad("response_format", "P1 僅支援 object schema，不接受外部 schema 引用。")
        else:
            bad("response_format", "P1 支援 text、json_object、json_schema。")
    return Inference(model, turns, "\n\n".join(system), effort, fmt, schema, fallbacks=candidates[1:],
                     provider_preferences=preferences, ignored=fields.names, healing=healing, reasoning_exclude=exclude)
