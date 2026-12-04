"""`keika usage`: the store and its switch, what is read from the agents' telemetry, what the hooks say, the report,
the command, and the panel with the routes that take the telemetry in; and runs, a model call joined to the change
it worked on by what the call said of itself."""

import gzip
import json
import os
import socket
import sqlite3
import subprocess
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from helpers import Store, run, well_nested  # first: it finds keika, and keeps the suite out of the user's own directories
from keika import hook
from keika_meter import otlp, panel_usage, store, usage

def free_port():
    """A port on this machine nothing listens on now."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
DAY = 86400


def kv(attrs):
    """A mapping as an OTLP attribute list, each value in the form its type takes on the wire."""
    out = []
    for key, value in attrs.items():
        if isinstance(value, bool):
            held = {"boolValue": value}
        elif isinstance(value, int):
            held = {"intValue": str(value)}
        elif isinstance(value, float):
            held = {"doubleValue": value}
        elif isinstance(value, list):
            held = {"arrayValue": {"values": [{"stringValue": v} for v in value]}}
        else:
            held = {"stringValue": value}
        out.append({"key": key, "value": held})
    return out


def export(service, *records, at=NOW):
    """An OTLP logs export: one resource, one scope, a record per (body, attributes)."""
    logs = [{"timeUnixNano": str(int(at * 1e9)), "body": {"stringValue": body}, "attributes": kv(attrs)} for body, attrs in records]
    return {"resourceLogs": [{"resource": {"attributes": kv({"service.name": service})}, "scopeLogs": [{"scope": {"name": "events"}, "logRecords": logs}]}]}


CLAUDE_CALL = ("claude_code.api_request", {
    "event.name": "api_request", "event.timestamp": "2027-01-15T08:00:00.000Z", "session.id": "s1", "model": "claude-sonnet-5", "input_tokens": 1200, "output_tokens": 300,
    "cache_read_tokens": 50000, "cache_creation_tokens": 800, "cost_usd": 0.0421, "duration_ms": 2100, "user.email": "someone@example.com", "user.account_uuid": "u-1", "prompt.id": "p-1",
})
CLAUDE_TOOL = ("claude_code.tool_result", {"event.name": "tool_result", "session.id": "s1", "tool_name": "Edit", "success": "true", "duration_ms": 12, "tool_parameters": '{"bash_command": "rm -rf secret"}'})
CLAUDE_PROMPT = ("claude_code.user_prompt", {"event.name": "user_prompt", "session.id": "s1", "prompt_length": 44, "prompt": "the secret plan"})
CODEX_CALL = ("codex.sse_event", {"event.name": "codex.sse_event", "event.kind": "response.completed", "conversation.id": "c9", "model": "gpt-5.6", "input_token_count": 9000, "cached_token_count": 7000, "output_token_count": 400, "user.email": "someone@example.com"})
DOOR = "gen_ai.client.inference.operation.details"


def door_call(project=None, change=None, session=None, model="qwen2.5-coder-0.5b", given=40, made=10, cached=0, ms=500, cost=None, basis=None, error=None, asked=None):
    """One call as the model door of keika-door reports it (as `keika-models`, the name it reports itself by), with what it said of where it came from and of its cost."""
    said = {"keika.project": project, "keika.change": change, "gen_ai.conversation.id": session, "keika.cost_usd": cost, "keika.cost.basis": basis, "error.type": error, "gen_ai.request.model": asked}
    attrs = {"event.name": DOOR, "gen_ai.operation.name": "chat", "gen_ai.provider.name": "mlx", "gen_ai.response.model": model, "gen_ai.usage.input_tokens": given, "gen_ai.usage.output_tokens": made, "gen_ai.usage.cache_read.input_tokens": cached, "keika.duration_ms": ms}
    return DOOR, {**attrs, **{key: found for key, found in said.items() if found is not None}}


CODEX_COST = ("codex.turn_cost", {"event.name": "codex.turn_cost", "conversation.id": "c9", "model": "gpt-5.6", "usage.estimated_usd": 0.03})


class TelemetryTest(unittest.TestCase):
    def test_values_come_in_their_wire_forms(self):
        self.assertEqual(otlp.attributes(kv({"a": "x", "n": 7, "f": 0.5, "b": True, "l": ["p", "q"]})), {"a": "x", "n": 7, "f": 0.5, "b": True, "l": ["p", "q"]})
        self.assertEqual(otlp.value({"kvlistValue": {"values": kv({"k": 1})}}), {"k": 1})
        self.assertEqual([otlp.value(v) for v in ({"intValue": "x"}, {"intValue": 3}, {}, None, {"arrayValue": {}})], [None, 3, None, None, []])
        self.assertEqual(otlp.attributes([{"key": 1}, "x", {"key": "k"}]), {"k": None})

    def test_claude_codes_events(self):
        found, passed = otlp.events(export("claude-code", CLAUDE_CALL, CLAUDE_TOOL, CLAUDE_PROMPT, ("claude_code.api_error", {"event.name": "api_error", "session.id": "s1", "model": "claude-sonnet-5", "error": "overloaded", "duration_ms": 9}), ("claude_code.hook_registered", {"event.name": "hook_registered"})), NOW + 5)
        self.assertEqual(passed, 1)
        call, tool, prompt, error = found
        self.assertEqual(call, {
            "at": NOW, "source": "otlp", "agent": "claude", "session": "s1", "project": None, "change": None, "kind": "call", "model": "claude-sonnet-5", "duration_ms": 2100, "cost_usd": 0.0421,
            "cost_basis": "estimated", "tokens_in": 1200, "tokens_out": 300, "tokens_cache_read": 50000, "tokens_cache_write": 800,
        })  # its cost is its own estimate
        self.assertEqual((tool["kind"], tool["tool"], tool["ok"], tool["duration_ms"]), ("tool", "Edit", True, 12))
        self.assertEqual(prompt, {"at": NOW, "source": "otlp", "agent": "claude", "session": "s1", "project": None, "change": None, "kind": "prompt"})
        self.assertEqual((error["kind"], error["model"]), ("error", "claude-sonnet-5"))
        self.assertNotIn("secret", json.dumps(found))
        self.assertNotIn("example.com", json.dumps(found))

    def test_the_desktop_app_names_the_workspace(self):
        body, attrs = CLAUDE_CALL
        found, _ = otlp.events(export("claude-code", (body, {**attrs, "workspace.host_paths": ["/w/app", "/w/other"]})), NOW)
        self.assertEqual(found[0]["project"], "/w/app")

    def test_codex_counts_its_cached_tokens_inside_its_input(self):
        found, passed = otlp.events(export("codex", CODEX_CALL, CODEX_COST, ("codex.sse_event", {"event.name": "codex.sse_event", "event.kind": "response.output_item.done", "conversation.id": "c9"}), ("codex.tool_result", {"event.name": "codex.tool_result", "conversation.id": "c9", "tool_name": "shell", "success": False, "duration_ms": 80}), ("codex.user_prompt", {"event.name": "codex.user_prompt", "conversation.id": "c9", "prompt": "secret"})), NOW)
        self.assertEqual(passed, 1)
        call, cost, tool, prompt = found
        self.assertEqual((call["agent"], call["session"], call["kind"], call["model"]), ("codex", "c9", "call", "gpt-5.6"))
        self.assertEqual((call["tokens_in"], call["tokens_cache_read"], call["tokens_out"]), (2000, 7000, 400))
        self.assertEqual((cost["kind"], cost["cost_usd"], cost["cost_basis"], cost["model"]), ("cost", 0.03, "estimated", "gpt-5.6"))
        self.assertIsNone(call["change"])
        self.assertEqual((tool["tool"], tool["ok"]), ("shell", False))
        self.assertEqual(prompt["kind"], "prompt")
        self.assertNotIn("secret", json.dumps(found))

    def test_a_call_reported_by_the_conventions_is_read_whoever_reports_it(self):
        call = {
            "event.name": "gen_ai.client.inference.operation.details", "gen_ai.operation.name": "chat", "gen_ai.provider.name": "mlx", "gen_ai.request.model": "whatever-the-agent-asked",
            "gen_ai.response.model": "qwen2.5-coder-0.5b", "gen_ai.usage.input_tokens": 9000, "gen_ai.usage.output_tokens": 400, "gen_ai.usage.cache_read.input_tokens": 7000,
            "gen_ai.request.temperature": 0.2, "gen_ai.response.finish_reasons": ["stop"], "gen_ai.response.time_to_first_chunk": 0.31, "server.address": "127.0.0.1", "server.port": 50123,
            "keika.duration_ms": 1830.5, "gen_ai.input.messages": "secret prompt", "gen_ai.output.messages": "secret answer",
        }
        body = "gen_ai.client.inference.operation.details"
        failed = {"gen_ai.operation.name": "chat", "gen_ai.request.model": "openrouter/some-model", "error.type": "429", "keika.duration_ms": 12}
        written = {"gen_ai.operation.name": "generate_content", "gen_ai.request.model": "m", "gen_ai.usage.input_tokens": 100, "gen_ai.usage.cache_creation.input_tokens": 30, "gen_ai.conversation.id": "conv-1"}
        tool = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "shell"}
        found, passed = otlp.events(export("keika-models", (body, call), (body, failed), (body, written), (body, tool)), NOW + 5)
        self.assertEqual(passed, 1)  # a tool run is not a model's call
        first, error, third = found
        self.assertEqual(first, {
            "at": NOW, "source": "otlp", "agent": "keika-models", "session": None, "project": None, "change": None, "kind": "call", "model": "qwen2.5-coder-0.5b", "asked_for": "whatever-the-agent-asked", "duration_ms": 1830.5,
            "cost_usd": None, "cost_basis": None, "tokens_in": 2000, "tokens_out": 400, "tokens_cache_read": 7000, "tokens_cache_write": None,
        })  # the model that answered beside the one asked for, and the input without what the cache held; it said nothing of where it came from or what it cost, and nothing is filled in
        self.assertEqual(error, {"at": NOW, "source": "otlp", "agent": "keika-models", "session": None, "project": None, "change": None, "kind": "error", "model": "openrouter/some-model", "asked_for": "openrouter/some-model", "duration_ms": 12})
        self.assertEqual((third["session"], third["model"], third["tokens_in"], third["tokens_cache_write"], third["tokens_out"]), ("conv-1", "m", 70, 30, None))
        self.assertNotIn("secret", json.dumps(found))
        other, _ = otlp.events(export("  My-Gateway ", (body, {"gen_ai.operation.name": "chat", "gen_ai.usage.input_tokens": 1})), NOW)
        self.assertEqual((other[0]["agent"], other[0]["tokens_in"], other[0]["model"]), ("my-gateway", 1, None))
        unnamed, _ = otlp.events({"resourceLogs": [{"scopeLogs": [{"logRecords": [{"attributes": kv({"gen_ai.operation.name": "embeddings"})}]}]}]}, NOW)
        self.assertEqual((unnamed[0]["agent"], unnamed[0]["at"]), ("unnamed", NOW))

    def test_a_call_says_where_it_came_from_and_what_it_cost(self):
        found, _ = otlp.events(export(
            "keika-models", door_call("/w/app", "branch/add-farewell", "s-one", cost=0.0, basis="local"), door_call("/w/app", "branch/fix-typo", "s-two", cost=0.0123, basis="declared"),
            door_call(change="branch/alone"), door_call("/w/app", cost=0.5), door_call(cost=0.5, basis="a guess"), door_call(basis="local"),
            (DOOR, {"gen_ai.operation.name": "chat", "keika.project": 7, "keika.change": ["x"], "keika.cost_usd": "free", "keika.cost.basis": "local"}),
        ), NOW)
        self.assertEqual([(e["project"], e["change"], e["session"], e["cost_usd"], e["cost_basis"]) for e in found], [
            ("/w/app", "branch/add-farewell", "s-one", 0.0, "local"),  # served on this machine: it cost nothing, and that is a cost that was said
            ("/w/app", "branch/fix-typo", "s-two", 0.0123, "declared"),
            (None, "branch/alone", None, None, None),
            ("/w/app", None, None, 0.5, "reported"),  # a cost, and no word on how it is known
            (None, None, None, 0.5, "reported"),
            (None, None, None, None, None),  # a basis without a cost is nothing
            (None, None, None, None, None),  # and what is not text or a number is not read
        ])
        body, attrs = CLAUDE_CALL  # whoever reports may say the change; the project an agent names itself comes first
        named, _ = otlp.events(export("claude-code", (body, {**attrs, "workspace.host_paths": ["/w/app"], "keika.project": "/w/other", "keika.change": "branch/x"})), NOW)
        self.assertEqual((named[0]["project"], named[0]["change"]), ("/w/app", "branch/x"))

    def test_what_is_not_an_agents_event_is_passed_over(self):
        for doc in ({}, [], {"resourceLogs": [None, {"scopeLogs": [{"logRecords": ["x"]}]}]}, export("something-else", ("request", {"event.name": "request"}))):
            found, _ = otlp.events(doc, NOW)
            self.assertEqual(found, [])
        late, _ = otlp.events(export("claude-code", ("claude_code.user_prompt", {"event.name": "user_prompt", "event.timestamp": "not a time"}), at=NOW - 60), NOW)
        self.assertEqual(late[0]["at"], NOW - 60)  # the record's own time when the attribute is unreadable


class StoreTest(Store):
    def keep(self, *exports):
        return sum(store.record(otlp.events(doc, NOW)[0]) for doc in exports)

    def test_nothing_is_written_until_it_is_switched_on(self):
        self.assertFalse(store.recording())
        self.assertEqual(self.keep(export("claude-code", CLAUDE_CALL)), 0)
        usage.heard({"host": "claude", "kind": "stop", "session": "s1", "root": "/w/app", "files": [], "at": NOW})
        self.assertFalse(store.database().exists())
        self.assertEqual(usage.status_text(usage.status()), "Recording is off; `keika usage on` starts it. Nothing has been recorded.\n")
        doc = store.switch(True, NOW)
        self.assertEqual((doc["usage"], doc["usage_since"]), (True, "2027-01-15T08:00:00Z"))
        self.assertEqual(store.switch(True, NOW + DAY)["usage_since"], "2027-01-15T08:00:00Z")  # on already: the day it began stands
        self.assertEqual(self.keep(export("claude-code", CLAUDE_CALL)), 1)
        self.assertFalse(store.switch(False)["usage"])
        self.assertEqual(self.keep(export("claude-code", CLAUDE_CALL)), 0)
        self.assertEqual(usage.status()["events"], 1)  # what was recorded stays

    def test_only_the_stores_fields_are_kept(self):
        store.switch(True, NOW)
        self.assertEqual(self.keep(export("claude-code", CLAUDE_CALL, CLAUDE_TOOL, CLAUDE_PROMPT), export("codex", CODEX_CALL, CODEX_COST)), 5)
        with closing(sqlite3.connect(store.database())) as db, db:
            columns = [row[1] for row in db.execute("PRAGMA table_info(event)")]
            everything = json.dumps(db.execute("SELECT * FROM event").fetchall() + db.execute("SELECT * FROM session").fetchall())
        self.assertEqual(columns, ["id", *store.FIELDS])
        for kept_out in ("secret", "example.com", "u-1", "p-1", "rm -rf"):
            self.assertNotIn(kept_out, everything)
        self.assertEqual(store.record([{"kind": "thought", "agent": "claude", "at": NOW}, {"kind": "call", "agent": 7, "at": NOW}, {"kind": "call", "agent": "claude", "at": "now"}]), 0)
        self.assertEqual(store.record([{"kind": "call", "agent": "claude", "at": NOW, "tokens_in": -5, "tokens_out": True, "cost_usd": "9", "ok": "yes", "model": ""}]), 1)
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(db.execute("SELECT tokens_in, tokens_out, cost_usd, ok, model FROM event ORDER BY id DESC LIMIT 1").fetchone(), (0, None, None, 1, None))

    def test_a_session_gets_its_project_from_the_hook_whenever_that_comes(self):
        store.switch(True, NOW)
        self.keep(export("claude-code", CLAUDE_CALL))  # the telemetry first: the project is not known yet
        self.assertEqual([(r["key"], r["calls"]) for r in store.summary(now=NOW + 1)["rows"]], [(None, 1)])
        usage.heard({"host": "claude", "kind": "stop", "session": "s1", "cwd": "/w/app/src", "root": "/w/app", "files": [], "at": NOW + 2})
        usage.heard({"host": "claude", "kind": "edit", "session": "s1", "root": "/w/app", "files": ["a.py", "pkg/b.py"], "at": NOW + 3})
        usage.heard({"host": "codex", "kind": None, "session": "c9", "root": "/w/lib", "files": [], "at": NOW + 3})  # an event with nothing to record still says where
        self.keep(export("codex", CODEX_CALL, CODEX_COST))
        doc = store.summary(now=NOW + 10)
        self.assertEqual([(r["key"], r["calls"], r["tokens_in"], r["tokens_cache_read"], r["edits"], r["sessions"]) for r in doc["rows"]], [("/w/app", 1, 1200, 50000, 2, 1), ("/w/lib", 1, 2000, 7000, 0, 1)])
        self.assertEqual((doc["sessions"], doc["projects"], doc["agents"]), (2, 2, ["claude", "codex"]))
        self.assertEqual((doc["total"]["calls"], doc["total"]["tokens_out"], round(doc["total"]["cost_usd"], 4)), (2, 700, 0.0721))
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(db.execute("SELECT path FROM event WHERE kind = 'edit' ORDER BY id").fetchall(), [("a.py",), ("pkg/b.py",)])

    def test_the_groupings_the_window_and_one_project(self):
        store.switch(True, NOW - 30 * DAY)
        usage.heard({"host": "claude", "kind": "stop", "session": "s1", "root": "/w/app", "files": [], "at": NOW - 10 * DAY})
        old = ("claude_code.api_request", {**CLAUDE_CALL[1], "event.timestamp": "2027-01-05T08:00:00Z", "model": "claude-haiku-5", "cost_usd": 0.01})
        self.keep(export("claude-code", CLAUDE_CALL, CLAUDE_TOOL), export("claude-code", old), export("codex", CODEX_CALL, CODEX_COST))
        week = store.summary(7, "model", now=NOW + 60)
        self.assertEqual([(r["key"], r["calls"], r["cost_usd"]) for r in week["rows"]], [("claude-sonnet-5", 1, 0.0421), ("gpt-5.6", 1, 0.03)])  # Codex's cost is its turn's, with its model
        month = store.summary(30, "model", now=NOW + 60)
        self.assertEqual({r["key"] for r in month["rows"]}, {"claude-sonnet-5", "gpt-5.6", "claude-haiku-5"})
        self.assertEqual([(r["key"], r["calls"]) for r in store.summary(30, "day", now=NOW + 60)["rows"]], [("2027-01-15", 2), ("2027-01-05", 1)])
        self.assertEqual([(r["key"], r["calls"], r["tools"]) for r in store.summary(30, "agent", now=NOW + 60)["rows"]], [("claude", 2, 1), ("codex", 1, 0)])
        mine = store.summary(30, "model", "/w/app", now=NOW + 60)
        self.assertEqual((mine["project"], {r["key"] for r in mine["rows"]}, mine["total"]["calls"]), ("/w/app", {"claude-sonnet-5", "claude-haiku-5"}, 2))
        self.assertEqual(store.summary(30, "model", "/w/none", now=NOW + 60)["rows"], [])
        with self.assertRaises(ValueError):
            store.summary(by="mood")

    def test_the_report(self):
        self.assertEqual(usage.markdown(store.summary(now=NOW)), "# Usage, the last 7 days\n\nRecording is off, and nothing was recorded. `keika usage on` starts it and says what each agent needs.\n")
        store.switch(True, NOW)
        self.assertEqual(usage.markdown(store.summary(1, now=NOW)), "# Usage, the last day\n\nRecording since 2027-01-15T08:00:00Z. Nothing was reported in the last day.\n")
        usage.heard({"host": "claude", "kind": "edit", "session": "s1", "root": "/w/app", "files": ["a.py"], "at": NOW})
        self.keep(export("claude-code", CLAUDE_CALL, CLAUDE_TOOL), export("codex", CODEX_CALL))
        text = usage.markdown(store.summary(now=NOW + 1))
        self.assertIn("Recording since 2027-01-15T08:00:00Z. 2 sessions of Claude Code, Codex, in 1 project.\n", text)
        self.assertIn("| Project | Calls | Tokens in | Tokens out | Cache read | Cache write | Time | Cost | Tools | Edits | Sessions | Updated |\n", text)
        self.assertIn("| `/w/app` | 1 | 1,200 | 300 | 50,000 | 800 | 2.1 s | $0.04 | 1 | 1 | 1 | 2027-01-15T08:00:00Z |\n", text)
        self.assertIn("| not known | 1 | 2,000 | 400 | 7,000 | 0 | - | - | 0 | 0 | 1 | 2027-01-15T08:00:00Z |\n", text)
        self.assertIn("| **All** | 2 | 3,200 | 700 | 57,000 | 800 | 2.1 s | $0.04 + 1 call unpriced | 1 | 1 | 2 | 2027-01-15T08:00:00Z |\n", text)  # Codex's call, with no cost of its turn reported
        self.assertIn("- Tokens and costs are what each agent reported", text)
        by_model = usage.markdown(store.summary(by="model", project="/w/app", now=NOW + 1))
        self.assertIn("# Usage, the last 7 days in `/w/app`\n", by_model)
        self.assertIn("1 session of Claude Code.\n", by_model)
        self.assertIn("| Model | Calls | Tokens in | Tokens out | Cache read | Cache write | Time | Cost | Sessions | Updated |\n|---|---|---|---|---|---|---|---|---|---|\n| `claude-sonnet-5` | 1 | 1,200 | 300 | 50,000 | 800 | 2.1 s | $0.04 | 1 | 2027-01-15T08:00:00Z |\n", by_model)
        self.assertIn("| Claude Code | 1 |", usage.markdown(store.summary(by="agent", now=NOW + 1)))
        store.switch(False)
        self.assertIn("Recording is off; this is what was recorded while it was on.", usage.markdown(store.summary(now=NOW + 1)))

    def test_a_call_through_the_model_door_is_a_row_like_any_other(self):
        store.switch(True, NOW)
        door = {"gen_ai.operation.name": "chat", "gen_ai.request.model": "asked", "gen_ai.response.model": "qwen2.5-coder-0.5b", "gen_ai.usage.input_tokens": 25, "gen_ai.usage.output_tokens": 8, "keika.duration_ms": 420.0}
        self.keep(export("claude-code", CLAUDE_CALL), export("keika-models", ("gen_ai.client.inference.operation.details", door)))
        by_agent = usage.markdown(store.summary(by="agent", now=NOW + 1))
        self.assertIn("| Keika's model door | 1 | 25 | 8 | 0 | 0 | 420 ms | - |", by_agent)
        self.assertIn("| Claude Code | 1 | 1,200 | 300 |", by_agent)
        rows = {r["key"]: r for r in store.summary(by="model", now=NOW + 1)["rows"]}
        self.assertEqual((rows["qwen2.5-coder-0.5b"]["calls"], rows["qwen2.5-coder-0.5b"]["tokens_in"], rows["qwen2.5-coder-0.5b"]["cost_usd"]), (1, 25, None))  # the model that answered; no cost is made up

    def test_what_each_agent_needs_is_printed_not_written(self):
        self.assertEqual(usage.PORT, 8766)  # the model door's default, which this package cannot import
        text = usage.setup(answers=True)
        self.assertIn('"OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",\n    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:8766"\n', text)
        self.assertIn('exporter = { otlp-http = { endpoint = "http://127.0.0.1:8766/v1/logs", protocol = "json" } }\n', text)
        self.assertIn("No prompt, no output, no tool arguments, no account.", text)
        self.assertIn("  The door answers at http://127.0.0.1:8766 now.\n", text)
        self.assertNotIn("keika app", text)  # nothing printed depends on a service the app no longer starts
        down = usage.setup(9001, answers=False)
        self.assertIn('endpoint = "http://127.0.0.1:9001/v1/logs"', down)
        self.assertIn("Nothing answers at http://127.0.0.1:9001 now: `keika models door start` opens the door, `keika models door keep` has the system", down)
        self.assertTrue(text.endswith("conventions for generative AI: its logs, as JSON, to\n    http://127.0.0.1:8766/v1/logs\n"))
        self.assertFalse(usage.door_answers(free_port()))  # asked over HTTP: nothing there


APP = "/w/app"
FIGURES = ("calls", "errors", "tokens_in", "tokens_out", "tokens_cache_read", "tokens_cache_write", "duration_ms", "cost_usd", "cost_basis", "unpriced", "updated")


class RunsTest(Store):
    """A run is the calls of one session on one change. What the door reported is joined by what each call said."""

    def keep(self, *calls, at=NOW, service="keika-models"):
        return store.record(otlp.events(export(service, *calls, at=at), at)[0])

    def two_sessions(self):
        """Two sessions on two changes of one project, on the model served here; then what says less."""
        store.switch(True, NOW)
        self.keep(door_call(APP, "branch/add-farewell", "s-one", given=600, made=30, ms=900, cost=0.0, basis="local"), at=NOW)
        self.keep(door_call(APP, "branch/add-farewell", "s-one", given=1000, made=70, cached=400, ms=1500, cost=0.0, basis="local"), at=NOW + 10)
        self.keep(door_call(APP, "branch/fix-typo", "s-two", given=300, made=20, ms=400, cost=0.0, basis="local"), at=NOW + 20)
        self.keep(door_call(APP, given=50, made=5, ms=100, cost=0.0, basis="local"), at=NOW + 30)  # the project, and no change
        self.keep(door_call(given=7, made=3, ms=60, cost=0.0, basis="local"), at=NOW + 40)  # nothing at all
        return store.summary(7, "change", APP, NOW + 60)

    def test_two_sessions_on_two_changes_are_two_runs_told_apart(self):
        doc = self.two_sessions()
        self.assertEqual((doc["by"], doc["project"], doc["among"], doc["asked"]), ("change", APP, [APP], "2027-01-15T08:01:00Z"))
        typo, farewell, unnamed = doc["rows"]  # the change last worked on first; what named no change last
        self.assertEqual([(r["key"], r["project"], len(r["runs"])) for r in doc["rows"]], [("branch/fix-typo", APP, 1), ("branch/add-farewell", APP, 1), (None, APP, 1)])
        self.assertEqual({name: farewell[name] for name in FIGURES}, {
            "calls": 2, "errors": 0, "tokens_in": 1200, "tokens_out": 100, "tokens_cache_read": 400, "tokens_cache_write": 0, "duration_ms": 2400.0,
            "cost_usd": 0.0, "cost_basis": ["local"], "unpriced": 0, "updated": "2027-01-15T08:00:10Z",
        })  # the tokens in without what the cache held, the models' own time, and a cost that is known to be nothing
        (run,) = farewell["runs"]
        self.assertEqual((run["agent"], run["session"], {name: run[name] for name in FIGURES}), ("keika-models", "s-one", {name: farewell[name] for name in FIGURES}))  # one run: the change's figures are its
        (model,) = run["models"]
        self.assertEqual((model["model"], model["calls"], model["tokens_out"], model["duration_ms"], model["cost_usd"], model["updated"]), ("qwen2.5-coder-0.5b", 2, 100, 2400.0, 0.0, "2027-01-15T08:00:10Z"))
        self.assertEqual((typo["runs"][0]["session"], typo["calls"], typo["tokens_in"], typo["duration_ms"], typo["updated"]), ("s-two", 1, 300, 400.0, "2027-01-15T08:00:20Z"))
        self.assertEqual((unnamed["runs"][0]["session"], unnamed["calls"], unnamed["tokens_in"]), (None, 1, 50))
        self.assertEqual((doc["total"]["calls"], doc["total"]["tokens_in"], doc["total"]["sessions"], doc["total"]["updated"]), (4, 1550, 2, "2027-01-15T08:00:30Z"))
        nowhere = doc["unattributed"]  # what named no project is in no project's figures, and is said
        self.assertEqual((nowhere["calls"], nowhere["tokens_in"], nowhere["tokens_out"], nowhere["updated"]), (1, 7, 3, "2027-01-15T08:00:40Z"))
        json.dumps(doc)

    def test_one_number_is_the_same_however_it_is_grouped(self):
        self.two_sessions()
        by = {name: store.summary(7, name, APP, NOW + 60) for name in store.BY}
        for name, doc in by.items():
            self.assertEqual({k: doc["total"][k] for k in FIGURES}, {k: by["change"]["total"][k] for k in FIGURES}, name)
            self.assertEqual(doc["unattributed"], by["change"]["unattributed"], name)
        for name in FIGURES[:6]:  # and the rows of every grouping add up to it
            for grouping in ("change", "model", "agent", "day"):
                self.assertEqual(sum(r[name] for r in by[grouping]["rows"]), by["change"]["total"][name], (grouping, name))
        everywhere = store.summary(7, "project", None, NOW + 60)
        mine = {r["key"]: r for r in everywhere["rows"]}
        self.assertEqual({k: mine[APP][k] for k in FIGURES}, {k: by["change"]["total"][k] for k in FIGURES})  # the project's row among all projects
        self.assertEqual({k: mine[None][k] for k in FIGURES}, {k: by["change"]["unattributed"][k] for k in FIGURES})  # and the row of what named none
        across = store.summary(7, "change", None, NOW + 60)
        self.assertEqual([(r["project"], r["key"], r["calls"]) for r in across["rows"]], [(APP, "branch/fix-typo", 1), (APP, "branch/add-farewell", 2), (None, None, 1), (APP, None, 1)])

    def test_one_change_one_session_and_one_stretch_of_time(self):
        self.two_sessions()
        one = store.summary(7, "change", APP, NOW + 60, change="branch/add-farewell")
        self.assertEqual(([r["key"] for r in one["rows"]], one["total"]["calls"], one["change"], one["unattributed"]["calls"]), (["branch/add-farewell"], 2, "branch/add-farewell", 0))
        session = store.summary(7, "change", APP, NOW + 60, session="s-two")
        self.assertEqual(([(r["key"], r["calls"]) for r in session["rows"]], session["session"]), ([("branch/fix-typo", 1)], "s-two"))
        turn = store.summary(7, "change", APP, NOW + 60, session="s-one", since=NOW + 5, until=NOW + 15)  # the second call of the session: a turn
        self.assertEqual((turn["total"]["calls"], turn["total"]["tokens_in"], turn["total"]["duration_ms"], turn["from"], turn["until"]), (1, 600, 1500.0, "2027-01-15T08:00:05Z", "2027-01-15T08:00:15Z"))
        self.assertEqual(store.summary(7, "change", APP, NOW + 60, since=NOW + 10, until=NOW + 10)["rows"], [])  # the moment it ends at is left out
        self.assertEqual(store.summary(7, "change", "/w/other", NOW + 60)["rows"], [])
        self.assertEqual(store.summary(7, "model", APP, NOW + 60, change="branch/fix-typo")["rows"][0]["calls"], 1)  # whatever the grouping
        self.assertEqual((store.moment("1800000005"), store.moment("2027-01-15T08:00:05Z"), store.moment("1800000005.5")), (NOW + 5, NOW + 5, NOW + 5.5))
        for given in ("yesterday", "2027-01-15", "-1", "nan", ""):
            with self.assertRaises(ValueError, msg=given):
                store.moment(given)

    def test_a_cost_is_what_was_said_and_what_was_not_said_is_counted(self):
        store.switch(True, NOW)
        self.keep(door_call(APP, "branch/a", "s1", cost=0.0, basis="local"), door_call(APP, "branch/a", "s1", model="big-1", given=1000, made=200, cost=0.006, basis="declared"), door_call(APP, "branch/a", "s1", model="other", given=10, made=2))
        self.keep(door_call(APP, "branch/a", "s2", model="big-1", cost=0.0005, basis="declared"), door_call(APP, "branch/a", "s2", model="big-1", error="429"), at=NOW + 5)
        self.keep(door_call(APP, "branch/b", "s3", model="other"), at=NOW + 6)
        self.keep((CLAUDE_CALL[0], {**CLAUDE_CALL[1], "workspace.host_paths": [APP], "keika.change": "branch/c", "event.timestamp": "2027-01-15T08:00:07Z"}), at=NOW + 7, service="claude-code")
        self.keep((CODEX_CALL[0], {**CODEX_CALL[1], "keika.project": APP, "keika.change": "branch/d"}), (CODEX_COST[0], {**CODEX_COST[1], "keika.project": APP, "keika.change": "branch/d"}), at=NOW + 8, service="codex")
        doc = store.summary(7, "change", APP, NOW + 60)
        rows = {r["key"]: r for r in doc["rows"]}
        a = rows["branch/a"]
        self.assertEqual((a["calls"], a["errors"], a["cost_usd"], a["cost_basis"], a["unpriced"], len(a["runs"])), (4, 1, 0.0065, ["declared", "local"], 1, 2))
        first, second = a["runs"]
        self.assertEqual(([(m["model"], m["cost_usd"], m["cost_basis"], m["unpriced"]) for m in first["models"]]), [("big-1", 0.006, ["declared"], 0), ("other", None, [], 1), ("qwen2.5-coder-0.5b", 0.0, ["local"], 0)])
        self.assertEqual((second["calls"], second["errors"], second["cost_usd"], second["duration_ms"]), (1, 1, 0.0005, 1000.0))  # a call that failed is no call, and took its time
        self.assertEqual((rows["branch/b"]["cost_usd"], rows["branch/b"]["cost_basis"], rows["branch/b"]["unpriced"]), (None, [], 1))  # no price was declared: no cost, and never one made up
        self.assertEqual((rows["branch/c"]["cost_usd"], rows["branch/c"]["cost_basis"], rows["branch/c"]["runs"][0]["agent"]), (0.0421, ["estimated"], "claude"))
        self.assertEqual((rows["branch/d"]["cost_usd"], rows["branch/d"]["unpriced"], rows["branch/d"]["calls"]), (0.03, 0, 1))  # Codex says its cost once a turn: its calls are not unpriced
        self.assertEqual((doc["total"]["cost_usd"], doc["total"]["unpriced"], doc["total"]["cost_basis"]), (round(0.0065 + 0.0421 + 0.03, 9), 2, ["declared", "estimated", "local"]))
        self.assertEqual([usage.cost(r) for r in (rows["branch/a"], rows["branch/b"], rows["branch/c"], first["models"][2])], ["$0.0065 + 1 call unpriced", "-", "$0.04", "nothing"])
        self.assertEqual([usage.money(v) for v in (0, 0.0000001, 0.000135, 0.0065, 0.01, 12.3456, 1234.5, None, True)], ["$0", "under $0.000001", "$0.000135", "$0.0065", "$0.01", "$12.35", "$1,234.50", "-", "-"])
        self.assertEqual([usage.spent(v) for v in (None, 0, 420, 999.6, 1500, 59_949, 61_000, 3_725_000)], ["-", "0 ms", "420 ms", "1,000 ms", "1.5 s", "59.9 s", "1 min 1 s", "62 min 5 s"])

    def test_the_report_by_change(self):
        self.assertEqual(usage.markdown(store.summary(7, "change", APP, NOW)), f"# Usage by change, the last 7 days in `{APP}`\n\nRecording is off; `keika usage on` starts it. No model call was reported in the last 7 days in `{APP}`.\n")
        text = usage.markdown(self.two_sessions())
        self.assertIn(f"# Usage by change, the last 7 days in `{APP}`\n\nRecording since 2027-01-15T08:00:00Z. 2 runs on 2 changes; 1 call named no change. As of 2027-01-15T08:01:00Z.\n\n", text)
        self.assertIn(
            "| Change | Run | Agent | Model | Calls | Tokens in | Tokens out | Cache read | Time | Cost | Updated |\n|---|---|---|---|---|---|---|---|---|---|---|\n"
            "| `branch/fix-typo` | 1 run | | | 1 | 300 | 20 | 0 | 400 ms | nothing | 2027-01-15T08:00:20Z |\n"
            "| | `s-two` | Keika's model door | `qwen2.5-coder-0.5b` | 1 | 300 | 20 | 0 | 400 ms | nothing | 2027-01-15T08:00:20Z |\n"
            "| `branch/add-farewell` | 1 run | | | 2 | 1,200 | 100 | 400 | 2.4 s | nothing | 2027-01-15T08:00:10Z |\n"
            "| | `s-one` | Keika's model door | `qwen2.5-coder-0.5b` | 2 | 1,200 | 100 | 400 | 2.4 s | nothing | 2027-01-15T08:00:10Z |\n"
            "| no change named | 1 run | | | 1 | 50 | 5 | 0 | 100 ms | nothing | 2027-01-15T08:00:30Z |\n"
            "| | no session named | Keika's model door | `qwen2.5-coder-0.5b` | 1 | 50 | 5 | 0 | 100 ms | nothing | 2027-01-15T08:00:30Z |\n"
            "| **All** | 3 runs | | | 4 | 1,550 | 125 | 400 | 2.9 s | nothing | 2027-01-15T08:00:30Z |\n", text)
        self.assertIn("\n1 call on this machine named no project in that time (tokens: 7 in, 3 out; last 2027-01-15T08:00:40Z): it is in no project's figures.\n", text)
        self.assertIn("- A run is the calls of one session on one change.", text)
        self.assertIn("neither is guessed.\n", text)
        across = usage.markdown(store.summary(7, "change", None, NOW + 60))
        self.assertIn("| Project | Change | Run | Agent | Model | Calls |", across)
        self.assertIn(f"| `{APP}` | `branch/fix-typo` | 1 run | | | 1 | 300 |", across)
        self.assertIn("| not known | no change named | 1 run | | | 1 | 7 |", across)
        self.assertNotIn("named no project in that time", across)  # across projects it is a row
        one = usage.markdown(store.summary(7, "change", APP, NOW + 60, session="s-one", since=NOW + 5, until=NOW + 15))
        self.assertIn(f"# Usage by change, from 2027-01-15T08:00:05Z until 2027-01-15T08:00:15Z in `{APP}`, session `s-one`\n", one)
        by_project = usage.markdown(store.summary(7, "project", None, NOW + 60))
        self.assertIn(f"| `{APP}` | 4 | 1,550 | 125 | 400 | 0 | 2.9 s | nothing | 0 | 0 | 2 | 2027-01-15T08:00:30Z |\n", by_project)  # the same numbers, by project

    def test_every_checkout_of_a_repository_is_the_project(self):
        def git(where, *args):
            env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
            subprocess.run(["git", "-C", str(where), *args], check=True, capture_output=True, env=env)

        main, tree, apart = self.home / "app", self.home / "app-farewell", self.home / "plain"
        for made in (main, apart):
            made.mkdir()
        git(main, "init", "-q", "-b", "main")
        (main / "greet.py").write_text("x = 1\n")
        git(main, "add", ".")
        git(main, "commit", "-q", "-m", "first")
        git(main, "worktree", "add", "-q", str(tree), "-b", "add-farewell")
        self.assertEqual(store.places(str(main)), [str(main), str(tree)])
        self.assertEqual(store.places(str(tree)), [str(tree), str(main)])  # asked from a worktree: itself, then the main checkout and the rest
        self.assertEqual(store.places(str(apart)), [str(apart)])  # no repository: the directory alone
        self.assertEqual(store.places(str(self.home / "absent")), [str(self.home / "absent")])
        store.switch(True, NOW)
        self.keep(door_call(str(main), "branch/add-farewell", "s-one"))  # the door's caller names the main checkout
        usage.heard({"host": "claude", "kind": "stop", "session": "c1", "root": str(tree), "files": [], "at": NOW})  # a session the hooks heard, in the change's own worktree
        self.keep((CLAUDE_CALL[0], {**CLAUDE_CALL[1], "session.id": "c1"}), service="claude-code")
        for root in (main, tree):
            doc = panel_usage.data(root, {"by": ["change"]})
            self.assertEqual((doc["project"], doc["among"], doc["total"]["calls"], doc["total"]["tokens_in"]), (str(root), store.places(str(root)), 2, 1240), root)
            self.assertEqual([(r["key"], r["project"], r["calls"]) for r in doc["rows"]], [("branch/add-farewell", str(root), 1), (None, str(root), 1)])
        self.assertEqual(panel_usage.data(apart, {"by": ["change"]})["total"]["calls"], 0)
        self.assertEqual(store.summary(7, "change", str(main), NOW + 60)["total"]["calls"], 1)  # without the project's places, the one directory

    def test_a_store_from_before_keeps_what_it_has_and_gains_the_columns(self):
        self.home.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(store.database())) as db, db:
            db.execute("CREATE TABLE event (id INTEGER PRIMARY KEY, at REAL NOT NULL, source TEXT NOT NULL, agent TEXT NOT NULL, session TEXT, project TEXT, kind TEXT NOT NULL, model TEXT, tool TEXT, ok INTEGER, duration_ms REAL, tokens_in INTEGER, tokens_out INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER, cost_usd REAL, path TEXT)")
            db.execute("CREATE TABLE session (agent TEXT NOT NULL, session TEXT NOT NULL, project TEXT, first REAL NOT NULL, last REAL NOT NULL, PRIMARY KEY (agent, session))")
            db.execute("INSERT INTO event (at, source, agent, session, project, kind, model, tokens_in, tokens_out, cost_usd) VALUES (?, 'otlp', 'claude', 's1', ?, 'call', 'claude-sonnet-5', 1200, 300, 0.0421)", (NOW, APP))
            db.execute("INSERT INTO event (at, source, agent, session, project, kind, model, tokens_in, tokens_out) VALUES (?, 'otlp', 'keika-models', NULL, NULL, 'call', 'qwen2.5-coder-0.5b', 25, 8)", (NOW,))
            db.execute("PRAGMA user_version=1")
        store.switch(True, NOW)
        doc = store.summary(7, "change", APP, NOW + 60)
        self.assertEqual([(r["key"], r["calls"], r["cost_usd"], r["cost_basis"]) for r in doc["rows"]], [(None, 1, 0.0421, ["estimated"])])  # what it kept names no change, and its cost was an agent's own estimate
        self.assertEqual((doc["unattributed"]["calls"], doc["unattributed"]["cost_usd"]), (1, None))
        self.keep(door_call(APP, "branch/a", "s1", cost=0.0, basis="local"), at=NOW + 1)
        self.assertEqual(store.summary(7, "change", APP, NOW + 60)["rows"][0]["key"], "branch/a")
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(([row[1] for row in db.execute("PRAGMA table_info(event)")], db.execute("PRAGMA user_version").fetchone()[0]), (["id", *store.FIELDS], store.SCHEMA))


class AskedTest(Store):
    """The model asked for, kept beside the one that answered: shown where they differ, never filled in where not said."""

    def keep(self, *calls, at=NOW, service="keika-models"):
        return store.record(otlp.events(export(service, *calls, at=at), at)[0])

    def test_the_model_asked_for_beside_the_one_that_answered(self):
        store.switch(True, NOW)
        self.keep(door_call(APP, "branch/a", "s1", model="qwen3.5-9b", asked="default", cost=0.0, basis="local"), at=NOW)
        self.keep(door_call(APP, "branch/a", "s1", model="qwen3.5-9b", asked="default", cost=0.0, basis="local"), at=NOW + 1)
        self.keep(door_call(APP, "branch/a", "s1", model="qwen3.5-9b", asked="qwen3.5-9b", cost=0.0, basis="local"), at=NOW + 2)
        self.keep(door_call(APP, "branch/a", "s1", model="gpt-x-2026-01-01", asked="src/gpt-x", error="429"), at=NOW + 3)
        self.keep(CLAUDE_CALL, at=NOW + 4, service="claude-code")  # an agent's own telemetry names one model, without saying which
        doc = usage.worded(store.summary(7, "change", APP, NOW + 60))
        (run,) = doc["rows"][0]["runs"]
        qwen, gpt = run["models"]
        self.assertEqual(qwen["asked_for"], [{"model": "default", "calls": 2, "errors": 0}, {"model": "qwen3.5-9b", "calls": 1, "errors": 0}])
        self.assertEqual(qwen["text"]["model"], "qwen3.5-9b (asked for default)")  # only the name that differs is said
        self.assertEqual((gpt["model"], gpt["asked_for"], gpt["text"]["model"]), ("gpt-x-2026-01-01", [{"model": "src/gpt-x", "calls": 0, "errors": 1}], "gpt-x-2026-01-01 (asked for src/gpt-x)"))
        self.assertEqual(sum(m["calls"] + m["errors"] for m in run["models"]), sum(a["calls"] + a["errors"] for m in run["models"] for a in m["asked_for"]))  # the breakdown is the same calls
        rows = {r["key"]: r for r in usage.worded(store.summary(7, "model", None, NOW + 60))["rows"]}
        self.assertEqual(rows["claude-sonnet-5"]["asked_for"], [{"model": None, "calls": 1, "errors": 0}])  # not said: not known, never the answered model copied over
        self.assertEqual(rows["claude-sonnet-5"]["text"]["model"], "claude-sonnet-5")
        self.assertEqual(rows["qwen3.5-9b"]["asked_for"][0], {"model": "default", "calls": 2, "errors": 0})
        self.assertNotIn("asked_for", store.summary(7, "agent", None, NOW + 60)["rows"][0])  # an agent is no model
        text = usage.markdown(usage.worded(store.summary(7, "model", None, NOW + 60)))
        self.assertIn("| `qwen3.5-9b` (asked for `default`) | 3 |", text)
        self.assertIn("| `claude-sonnet-5` | 1 |", text)
        self.assertIn("`qwen3.5-9b` (asked for `default`), `gpt-x-2026-01-01` (asked for `src/gpt-x`)", usage.changes(doc))
        page = panel_usage.section(panel_usage.data(Path(APP), {}))
        self.assertIn("<code>qwen3.5-9b</code> (asked for <code>default</code>)", page)
        self.assertTrue(well_nested(page))

    def test_a_store_of_schema_two_gains_the_column_and_its_rows_say_not_known(self):
        self.home.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(store.database())) as db, db:
            db.execute("CREATE TABLE event (id INTEGER PRIMARY KEY, at REAL NOT NULL, source TEXT NOT NULL, agent TEXT NOT NULL, session TEXT, project TEXT, kind TEXT NOT NULL, model TEXT, tool TEXT, ok INTEGER, duration_ms REAL, tokens_in INTEGER, tokens_out INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER, cost_usd REAL, path TEXT, change TEXT, cost_basis TEXT)")
            db.execute("CREATE TABLE session (agent TEXT NOT NULL, session TEXT NOT NULL, project TEXT, first REAL NOT NULL, last REAL NOT NULL, PRIMARY KEY (agent, session))")
            db.execute("INSERT INTO event (at, source, agent, session, project, kind, model, tokens_in, tokens_out, cost_usd, change, cost_basis) VALUES (?, 'otlp', 'keika-models', 's1', ?, 'call', 'qwen2.5-coder-0.5b', 25, 8, 0.0, 'branch/a', 'local')", (NOW, APP))
            db.execute("PRAGMA user_version=2")
        store.switch(True, NOW)
        self.keep(door_call(APP, "branch/a", "s1", asked="default", cost=0.0, basis="local"), at=NOW + 1)
        (model,) = store.summary(7, "change", APP, NOW + 60)["rows"][0]["runs"][0]["models"]
        self.assertEqual((model["calls"], model["asked_for"]), (2, [{"model": "default", "calls": 1, "errors": 0}, {"model": None, "calls": 1, "errors": 0}]))  # the old row kept, its model asked for not known
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(([row[1] for row in db.execute("PRAGMA table_info(event)")], db.execute("PRAGMA user_version").fetchone()[0]), (["id", *store.FIELDS], store.SCHEMA))
            self.assertEqual(db.execute("SELECT asked_for FROM event ORDER BY at").fetchall(), [(None,), ("default",)])


class SeamsTest(Store):
    """The shell's two seams for a change: its cost on its row in every list (`on_rows`), its runs on its page
    (`per_change`). Both read the rows `by=change` gives, everything recorded, so they cannot differ."""

    ROOT = Path("/w/app")

    def setUp(self):
        super().setUp()
        self.now = time.time()
        calls = (
            (self.now - 9 * DAY, door_call("/w/app", "branch/add-farewell", "s-old", given=400, made=10, ms=300, cost=0.0, basis="local")),  # older than the page's 7 days
            (self.now - 30, door_call("/w/app", "branch/add-farewell", "s-one", given=600, made=30, ms=900, cost=0.0, basis="local")),
            (self.now - 20, door_call("/w/app", "branch/fix-typo", "s-two", model="big-1", given=300, made=20, ms=400, cost=0.0012, basis="declared")),
            (self.now - 15, door_call("/w/app", "branch/fix-typo", "s-two", model="other", given=10, made=2, ms=50)),
            (self.now - 12, door_call("/w/app", "branch/no-price", "s-three", model="other", given=10, made=2, ms=50)),
            (self.now - 10, door_call("/w/app", given=50, made=5)),  # the project, and no change
            (self.now - 5, door_call("/w/other", "branch/add-farewell", "s-elsewhere")),  # another project's change of the same name
        )
        self.recorded = lambda: [store.record(otlp.events(export("keika-models", call, at=at), at)[0]) for at, call in calls]

    def test_nothing_while_usage_is_not_recorded(self):
        store.switch(True, self.now - 10 * DAY)
        self.recorded()
        store.switch(False)
        self.assertEqual(panel_usage.on_rows(self.ROOT), {})  # the section is not shown either
        self.assertFalse(panel_usage.shown(panel_usage.data(self.ROOT, {"change": ["branch/add-farewell"]})))
        self.assertTrue(panel_usage.per_change)

    def test_a_changes_row_says_its_whole_cost_and_where_it_comes_from(self):
        store.switch(True, self.now - 10 * DAY)
        self.recorded()
        rows = panel_usage.on_rows(self.ROOT)
        self.assertEqual(sorted(rows), ["branch/add-farewell", "branch/fix-typo", "branch/no-price"])  # no figure for the calls that named no change, nor for another project's
        self.assertEqual({key: found["text"] for key, found in rows.items()}, {"branch/add-farewell": "cost nothing", "branch/fix-typo": "cost $0.0012 + 1 call unpriced", "branch/no-price": "1 call, no cost said"})
        self.assertRegex(rows["branch/add-farewell"]["title"], r"^keika usage: 2 runs, 2 calls, 1\.2 s of the models' time; every call recorded for this change; the last \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")  # the run of nine days ago counts
        whole = panel_usage.data(self.ROOT, {"by": ["change"]})
        self.assertEqual((whole["days"], {r["key"]: r["updated"] for r in whole["rows"] if r["key"]}), (None, {key: found["title"].rsplit(" ", 1)[1] for key, found in rows.items()}))  # the age on the hover is the row's own
        week = panel_usage.data(self.ROOT, {"by": ["change"], "days": ["7"]})
        self.assertEqual([(r["key"], r["calls"]) for r in week["rows"] if r["key"] == "branch/add-farewell"], [("branch/add-farewell", 1)])  # narrowed only when asked
        said = json.loads(run("usage", "--by", "change", "--format", "json")[1])  # `keika usage` says the same
        self.assertEqual((said["days"], [r["calls"] for r in said["rows"] if r["key"] == "branch/add-farewell" and r["project"] == "/w/app"]), (None, [2]))
        self.assertIn("# Usage by change, everything recorded\n", run("usage", "--by", "change")[1])
        self.assertIn("# Usage, the last 7 days\n", run("usage")[1])  # what is not one change's keeps its window
        self.assertRaises(ValueError, panel_usage.data, self.ROOT, {"days": ["0"]})

    def test_a_changes_page_shows_its_runs(self):
        store.switch(True, self.now - 10 * DAY)
        self.recorded()
        asked = {"change": ["branch/fix-typo"], "branch": ["fix-typo"], "worktree": ["/w/app-typo"]}  # what the page of a change asks
        doc = panel_usage.data(self.ROOT, asked)
        self.assertTrue(panel_usage.shown(doc))
        self.assertEqual((doc["by"], doc["change"], doc["days"], [r["key"] for r in doc["rows"]]), ("change", "branch/fix-typo", None, ["branch/fix-typo"]))
        section = panel_usage.section(json.loads(json.dumps(doc)))
        self.assertTrue(well_nested(section))
        self.assertIn('<h2>What this change cost: <b class="n">$0.0012 + 1 call unpriced</b>, in <b class="n">1</b> run and <b class="n">2</b> model calls: <b class="n">310</b> tokens in, <b class="n">22</b> out, <b class="n">450 ms</b> of the models\' time.</h2>', section)
        self.assertIn('<tr><td><code>s-two</code></td><td>Keika&#x27;s model door</td><td><code>big-1</code>, <code>other</code></td><td class="num">2</td><td class="num">310</td><td class="num">22</td><td class="num">450 ms</td><td class="num">$0.0012 + 1 call unpriced</td>', section)
        self.assertIn("keika usage --change branch/fix-typo · every call recorded for it ·", section)
        self.assertEqual(figure_of(panel_usage.on_rows(self.ROOT), "branch/fix-typo"), "cost " + doc["rows"][0]["text"]["cost"])  # the row and the page say one figure
        old = panel_usage.data(self.ROOT, {"change": ["branch/add-farewell"], "branch": ["add-farewell"]})
        self.assertEqual([run["session"] for run in old["rows"][0]["runs"]], ["s-old", "s-one"])  # a run of nine days ago is one of its runs
        nothing = panel_usage.data(self.ROOT, {"change": ["branch/quiet"], "branch": ["quiet"]})
        self.assertFalse(panel_usage.shown(nothing))  # no call named it: the page of that change gets no section
        self.assertIn("<h2>No model call named this change.</h2>", panel_usage.section(nothing))  # what `/usage.json?change=…` would be drawn as

    def test_a_change_that_landed_is_read_by_the_branch_it_was_made_on(self):
        store.switch(True, self.now - 10 * DAY)
        self.recorded()
        landed = panel_usage.data(self.ROOT, {"change": ["landed/0123abc"], "branch": ["add-farewell"], "sha": ["0123abc"]})
        self.assertEqual((landed["change"], landed["rows"][0]["calls"], panel_usage.shown(landed)), ("branch/add-farewell", 2, True))
        alone = panel_usage.data(self.ROOT, {"change": ["landed/0123abc"], "sha": ["0123abc"]})  # its branch is gone: nothing names it
        self.assertEqual((alone["change"], alone["rows"], panel_usage.shown(alone)), ("landed/0123abc", [], False))


class ReadingTest(Store):
    """What was spent today, as the title bar shows it: one reading, its words, its hover and its age."""

    def calls(self, now):
        midnight = store.midnight(now)
        for at, call in (
            (midnight - 60, door_call("/w/app", "branch/a", "s0", model="big-1", given=900, made=100, ms=800, cost=0.5, basis="declared")),  # yesterday
            (midnight + 60, door_call("/w/app", "branch/a", "s1", given=600, made=30, ms=900, cost=0.0, basis="local")),
            (midnight + 120, door_call("/w/app", "branch/b", "s2", model="big-1", given=300, made=20, ms=400, cost=0.0012, basis="declared")),
            (midnight + 180, door_call("/w/lib", "branch/c", "s3", model="other", given=10, made=2, ms=50)),  # another project, no cost said
            (midnight + 240, door_call(given=7, made=3, ms=60)),  # no project named
        ):
            store.record(otlp.events(export("keika-models", call, at=at), at)[0])
        return midnight

    def test_today_on_this_machine_and_this_projects_share(self):
        now = NOW
        store.switch(True, now - 2 * DAY)
        midnight = self.calls(now)
        doc = usage.today("/w/app", ["/w/app", "/w/app-b"], now)
        self.assertEqual((doc["kind"], doc["reading"], doc["from"], doc["asked"], doc["project"], doc["among"]), ("usage-reading", "today", store.stamp(midnight), store.stamp(now), "/w/app", ["/w/app", "/w/app-b"]))
        every, mine = doc["all"], doc["mine"]
        self.assertEqual((every["calls"], every["tokens_in"], every["tokens_out"], every["cost_usd"], every["unpriced"], every["duration_ms"]), (4, 917, 55, 0.0012, 2, 1410.0))  # yesterday's call is not today's
        self.assertEqual((mine["calls"], mine["tokens_in"], mine["cost_usd"], mine["text"]["cost"]), (2, 900, 0.0012, "$0.0012"))
        self.assertEqual(doc["text"], "today: 972 tokens, $0.0012 + 2 calls unpriced")  # 917 in and 55 out
        self.assertEqual(doc["title"], f"keika usage: since 00:00, this machine's own time, every project: 4 calls, 917 tokens in, 55 out, 1.4 s of the models' time, $0.0012 + 2 calls unpriced; this project: $0.0012 in 2 calls; the last call {store.stamp(midnight + 240)}")
        self.assertEqual((doc["updated"], doc["age_seconds"]), (store.stamp(midnight + 240), int(now - midnight - 240)))
        everywhere = store.summary(None, "project", None, now, since=midnight)["total"]  # the same sums as `keika usage`
        self.assertEqual({k: every[k] for k in ("calls", "tokens_in", "cost_usd", "updated")}, {k: everywhere[k] for k in ("calls", "tokens_in", "cost_usd", "updated")})
        self.assertIsNone(usage.today(None, None, now)["mine"])
        json.dumps(doc)

    def test_a_day_with_nothing_and_a_record_that_is_off(self):
        self.assertEqual({k: usage.today("/w/app", None, NOW)[k] for k in ("text", "why", "updated", "age_seconds")}, {"text": None, "why": "usage is not recorded: `keika usage on` starts it", "updated": None, "age_seconds": None})
        store.switch(True, NOW - DAY)
        quiet = usage.today("/w/app", None, NOW)
        self.assertEqual((quiet["text"], quiet["title"], quiet["updated"]), ("today: no model call", "keika usage: no model call reported on this machine since 00:00, its own time", None))
        self.calls(NOW)
        store.switch(False)
        off = usage.today("/w/app", None, NOW)
        self.assertEqual((off["recording"], off["text"]), (False, "today: 972 tokens, $0.0012 + 2 calls unpriced"))  # what was recorded while it was on is still true

    def test_a_day_of_models_served_here_cost_nothing(self):
        store.switch(True, NOW - DAY)
        at = store.midnight(NOW) + 60
        store.record(otlp.events(export("keika-models", door_call("/w/app", "branch/a", "s1", cost=0.0, basis="local"), at=at), at)[0])
        doc = usage.today("/w/app", None, NOW)
        self.assertEqual((doc["text"], doc["all"]["cost_basis"]), ("today: 50 tokens, cost nothing", ["local"]))  # every call was a model served on this machine

    def test_the_command_and_the_address_give_the_same_reading(self):
        project = self.home / "app"
        project.mkdir()
        store.switch(True)
        now = time.time()
        for at, call in ((now - 20, door_call(str(project), "branch/a", "s1", cost=0.0, basis="local")), (now - 10, door_call(given=7, made=3))):
            store.record(otlp.events(export("keika-models", call, at=at), at)[0])
        said = json.loads(run("usage", "today", "--project", str(project), "--format", "json")[1])
        shown = panel_usage.data(project, {"reading": ["today"]})  # `/usage.json?reading=today` on the project's own service
        for doc in (said, shown):
            doc.pop("asked"), doc.pop("age_seconds")
        self.assertEqual(said, json.loads(json.dumps(shown)))
        self.assertEqual((said["mine"]["calls"], said["all"]["calls"], said["text"]), (1, 2, "today: 60 tokens, cost nothing + 1 call unpriced"))
        code, text, err = run("usage", "--project", str(project), "today")  # the option before the word, too
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(text.startswith("Today: 60 tokens, cost nothing + 1 call unpriced.\n\nkeika usage: since 00:00, this machine's own time, every project: 2 calls,"))
        self.assertRegex(text, r"\nAs of \S+Z; the last call counted was \d+ s before\.\n$")
        self.assertRaisesRegex(ValueError, "^`reading` is `today`$", panel_usage.data, project, {"reading": ["week"]})
        self.assertEqual(panel_usage.section(shown), '<p class="detail">today: 60 tokens, cost nothing + 1 call unpriced</p>')

    def test_the_words_of_a_count(self):
        self.assertEqual([usage.short(n) for n in (0, 917, 999, 1000, 2774, 9949, 9999, 18_200, 999_499, 999_500, 1_234_567)], ["0", "917", "999", "1.0k", "2.8k", "9.9k", "10k", "18k", "999k", "1.0M", "1.2M"])
        store.switch(True, NOW - DAY)
        at = store.midnight(NOW) + 60
        store.record(otlp.events(export("keika-models", door_call(given=7, made=3), at=at), at)[0])
        self.assertEqual(usage.today(None, None, NOW)["text"], "today: 10 tokens, no cost said")


class WindowTest(Store):
    """Meter's reading for the title bar, through the engine's `keika.window.readings`: today on this machine."""

    def test_today_in_a_few_words_with_the_age_of_its_figure(self):
        from keika_meter import window

        self.assertIsNone(window.reading(NOW))  # nothing recorded: no chip
        store.switch(True, NOW - DAY)
        quiet = window.reading(NOW)
        self.assertEqual((quiet["label"], quiet["at"], quiet["state"]), ("today: no model call", store.stamp(NOW), "ok"))  # no call: read now
        midnight = store.midnight(NOW)
        for at, call in ((midnight + 60, door_call("/w/app", "branch/a", "s1", given=600, made=30, cost=0.0, basis="local")), (midnight + 120, door_call("/w/lib", "branch/b", "s2", model="big-1", given=300, made=20, cost=0.0012, basis="declared"))):
            store.record(otlp.events(export("keika-models", call, at=at), at)[0])
        said = window.reading(NOW)
        self.assertEqual(said["label"], "today: 950 tokens, $0.0012")
        self.assertEqual(said["at"], store.stamp(midnight + 120))  # the last call counted: the figure's age
        self.assertEqual(said["state"], "ok")
        self.assertEqual(said["title"], usage.today(None, None, NOW)["title"])  # the words `keika usage today` prints
        self.assertEqual(said["label"], usage.today(None, None, NOW)["text"])
        store.switch(False)
        off = window.reading(NOW)
        self.assertEqual((off["label"], off["state"]), ("today: 950 tokens, $0.0012", "warn"))
        self.assertTrue(off["title"].startswith("usage is no longer recorded (`keika usage on` starts it again); keika usage: since 00:00"))
        self.assertLessEqual(len(off["title"]), 300)
        self.assertEqual(json.loads(json.dumps(off)), off)

    def test_it_is_declared_where_the_engine_looks_and_takes_nothing(self):
        from keika_meter import window

        from keika.extensions import BUILTINS
        text = repr(BUILTINS)
        self.assertNotIn("keika.door.reports", BUILTINS)  # no model gateway is shipped
        self.assertIsNone(window.reading())


def figure_of(rows, key):
    return rows[key]["text"]


class ListenerTest(Store):
    """keika's hook hands its events to `usage.heard` through the `keika.hooks` entry point."""

    def test_the_entry_point_is_declared_and_takes_what_the_hook_tells(self):
        from keika.extensions import BUILTINS
        text = repr(BUILTINS)
        self.assertIn("keika_meter.usage:heard", text)
        store.switch(True, NOW)

        class Point:
            name = "usage"

            def load(self):
                return usage.heard

        project = self.home / "project"
        (project / "pkg").mkdir(parents=True)
        (project / "pkg" / "a.py").write_text("x = 1\n")
        event = {"hook_event_name": "PostToolUse", "session_id": "s7", "cwd": str(project), "tool_name": "Edit", "tool_input": {"file_path": str(project / "pkg" / "a.py")}}
        with mock.patch.object(hook, "entry_points", return_value=[Point()]):
            hook.tell(event, None, "claude", now=NOW)
            hook.tell({"hook_event_name": "Stop", "session_id": "s7", "cwd": str(project)}, None, "claude", now=NOW + 1)
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(db.execute("SELECT source, agent, session, project, kind, path FROM event ORDER BY id").fetchall(), [("hook", "claude", "s7", str(project), "edit", "pkg/a.py"), ("hook", "claude", "s7", str(project), "stop", None)])
            self.assertEqual(db.execute("SELECT agent, session, project FROM session").fetchall(), [("claude", "s7", str(project))])


