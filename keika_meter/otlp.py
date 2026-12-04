"""What the agents report of themselves: OpenTelemetry logs, as JSON over HTTP, read into the usage store's events.

The body is an OTLP `ExportLogsServiceRequest` in its JSON form. Two agents are read, by the names their own
documentation and source give their events (read on 2026-12-01), and so is whatever reports a model call by the
OpenTelemetry conventions for generative AI (read on 2026-12-02):

- Claude Code: `api_request` (model, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_creation_tokens`,
  `cost_usd`, `duration_ms`), `tool_result` (`tool_name`, `success`, `duration_ms`), `user_prompt`, `api_error`; the
  session is `session.id`, and the desktop app also names the workspace (`workspace.host_paths`).
- Codex: `codex.sse_event` of kind `response.completed` (model, `input_token_count`, `output_token_count`,
  `cached_token_count`, `cache_write_token_count`), `codex.tool_result`, `codex.user_prompt`, `codex.turn_cost`
  (`usage.estimated_usd`); the session is `conversation.id`.
- The conventions: a record with `gen_ai.operation.name` of a model's own work (`chat`, `text_completion`,
  `generate_content`, `embeddings`, `realtime_inference`): `gen_ai.response.model`, else `gen_ai.request.model`, as
  the model; `gen_ai.request.model` also on its own, as the model asked for (`asked_for`), which may differ from the
  one that answered: a pin, a default or a source's own name for it;
  `gen_ai.usage.input_tokens`, which holds the cached tokens too, `gen_ai.usage.output_tokens`,
  `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_write.input_tokens`; `error.type` makes it an error;
  the session is `gen_ai.conversation.id`. The agent is the resource's `service.name`: the model door of
  keika-door reports this way, as `keika-models` (the name it had before it was renamed), with the call's time in `keika.duration_ms`. Such a record may
  also say where the call came from and what it cost, in attributes that are Keika's own: `keika.project` (the
  project's directory) and `keika.change` (the change's id), which with the session join the call to the change it
  worked on; `keika.cost_usd` with `keika.cost.basis`, `local` for a model served on this machine and `declared`
  for a price the person declared to whoever reports. What a record does not say is left empty, never filled in.

The model door also reports a call it held before it was sent on, by a budget or another hold: `keika.door.held`,
with the model asked for and where the call came from, and no `gen_ai.operation.name`, since no model was asked. It
is read as a held call, counted apart from calls that failed.

A record that carries `keika.report.id`, as the door's do, is kept with it, so that one report given twice (sent
again, or both in the door's process and over HTTP) is kept once.

Any other record is passed over. From a record that is read, only what the store keeps is taken: a prompt's text, a
tool's arguments, an account or an address that the agent sent along are never looked at."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterator


def value(any_value: Any) -> Any:
    """An OTLP `AnyValue` as a plain value: its string, number, boolean, list or mapping."""
    if not isinstance(any_value, dict):
        return None
    if "stringValue" in any_value:
        return any_value["stringValue"]
    if "intValue" in any_value:  # written as a string, to keep 64 bits
        try:
            return int(any_value["intValue"])
        except (TypeError, ValueError):
            return None
    if "doubleValue" in any_value:
        return any_value["doubleValue"] if isinstance(any_value["doubleValue"], (int, float)) else None
    if "boolValue" in any_value:
        return bool(any_value["boolValue"])
    if "arrayValue" in any_value:
        items = (any_value["arrayValue"] or {}).get("values")
        return [value(v) for v in items] if isinstance(items, list) else []
    if "kvlistValue" in any_value:
        return attributes((any_value["kvlistValue"] or {}).get("values"))
    return None


def attributes(items: Any) -> dict:
    """An OTLP attribute list as a mapping."""
    found = {}
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and isinstance(item.get("key"), str):
            found[item["key"]] = value(item.get("value"))
    return found


def records(doc: Any) -> Iterator[tuple[dict, dict, Any, Any]]:
    """Every log record of an export, with its resource's attributes: (resource, attributes, body, time in nanoseconds)."""
    for resource_logs in (doc.get("resourceLogs") if isinstance(doc, dict) else None) or []:
        if not isinstance(resource_logs, dict):
            continue
        resource = attributes((resource_logs.get("resource") or {}).get("attributes"))
        for scope_logs in resource_logs.get("scopeLogs") or []:
            for record in (scope_logs.get("logRecords") if isinstance(scope_logs, dict) else None) or []:
                if isinstance(record, dict):
                    yield resource, attributes(record.get("attributes")), value(record.get("body")), record.get("timeUnixNano") or record.get("observedTimeUnixNano")


def _number(found: Any) -> float | None:
    if isinstance(found, bool):
        return None
    if isinstance(found, (int, float)):
        return found
    if isinstance(found, str):
        try:
            return float(found)
        except ValueError:
            return None
    return None


def _truth(found: Any) -> bool | None:
    if isinstance(found, bool):
        return found
    if isinstance(found, str) and found.lower() in ("true", "false"):
        return found.lower() == "true"
    return None


def _when(attrs: dict, nanos: Any, now: float) -> float:
    stamp = attrs.get("event.timestamp")
    if isinstance(stamp, str):
        try:
            return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    held = _number(nanos)
    return held / 1e9 if held and held > 0 else now


def _text(found: Any) -> str | None:
    return found if isinstance(found, str) and found else None


ESTIMATED, REPORTED = "estimated", "reported"  # how a cost is known: the agent's own estimate; said with the call, without saying how
SAID = ("local", "declared", ESTIMATED)  # what `keika.cost.basis` may say


def _basis(cost: float | None, said: str | None = ESTIMATED) -> str | None:
    """How a cost is known; None when there is no cost."""
    return None if cost is None else said if said in SAID else REPORTED


def _claude(name: str, attrs: dict) -> dict | None:
    if name == "api_request":
        return {
            "kind": "call", "model": _text(attrs.get("model")), "duration_ms": _number(attrs.get("duration_ms")), "cost_usd": _number(attrs.get("cost_usd")), "cost_basis": _basis(_number(attrs.get("cost_usd"))),
            "tokens_in": _number(attrs.get("input_tokens")), "tokens_out": _number(attrs.get("output_tokens")),
            "tokens_cache_read": _number(attrs.get("cache_read_tokens")), "tokens_cache_write": _number(attrs.get("cache_creation_tokens")),
        }
    if name == "tool_result":
        return {"kind": "tool", "tool": _text(attrs.get("tool_name")), "ok": _truth(attrs.get("success")), "duration_ms": _number(attrs.get("duration_ms"))}
    if name == "user_prompt":
        return {"kind": "prompt"}
    if name == "api_error":
        return {"kind": "error", "model": _text(attrs.get("model")), "duration_ms": _number(attrs.get("duration_ms"))}
    return None


def _codex(name: str, attrs: dict) -> dict | None:
    if name == "codex.sse_event" and attrs.get("event.kind") == "response.completed":
        given, cached = _number(attrs.get("input_token_count")), _number(attrs.get("cached_token_count"))
        fresh = max(0, given - (cached or 0)) if given is not None else None  # its input count holds the cached tokens too
        return {
            "kind": "call", "model": _text(attrs.get("model")), "tokens_in": fresh, "tokens_out": _number(attrs.get("output_token_count")),
            "tokens_cache_read": cached, "tokens_cache_write": _number(attrs.get("cache_write_token_count")),
        }
    if name == "codex.tool_result":
        return {"kind": "tool", "tool": _text(attrs.get("tool_name")), "ok": _truth(attrs.get("success")), "duration_ms": _number(attrs.get("duration_ms"))}
    if name == "codex.user_prompt":
        return {"kind": "prompt"}
    if name == "codex.turn_cost":
        return {"kind": "cost", "model": _text(attrs.get("model")), "cost_usd": _number(attrs.get("usage.estimated_usd")), "cost_basis": _basis(_number(attrs.get("usage.estimated_usd")))}
    return None