class CommandTest(Store):
    def test_import_honors_opt_in_and_reads_a_real_otlp_file(self):
        file = self.home / "export.json"
        file.write_text(json.dumps(export("claude-code", CLAUDE_CALL, at=time.time())))
        code, out, err = run("usage", "import", str(file))
        self.assertEqual((code, err, json.loads(out)["recorded"]), (0, "", 0))
        store.switch(True)
        code, out, err = run("usage", "import", str(file))
        self.assertEqual((code, err), (0, ""))
        self.assertGreater(json.loads(out)["recorded"], 0)
        file.write_text("[]")
        self.assertEqual(run("usage", "import", str(file))[0], 2)
        self.assertEqual(run("usage", "import", str(file.with_name("missing.json")))[0], 2)

    def test_on_off_status_and_the_report(self):
        self.assertEqual(run("usage", "status"), (0, "Recording is off; `keika usage on` starts it. Nothing has been recorded.\n", ""))
        self.assertIn("Recording is off, and nothing was recorded.", run("usage")[1])
        with mock.patch.object(usage, "door_answers", return_value=False):  # never the person's own door
            code, out, err = run("usage", "on")
            elsewhere = run("usage", "on", "--port", "9001")[1]  # a door on port 9001: the lines for that address
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^Recording is on, since \S+Z\. Nothing has been recorded\.\n\nHook events are now recorded")
        self.assertIn("No telemetry receiver or model gateway is started", out)
        self.assertTrue(store.recording())
        self.assertNotIn("OTEL_EXPORTER_OTLP_ENDPOINT", elsewhere)
        self.assertIn("No telemetry receiver", elsewhere)
        self.assertEqual(run("usage", "on", "--port", "0")[0], 2)
        store.record(otlp.events(export("claude-code", CLAUDE_CALL, at=time.time()), time.time())[0])
        usage.heard({"host": "claude", "kind": "stop", "session": "s1", "root": str(self.home), "files": [], "at": time.time()})
        status = json.loads(run("usage", "status", "--format", "json")[1])
        self.assertEqual((status["kind"], status["recording"], status["events"]), ("usage-status", True, 2))
        report = json.loads(run("usage", "--format", "json", "--days", "30")[1])
        self.assertEqual((report["kind"], report["by"], report["days"], report["project"]), ("usage", "project", 30, None))
        mine = json.loads(run("usage", "--format", "json", "--project", str(self.home))[1])
        self.assertEqual((mine["by"], mine["project"]), ("model", str(self.home)))
        self.assertIn("| Day |", run("usage", "--by", "day")[1])
        self.assertRegex(run("usage", "off")[1], r"^Recording is off; `keika usage on` starts it\. 2 events from ")
        self.assertEqual(run("usage", "--by", "mood")[0], 2)
        self.assertEqual(run("usage", "--days", "0")[0], 2)

    def test_by_change_the_command_and_the_panel_say_the_same(self):
        project = self.home / "app"
        project.mkdir()
        store.switch(True)
        now = time.time()
        for at, call in ((now - 30, door_call(str(project), "branch/add-farewell", "s-one", given=600, made=30, cost=0.0, basis="local")), (now - 20, door_call(str(project), "branch/fix-typo", "s-two", model="big-1", given=300, made=20, cost=0.0012, basis="declared")), (now - 10, door_call(given=7, made=3))):
            store.record(otlp.events(export("keika-models", call, at=at), at)[0])
        said = json.loads(run("usage", "--project", str(project), "--by", "change", "--format", "json")[1])
        shown = panel_usage.data(project, {"by": ["change"]})  # what `/usage.json?by=change` answers on the project's own service
        for doc in (said, shown):
            doc.pop("asked")
        self.assertEqual(said, json.loads(json.dumps(shown)))  # one function, two surfaces: every number is the same
        self.assertEqual([(r["key"], r["runs"][0]["session"], r["runs"][0]["models"][0]["model"], r["cost_usd"], r["cost_basis"]) for r in said["rows"]], [("branch/fix-typo", "s-two", "big-1", 0.0012, ["declared"]), ("branch/add-farewell", "s-one", "qwen2.5-coder-0.5b", 0.0, ["local"])])
        self.assertEqual((said["unattributed"]["calls"], said["unattributed"]["unpriced"]), (1, 1))
        typo, farewell = said["rows"]  # and each figure's cost and time in the words the table prints, for whatever shows them
        self.assertEqual((typo["text"], typo["runs"][0]["text"]), ({"cost": "$0.0012", "time": "500 ms"},) * 2)
        self.assertEqual(typo["runs"][0]["models"][0]["text"], {"cost": "$0.0012", "time": "500 ms", "model": "big-1"})  # a model also in words: the one that answered, nothing asked said
        self.assertEqual((farewell["text"], said["total"]["text"], said["unattributed"]["text"]), ({"cost": "nothing", "time": "500 ms"}, {"cost": "$0.0012", "time": "1.0 s"}, {"cost": "-", "time": "500 ms"}))
        self.assertEqual(json.loads(run("usage", "--format", "json")[1])["rows"][0]["text"], {"cost": "$0.0012", "time": "1.0 s"})
        code, text, err = run("usage", "--project", str(project), "--by", "change")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("2 runs on 2 changes. As of ", text)
        self.assertRegex(text, r"\| `branch/fix-typo` \| 1 run \| \| \| 1 \| 300 \| 20 \| 0 \| 500 ms \| \$0\.0012 \| \S+Z \|\n\| \| `s-two` \| Keika's model door \| `big-1` \| 1 \| 300 \| 20 \| 0 \| 500 ms \| \$0\.0012 \|")
        self.assertRegex(text, r"\| `branch/add-farewell` \| 1 run \| \| \| 1 \| 600 \| 30 \| 0 \| 500 ms \| nothing \|")
        self.assertIn("1 call on this machine named no project in that time (tokens: 7 in, 3 out;", text)
        one = json.loads(run("usage", "--project", str(project), "--change", "branch/fix-typo", "--format", "json")[1])  # a change named: grouped by change
        self.assertEqual((one["by"], one["change"], [r["key"] for r in one["rows"]]), ("change", "branch/fix-typo", ["branch/fix-typo"]))
        turn = json.loads(run("usage", "--session", "s-one", "--since", str(now - 31), "--until", str(now - 29), "--format", "json")[1])  # one stretch of one session, whatever its project
        self.assertEqual((turn["by"], turn["project"], turn["session"], turn["total"]["calls"], turn["total"]["tokens_in"], turn["rows"][0]["project"]), ("change", None, "s-one", 1, 600, str(project)))
        self.assertEqual(run("usage", "--since", "yesterday"), (2, "", "keika: a moment is seconds since 1970, or a time like 2026-12-02T20:15:00Z\n"))
        everywhere = run("usage", "--by", "change")[1]
        self.assertIn(f"| `{project}` | `branch/fix-typo` | 1 run |", everywhere)
        self.assertIn("| not known | no change named | 1 run | | | 1 | 7 | 3 | 0 | 500 ms | - |", everywhere)


class IntakeTest(Store):
    """The panel's routes take an agent's OpenTelemetry export: `POST /v1/logs`, `/v1/metrics`, `/v1/traces`. The shell
    calls each handler with the request's headers, names in lower case, and its body, and sends what it returns."""

    ROOT = Path("/w/app")

    def post(self, path, body, **headers):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        return panel_usage.routes[("POST", path)]({"content-type": "application/json", "content-length": str(len(data)), **headers}, data)

    def test_an_export_is_recorded_while_usage_is_on_and_only_then(self):
        doc = export("claude-code", (CLAUDE_CALL[0], {**CLAUDE_CALL[1], "event.timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "workspace.host_paths": [str(self.ROOT)]}), at=time.time())
        accepted = (200, "application/json; charset=utf-8", '{"partialSuccess": {}}\n')
        self.assertEqual(self.post("/v1/logs", doc), accepted)
        self.assertFalse(store.database().exists())  # off: accepted, and nothing kept
        store.switch(True)
        self.assertEqual(self.post("/v1/logs", doc), accepted)
        self.assertEqual(self.post("/v1/logs", gzip.compress(json.dumps(doc).encode()), **{"content-encoding": "gzip"}), accepted)
        self.assertEqual(self.post("/v1/metrics", {"resourceMetrics": []}), accepted)
        self.assertEqual(self.post("/v1/traces", {"resourceSpans": []}), accepted)
        self.assertEqual(usage.status()["events"], 2)  # the two exports of logs; metrics and traces are not kept
        mine = panel_usage.data(self.ROOT, {})  # what the page draws, and `/usage.json` without arguments
        self.assertEqual((mine["kind"], mine["project"], mine["by"], mine["days"], mine["total"]["calls"], mine["total"]["tokens_in"]), ("usage", str(self.ROOT), "model", 7, 2, 2400))
        json.dumps(mine)  # the shell writes it as JSON
        everywhere = panel_usage.data(self.ROOT, {"scope": ["all"], "by": ["project"], "days": ["30"]})  # `/usage.json?scope=all&by=project&days=30`
        self.assertEqual((everywhere["project"], everywhere["days"], everywhere["rows"][0]["key"]), (None, 30, str(self.ROOT)))
        self.assertEqual(panel_usage.data(Path("/w/other"), {})["total"]["calls"], 0)
        self.assertEqual(panel_usage.data(self.ROOT, {"by": ["mood", "day"]})["by"], "day")  # a name given twice: the last one

    def test_a_refused_argument_is_a_value_error_with_its_sentence(self):
        for query, said in (({"by": ["mood"]}, "`by` is one of project, agent, model, day, change"), ({"since": ["yesterday"]}, "a moment is seconds since 1970, or a time like 2026-12-02T20:15:00Z"), ({"until": ["-5"]}, "a moment is seconds since 1970, or a time like 2026-12-02T20:15:00Z"), ({"days": ["0"]}, "`days` must be a positive integer"), ({"days": ["week"]}, "`days` must be a positive integer")):
            with self.assertRaises(ValueError) as refused:  # the shell answers 400 with the text
                panel_usage.data(self.ROOT, query)
            self.assertEqual(str(refused.exception), said)

    def test_what_is_refused(self):
        store.switch(True)
        status, kind, body = self.post("/v1/logs", b"\x0a\x02\x08\x01", **{"content-type": "application/x-protobuf"})
        self.assertEqual((status, kind), (415, "text/plain; charset=utf-8"))
        self.assertIn("OTEL_EXPORTER_OTLP_PROTOCOL=http/json", body)
        self.assertEqual(panel_usage.routes[("POST", "/v1/logs")]({}, b"{}")[0], 415)  # no content type at all
        self.assertEqual(self.post("/v1/metrics", b"\x0a", **{"content-type": "application/x-protobuf"})[0], 415)
        self.assertEqual(self.post("/v1/traces", b"\x0a", **{"content-type": "application/x-protobuf"})[0], 415)
        self.assertEqual(self.post("/v1/logs", b"{not json"), (400, "text/plain; charset=utf-8", "keika: the export is not JSON\n"))
        self.assertEqual(self.post("/v1/logs", b"not gzip", **{"content-encoding": "gzip"})[0], 400)
        self.assertEqual(self.post("/v1/logs", b"[1, 2]")[0], 200)  # JSON that is no export: accepted, nothing in it
        self.assertEqual(usage.status()["events"], 0)


class PanelTest(Store):
    def test_the_panel_is_there_only_while_usage_is_recorded(self):
        self.assertFalse(panel_usage.shown(store.summary(7, "model", "/w/app", NOW)))  # off: the JSON answers, the page has no section
        self.assertFalse(panel_usage.shown(panel_usage.data(Path("/w/app"), {})))
        store.switch(True, NOW)
        self.assertTrue(panel_usage.shown(store.summary(7, "model", "/w/app", NOW)))
        empty = panel_usage.section(store.summary(7, "model", "/w/app", NOW))
        self.assertIn("<h2>Usage is being recorded; nothing was reported for this project in 7 days.</h2>", empty)
        usage.heard({"host": "claude", "kind": "edit", "session": "s1", "root": "/w/app", "files": ["a.py"], "at": NOW})
        store.record(otlp.events(export("claude-code", CLAUDE_CALL, CLAUDE_TOOL), NOW)[0])
        section = panel_usage.section(store.summary(7, "model", "/w/app", NOW + 1))
        self.assertTrue(well_nested(section))
        self.assertIn('<h2>This project made <b class="n">1</b> model call in 7 days: <b class="n">1,200</b> tokens in, <b class="n">300</b> out, <b class="n">50,000</b> read from the cache, estimated at <b class="n">$0.04</b>.</h2>', section)
        self.assertIn('<td><code>claude-sonnet-5</code></td><td class="num">1</td><td class="num">1,200</td><td class="num">300</td><td class="num">50,000</td><td class="num">2.1 s</td><td class="num">$0.04</td>', section)
        self.assertIn("1 session of Claude Code · 1 tool run · 1 edit heard · last reported 2027-01-15T08:00:00Z", section)
        self.assertIn("recording since 2027-01-15T08:00:00Z", section)
        self.assertNotIn("<th>Change</th>", section)  # no call named a change: no table of changes

    def test_the_page_says_what_each_change_cost(self):
        store.switch(True)
        root, now = Path("/w/app"), time.time()
        for at, call in ((now - 30, door_call("/w/app", "branch/add-farewell", "s-one", given=600, made=30, ms=900, cost=0.0, basis="local")), (now - 20, door_call("/w/app", "branch/<b>fix", "s-two", model="big-1", given=300, made=20, ms=400, cost=0.0012, basis="declared")), (now - 10, door_call("/w/app", given=50, made=5))):
            store.record(otlp.events(export("keika-models", call, at=at), at)[0])
        doc = panel_usage.data(root, {})  # what the page draws
        self.assertEqual((doc["by"], [r["key"] for r in doc["changes"]], doc["total"]["calls"]), ("model", ["branch/<b>fix", "branch/add-farewell", None], 3))
        asked = panel_usage.data(root, {"by": ["change"]})
        self.assertEqual(json.loads(json.dumps(doc["changes"])), json.loads(json.dumps(asked["rows"])))  # the rows `by=change` gives, for the same calls
        self.assertEqual([(r["key"], r["text"]) for r in doc["changes"]], [("branch/<b>fix", {"cost": "$0.0012", "time": "400 ms"}), ("branch/add-farewell", {"cost": "nothing", "time": "900 ms"}), (None, {"cost": "-", "time": "500 ms"})])
        section = panel_usage.section(json.loads(json.dumps(doc)))
        self.assertTrue(well_nested(section))
        self.assertIn('<th>Change</th><th class="num">Runs</th><th class="num">Calls</th><th class="num">Tokens in</th><th class="num">Out</th><th class="num">Time</th><th class="num">Cost</th><th>Updated</th>', section)
        self.assertRegex(section, r'<tr><td><code>branch/&lt;b&gt;fix</code></td><td class="num">1</td><td class="num">1</td><td class="num">300</td><td class="num">20</td><td class="num">400 ms</td><td class="num">\$0\.0012</td><td>\S+Z</td></tr>')
        self.assertRegex(section, r'<tr><td><code>branch/add-farewell</code></td><td class="num">1</td><td class="num">1</td><td class="num">600</td><td class="num">30</td><td class="num">900 ms</td><td class="num">nothing</td>')
        self.assertIn("A run is the calls of one session on one change, joined by what each call said of itself. 1 call of this project named no change. Each change's figures are every call recorded for it, the same as on its row and its page.</p>", section)
        self.assertIn('read from the cache, at <b class="n">$0.0012 + 1 call unpriced</b>.</h2>', section)  # a declared price, and a call nothing said a cost for
        self.assertIn('<td><code>big-1</code></td><td class="num">1</td><td class="num">300</td><td class="num">20</td><td class="num">0</td><td class="num">400 ms</td><td class="num">$0.0012</td>', section)
        self.assertIn('<td><code>qwen2.5-coder-0.5b</code></td><td class="num">2</td><td class="num">650</td><td class="num">35</td><td class="num">0</td><td class="num">1.4 s</td><td class="num">nothing + 1 call unpriced</td>', section)
        local = panel_usage.section(json.loads(json.dumps(panel_usage.data(root, {"change": ["branch/add-farewell"], "by": ["model"]}))))  # every call served on this machine: it cost nothing, and is not called an estimate
        self.assertIn('This change made <b class="n">1</b> model call since recording began:', local)  # one change: all its calls
        self.assertIn('<b class="n">0</b> read from the cache, and cost <b class="n">nothing</b>: the model was served on this machine.</h2>', local)
        self.assertNotRegex(section + local, r"\$0\.00(?!\d)")  # nothing is written as zero dollars and cents
        self.assertNotIn("<b>fix", section)
        one = panel_usage.data(root, {"change": ["branch/add-farewell"], "by": ["change"], "since": [str(now - 31)], "until": [str(now - 29)]})  # `/usage.json?by=change&change=…&since=…&until=…`
        self.assertEqual((one["change"], one["total"]["calls"], one["total"]["duration_ms"], one["rows"][0]["runs"][0]["session"]), ("branch/add-farewell", 1, 900.0, "s-one"))


if __name__ == "__main__":
    unittest.main()