HELD = "keika.door.held"  # the model door's event for a call it held before it was sent on
GENAI_CALLS = ("chat", "text_completion", "generate_content", "embeddings", "realtime_inference")  # a model's own work; a tool run or an agent's turn is not


def _genai(attrs: dict) -> dict | None:
    if attrs.get("gen_ai.operation.name") not in GENAI_CALLS:
        return None
    asked = _text(attrs.get("gen_ai.request.model"))  # the model the caller named; None when the record does not say
    model = _text(attrs.get("gen_ai.response.model")) or asked
    duration = _number(attrs.get("keika.duration_ms"))
    if attrs.get("error.type"):
        return {"kind": "error", "model": model, "asked_for": asked, "duration_ms": duration}
    given, read = _number(attrs.get("gen_ai.usage.input_tokens")), _number(attrs.get("gen_ai.usage.cache_read.input_tokens"))
    written = _number(attrs.get("gen_ai.usage.cache_write.input_tokens"))
    if written is None:
        written = _number(attrs.get("gen_ai.usage.cache_creation.input_tokens"))  # the name an earlier reading of the conventions gave it
    fresh = max(0, given - (read or 0) - (written or 0)) if given is not None else None  # their input count holds the cached tokens too
    cost = _number(attrs.get("keika.cost_usd"))
    return {
        "kind": "call", "model": model, "asked_for": asked, "duration_ms": duration, "cost_usd": cost, "cost_basis": _basis(cost, _text(attrs.get("keika.cost.basis"))),
        "tokens_in": fresh, "tokens_out": _number(attrs.get("gen_ai.usage.output_tokens")), "tokens_cache_read": read, "tokens_cache_write": written,
    }


def _service(name: str) -> str:
    """A resource's service name as the store's word for an agent."""
    return name.strip().lower()[:64] or "unnamed"


def events(doc: Any, now: float) -> tuple[list[dict], int]:
    """The usage events in one export of logs, and how many records were passed over."""
    found, passed = [], 0
    for resource, attrs, body, nanos in records(doc):
        name = _text(attrs.get("event.name")) or _text(body) or ""
        full = body if isinstance(body, str) else ""
        service = _text(resource.get("service.name")) or ""
        if name.startswith("codex.") or service.startswith("codex"):
            agent, event, session = "codex", _codex(name, attrs), _text(attrs.get("conversation.id"))
        elif name.startswith("claude_code.") or full.startswith("claude_code.") or service.startswith("claude"):
            agent, event, session = "claude", _claude(name.removeprefix("claude_code."), attrs), _text(attrs.get("session.id"))
        elif name == HELD:  # the door held it before it was sent on: no model was asked
            agent, event, session = _service(service), {"kind": "held", "model": None, "asked_for": _text(attrs.get("gen_ai.request.model"))}, _text(attrs.get("gen_ai.conversation.id"))
        elif "gen_ai.operation.name" in attrs:
            agent, event, session = _service(service), _genai(attrs), _text(attrs.get("gen_ai.conversation.id")) or _text(attrs.get("session.id"))
        else:
            agent, event, session = "", None, None
        if event is None:
            passed += 1
            continue
        places = attrs.get("workspace.host_paths")
        project = places[0] if isinstance(places, list) and places and isinstance(places[0], str) else _text(attrs.get("keika.project"))
        found.append({"at": _when(attrs, nanos, now), "source": "otlp", "agent": agent, "session": session, "project": project, "change": _text(attrs.get("keika.change")), **event, **({"report": _text(attrs.get("keika.report.id"))} if attrs.get("keika.report.id") else {})})
    return found, passed
