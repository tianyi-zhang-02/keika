"""`keika mcp`: each tool returns what the command line prints, as text and as the JSON object; a mistake in the
arguments is a tool result in the command's sentence; both protocol revisions are spoken; standard output carries
nothing but responses."""

import contextlib
import copy
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

from helpers import TempRepo, git, write_tree

ROOT = Path(__file__).resolve().parents[1]

from keika import mcp
from keika.cli import main
from keika.mcp import CODEX_META, CURRENT, INSTRUCTIONS, LEGACY, SUPPORTED, TOOLS, Server

ALICE = ("Alice", "alice@example.com")
TREE = {
    "pkg/__init__.py": "",
    "pkg/core.py": "import pkg.util\n",
    "pkg/util.py": "x = 1\n",
    "pkg/dead.py": "y = 2\n",
    "scripts/run.py": "import pkg.core\n",
    "tests/test_core.py": "import pkg.core\n",
    ".keika.toml": 'entry = ["scripts/run.py"]\n',
}


def request(rid, method, params=None, version=None):
    msg = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None or version:
        msg["params"] = dict(params or {})
    if version:
        msg["params"]["_meta"] = {mcp.VERSION_KEY: version, "io.modelcontextprotocol/clientCapabilities": {}}
    return msg


def call(server, name, arguments=None, rid=1, version=None):
    return server.handle(request(rid, "tools/call", {"name": name, "arguments": arguments or {}}, version))


STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def untimed(text):
    return STAMP.sub("<stamp>", text)


def unstamped(doc):
    """The object without the moments it was made at, which differ between two runs."""
    if isinstance(doc, dict):
        return {k: unstamped(v) for k, v in doc.items() if k != "generated_at"}  # at any depth: a brief embeds triage and check
    if isinstance(doc, list):
        return [unstamped(v) for v in doc]
    return doc


class Repo(TempRepo):
    def setUp(self):
        super().setUp()
        write_tree(self.root, TREE)
        git(self.root, "init", "-q")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "start", when=time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(time.time() - 40 * 86400)), author=ALICE)
        write_tree(self.root, {"pkg/util.py": "x = 1\nz = 2\n"})  # uncommitted work, so triage and check have a change to look at
        self.server = Server([self.root])

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main([*argv, "--repo", str(self.root)] if argv[0] in ("why", "impact", "triage", "check", "brief", "landed") else [argv[0], str(self.root), *argv[1:]])
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()


class LegacyProtocolTest(Repo):
    def test_initialize_lists_and_calls(self):
        init = self.server.handle(request(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}))
        result = init["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertEqual(result["capabilities"], {"tools": {"listChanged": False}})
        self.assertEqual(result["serverInfo"]["name"], "keika")
        self.assertEqual(result["instructions"], INSTRUCTIONS)
        self.assertNotIn("resultType", result)
        self.assertIsNone(self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(self.server.handle(request(2, "ping"))["result"], {})
        listed = self.server.handle(request(3, "tools/list"))["result"]["tools"]
        self.assertEqual([t["name"] for t in listed], ["keika_repos", "keika_scan", "keika_why", "keika_impact", "keika_graph", "keika_triage", "keika_check", "keika_brief", "keika_landed", "guard_check", "memory_recall", "memory_write", "usage_summary"])
        answer = call(self.server, "keika_why", {"path": "pkg/core.py"}, rid=4)["result"]
        self.assertFalse(answer["isError"])
        self.assertNotIn("resultType", answer)
        self.assertEqual(answer["content"], [{"type": "text", "text": self.cli("why", "pkg/core.py")}])
        self.assertEqual(unstamped(answer["structuredContent"]), unstamped(json.loads(self.cli("why", "pkg/core.py", "--format", "json"))))

    def test_an_unknown_handshake_version_gets_the_newest_legacy_one(self):
        result = self.server.handle(request(1, "initialize", {"protocolVersion": CURRENT}))["result"]
        self.assertEqual(result["protocolVersion"], LEGACY[0])


class CurrentProtocolTest(Repo):
    def test_discover_and_call_without_a_handshake(self):
        found = self.server.handle(request("d-1", "server/discover", version=CURRENT))["result"]
        self.assertEqual(found["resultType"], "complete")
        self.assertEqual(found["supportedVersions"], list(SUPPORTED))
        self.assertEqual(found["capabilities"], {"tools": {}})
        self.assertEqual(found["_meta"][mcp.SERVER_KEY]["name"], "keika")
        self.assertEqual((found["instructions"], found["cacheScope"]), (INSTRUCTIONS, "public"))
        self.assertIsInstance(found["ttlMs"], int)
        listed = self.server.handle(request(2, "tools/list", version=CURRENT))["result"]
        self.assertEqual(listed["resultType"], "complete")
        answer = call(self.server, "keika_repos", rid=3, version=CURRENT)["result"]
        self.assertEqual(answer["resultType"], "complete")
        self.assertEqual(answer["structuredContent"]["repos"][0]["name"], self.root.name)

    def test_a_version_this_server_does_not_speak_is_refused(self):
        error = self.server.handle(request(1, "tools/list", version="1900-01-01"))["error"]
        self.assertEqual(error["code"], -32022)
        self.assertEqual(error["data"], {"supported": list(SUPPORTED), "requested": "1900-01-01"})
        self.assertIn(CURRENT, error["data"]["supported"])
        self.assertIn("2025-11-25", error["data"]["supported"])


class ToolsTest(Repo):
    def test_every_tool_returns_what_the_command_line_prints(self):
        cases = {
            "keika_scan": ({}, ("scan",), ("scan", "--format", "json")),
            "keika_why": ({"path": "pkg/core.py"}, ("why", "pkg/core.py"), ("why", "pkg/core.py", "--format", "json")),
            "keika_impact": ({"target": "pkg/util.py", "edges": "imports"}, ("impact", "pkg/util.py", "--edges", "imports"), ("impact", "pkg/util.py", "--edges", "imports", "--format", "json")),
            "keika_graph": ({}, ("graph",), ("graph", "--format", "json")),
            "keika_triage": ({}, ("triage",), ("triage", "--format", "json")),
            "keika_check": ({}, ("check",), ("check", "--format", "json")),
            "keika_brief": ({"ran": ["unittest: 3 tests OK (exit 0)"]}, ("brief", "--ran", "unittest: 3 tests OK (exit 0)"), ("brief", "--ran", "unittest: 3 tests OK (exit 0)", "--format", "json")),
        }
        for name, (arguments, text_argv, json_argv) in cases.items():
            with self.subTest(name):
                answer = call(self.server, name, arguments)["result"]
                self.assertFalse(answer["isError"])
                self.assertEqual(untimed(answer["content"][0]["text"]), untimed(self.cli(*text_argv)))
                self.assertEqual(unstamped(answer["structuredContent"]), unstamped(json.loads(self.cli(*json_argv))))

    def test_a_test_report_is_read_under_the_root_or_by_its_full_path(self):
        write_tree(self.root, {"pkg/test_util.py": "import pkg.util\n"})  # uncommitted too, so it is in the tree the server reads
        (self.root / "junit.xml").write_text('<testsuites><testsuite name="s"><testcase classname="pkg.test_util" name="test_x"/></testsuite></testsuites>')
        answer = call(self.server, "keika_impact", {"target": "pkg/util.py", "report": ["junit.xml"]})["result"]
        self.assertFalse(answer["isError"], answer)
        held = answer["structuredContent"]["tests"]["report"]
        self.assertEqual((held["sources"], held["ran"]), ([str(self.root / "junit.xml")], {"pkg/test_util.py": "passed"}))
        self.assertEqual(unstamped(answer["structuredContent"]), unstamped(json.loads(self.cli("impact", "pkg/util.py", "--report", str(self.root / "junit.xml"), "--format", "json"))))
        answer = call(self.server, "keika_brief", {"report": [str(self.root / "junit.xml")]})["result"]
        self.assertFalse(answer["isError"], answer)
        self.assertEqual(answer["structuredContent"]["validation"]["report"]["cases"], 1)
        answer = call(self.server, "keika_brief", {"report": ["nowhere.xml"]})["result"]
        self.assertTrue(answer["isError"])
        self.assertIn("nowhere.xml", answer["content"][0]["text"])

    def test_a_coverage_report_is_read_under_the_root(self):
        (self.root / "coverage.json").write_text(json.dumps({"files": {"pkg/core.py": {"executed_lines": [1], "missing_lines": []}}}))
        answer = call(self.server, "keika_brief", {"coverage": ["coverage.json"]})["result"]
        self.assertFalse(answer["isError"], answer)
        held = answer["structuredContent"]["validation"]["coverage"]
        self.assertEqual((held["sources"], held["measured"]), ([str(self.root / "coverage.json")], 1))
        self.assertEqual(unstamped(answer["structuredContent"]), unstamped(json.loads(self.cli("brief", "--coverage", str(self.root / "coverage.json"), "--format", "json"))))
        answer = call(self.server, "keika_brief", {"coverage": ["nowhere.json"]})["result"]
        self.assertTrue(answer["isError"])
        self.assertIn("nowhere.json", answer["content"][0]["text"])

    def test_every_object_says_what_it_is(self):
        for name, arguments in (("keika_scan", {}), ("keika_why", {"path": "pkg/core.py"}), ("keika_impact", {"target": "pkg"}), ("keika_graph", {}), ("keika_triage", {}), ("keika_check", {}), ("keika_brief", {}), ("keika_landed", {}), ("keika_repos", {})):
            with self.subTest(name):
                doc = call(self.server, name, arguments)["result"]["structuredContent"]
                self.assertEqual(doc["schema_version"], 1)
                self.assertIsInstance(doc["kind"], str)
        self.assertEqual(call(self.server, "keika_scan")["result"]["structuredContent"]["kind"], "scan")
        self.assertEqual(call(self.server, "keika_impact", {"target": "pkg"})["result"]["structuredContent"]["kind"], "directory")

    def test_a_file_level_graph_has_the_json_as_its_text(self):
        answer = call(self.server, "keika_graph", {"level": "file"})["result"]
        self.assertEqual(answer["structuredContent"]["kind"], "file-graph")
        self.assertEqual(json.loads(answer["content"][0]["text"]), answer["structuredContent"])

    def test_repos(self):
        answer = call(self.server, "keika_repos")["result"]
        repo = answer["structuredContent"]["repos"][0]
        self.assertEqual((repo["name"], repo["root"]), (self.root.name, str(self.root)))
        self.assertEqual((repo["git"]["available"], repo["git"]["commits"], repo["git"]["shallow"], repo["git"]["reason"]), (True, 1, False, None))
        self.assertRegex(repo["git"]["head"], r"^[0-9a-f]{40}$")
        self.assertIn(f"- {self.root.name}: {self.root} (1 commits, head {repo['git']['head'][:7]})", answer["content"][0]["text"])

    def test_mistakes_are_tool_results_in_the_commands_words(self):
        cases = {
            ("keika_why", "path", "nope.py"): "`nope.py` is not a file in the analysed set (excluded, binary or unknown type?)",
            ("keika_impact", "target", "nothing/"): "`nothing` is not a file in the analysed set (excluded, binary or unknown type?)",
            ("keika_triage", "since", "nope"): "`nope` is not a commit, branch or tag in this repository",
            ("keika_check", "since", "nope"): "`nope` is not a commit, branch or tag in this repository",
            ("keika_brief", "since", "nope"): "`nope` is not a commit, branch or tag in this repository",
            ("keika_scan", "root", "/nowhere/at/all"): "`/nowhere/at/all` is not a root this server was started with; `keika_repos` lists them",
        }
        for (name, key, value), sentence in cases.items():
            with self.subTest(name):
                answer = call(self.server, name, {key: value})["result"]
                self.assertEqual(answer, {"content": [{"type": "text", "text": sentence}], "isError": True})
        write_tree(self.root, {"pkg/sub/__init__.py": ""})
        answer = call(self.server, "keika_why", {"path": "__init__.py"})["result"]
        self.assertEqual(answer["content"][0]["text"], "`__init__.py` is ambiguous: pkg/__init__.py, pkg/sub/__init__.py")
        self.assertTrue(answer["isError"])

    def test_bad_requests_are_protocol_errors(self):
        self.assertEqual(call(self.server, "keika_nope")["error"]["code"], -32602)
        self.assertEqual(self.server.handle(request(1, "resources/list"))["error"]["code"], -32601)
        for name, arguments, problem in (
            ("keika_why", {}, "`path` is required"),
            ("keika_why", {"path": 3}, "`path` must be string"),
            ("keika_impact", {"target": "pkg", "edges": "weird"}, "`edges` must be one of all, imports"),
            ("keika_impact", {"target": "pkg", "hops": 0}, "`hops` must be at least 1"),
            ("keika_scan", {"limit": 3}, "unknown argument `limit`; the tool takes root, full"),
            ("keika_brief", {"ran": "unittest: OK"}, "`ran` must be array"),
            ("keika_brief", {"ran": ["unittest: OK", 0]}, "`ran` must be an array of strings"),
            ("keika_repos", {"root": "x"}, "unknown argument `root`; the tool takes none"),
        ):
            with self.subTest(name, problem=problem):
                error = call(self.server, name, arguments)["error"]
                self.assertEqual((error["code"], error["message"]), (-32602, f"{name}: {problem}"))
        self.assertEqual(self.server.handle({"id": 9, "method": "ping"})["error"]["code"], -32600)  # no jsonrpc field
        self.assertIsNone(self.server.handle({"jsonrpc": "2.0", "result": {}, "id": 1}))  # a response to nothing
        self.assertIsNone(self.server.handle([1, 2]))

    def test_schemas_and_annotations(self):
        for tool in TOOLS:
            with self.subTest(tool.name):
                listing = tool.listing()
                schema = listing["inputSchema"]
                self.assertEqual((schema["type"], schema["additionalProperties"]), ("object", False))
                self.assertTrue(set(schema["required"]) <= set(schema["properties"]))
                defaults = {k: v["default"] for k, v in schema["properties"].items() if "default" in v}
                self.assertIsNone(mcp.validate(tool, {**defaults, **{k: "x" for k in schema["required"]}}))
                self.assertEqual(listing["annotations"], {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False})
                self.assertTrue(listing["title"] and listing["description"].endswith("."))


class ReuseTest(Repo):
    """An analysis is reused while the checkout's fingerprint holds; any change to what the analysis reads, or an
    hour, makes the next call read afresh."""

    def setUp(self):
        super().setUp()
        self.calls = 0
        real = mcp.analyze

        def counted(*args, **kwargs):
            self.calls += 1
            return real(*args, **kwargs)

        patcher = unittest.mock.patch.object(mcp, "analyze", counted)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, name="keika_why", arguments=None):
        if arguments is None:
            arguments = {"path": "pkg/core.py"} if name == "keika_why" else {}
        return call(self.server, name, arguments)["result"]

    def test_an_unchanged_checkout_is_analysed_once(self):
        first = self.ask()
        second = self.ask("keika_impact", {"target": "pkg/util.py"})
        third = self.ask("keika_scan")
        self.assertEqual(self.calls, 1)
        self.assertEqual(first["structuredContent"]["meta"]["generated_at"], third["structuredContent"]["meta"]["generated_at"])
        self.assertFalse(second["isError"])

    def test_every_kind_of_change_is_seen(self):
        self.ask()
        write_tree(self.root, {"pkg/util.py": "x = 1\nz = 2\nimport pkg.dead\n"})  # a tracked, already dirty file edited again
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.ask("keika_why", {"path": "pkg/dead.py"})["structuredContent"]["graph"]["dependents"], ["pkg/util.py"])
        self.assertEqual(self.calls, 2)
        write_tree(self.root, {"pkg/fresh.py": "w = 1\n"})  # an untracked file appears
        self.assertIn("pkg/fresh.py", self.ask("keika_scan")["content"][0]["text"])
        self.assertEqual(self.calls, 3)
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "more", author=ALICE)  # HEAD moves, the tree is clean
        self.ask()
        self.assertEqual(self.calls, 4)
        write_tree(self.root, {".keika.toml": 'entry = ["scripts/run.py"]\nkeep = ["pkg/dead.py"]\n'})  # the configuration changes
        self.assertIn("keep", self.ask("keika_why", {"path": "pkg/dead.py"})["structuredContent"]["verdict"]["entry_points"])
        self.assertEqual(self.calls, 5)
        self.ask()
        self.assertEqual(self.calls, 5)

    def test_an_analysis_older_than_an_hour_is_not_reused(self):
        self.ask()
        self.server.clock = lambda: time.time() + mcp.REUSE_SECONDS + 1
        self.ask()
        self.assertEqual(self.calls, 2)

    def test_a_change_query_always_reads_afresh(self):
        self.ask("keika_triage")
        self.ask("keika_check")
        self.ask("keika_brief")
        self.assertEqual(self.calls, 0)  # they analyse through their own path, which is not kept

    def test_without_git_nothing_is_reused(self):
        with tempfile.TemporaryDirectory() as tmp:  # its own directory: inside the fixture it would be part of that repository
            plain = Path(tmp).resolve()
            write_tree(plain, {"a.py": "x = 1\n"})
            server = Server([plain])
            call(server, "keika_scan")
            call(server, "keika_scan")
            self.assertEqual((self.calls, server.kept), (2, {}))


class SeveralCheckoutsTest(TempRepo):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = self.root / "app", self.root / "lib" / "app", self.root / "lib"
        write_tree(self.a, {"a.py": "x = 1\n"})
        write_tree(self.b, {"b.py": "y = 2\n"})
        self.server = Server([self.a, self.b, self.c])

    def test_roots_are_named_and_a_tool_names_one(self):
        repos = call(self.server, "keika_repos")["result"]["structuredContent"]["repos"]
        self.assertEqual([r["name"] for r in repos], ["app", "app-2", "lib"])
        self.assertEqual(repos[0]["git"], {"available": False, "reason": "not-a-repository", "head": None, "shallow": None, "commits": None})
        by_name = call(self.server, "keika_scan", {"root": "app-2"})["result"]["structuredContent"]
        by_path = call(self.server, "keika_scan", {"root": str(self.b)})["result"]["structuredContent"]
        self.assertEqual(by_name["meta"]["repo"]["root"], str(self.b))
        self.assertEqual(by_path["meta"]["repo"]["root"], str(self.b))

    def test_root_is_required_with_several(self):
        answer = call(self.server, "keika_scan")["result"]
        self.assertEqual(answer, {"content": [{"type": "text", "text": "`root` is required: this server serves 3 checkouts; `keika_repos` lists them"}], "isError": True})

    def test_a_root_that_went_away(self):
        server = Server([self.a, self.root / "gone"])
        answer = call(server, "keika_scan", {"root": "gone"})["result"]
        self.assertEqual(answer["content"][0]["text"], f"{self.root / 'gone'}: not a directory")


class HostRootsTest(TempRepo):
    """Without `--root`, the server serves what the host names: its `roots/list` when it offers roots, the workspaces a
    Codex call carries, and the current directory until then."""

    def setUp(self):
        super().setUp()
        self.a, self.b = self.root / "app", self.root / "lib"
        write_tree(self.a, {"a.py": "x = 1\n"})
        write_tree(self.b, {"b.py": "y = 2\n"})
        self.enterContext(contextlib.chdir(self.root))

    @staticmethod
    def initialize(server, roots=True):
        capabilities = {"roots": {"listChanged": True}} if roots else {}
        return server.handle(request(0, "initialize", {"protocolVersion": "2025-06-18", "capabilities": capabilities, "clientInfo": {"name": "t", "version": "0"}}))

    @staticmethod
    def answer(server, rid, roots):
        return server.handle({"jsonrpc": "2.0", "id": rid, "result": {"roots": roots}})

    def roots(self, server):
        return [r["root"] for r in call(server, "keika_repos")["result"]["structuredContent"]["repos"]]

    def test_the_current_directory_until_the_host_speaks(self):
        server = Server(None)
        self.assertEqual(self.roots(server), [str(self.root.resolve())])
        self.assertFalse(server.given)

    def test_a_client_that_offers_roots_is_asked_once_it_is_ready_and_its_directories_become_the_checkouts(self):
        server = Server(None)
        self.initialize(server)
        self.assertEqual(server.outbox, [])  # not before the client says it is ready
        self.assertIsNone(server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(server.outbox, [{"jsonrpc": "2.0", "id": "keika-roots-1", "method": "roots/list"}])
        roots = [
            {"uri": self.a.as_uri(), "name": "app"},
            {"uri": "https://example.com/not-a-file"},
            {"uri": (self.root / "gone").as_uri()},
            {"uri": (self.a / "a.py").as_uri()},
            {"uri": self.a.as_uri()},  # twice: once
        ]
        self.assertIsNone(self.answer(server, "keika-roots-1", roots))
        self.assertEqual(self.roots(server), [str(self.a.resolve())])

    def test_a_change_of_roots_is_asked_about_again_and_a_stale_answer_is_ignored(self):
        server = Server(None)
        self.initialize(server)
        server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.answer(server, "keika-roots-1", [{"uri": self.a.as_uri()}])
        server.outbox.clear()
        server.handle({"jsonrpc": "2.0", "method": "notifications/roots/list_changed"})
        self.assertEqual([r["id"] for r in server.outbox], ["keika-roots-2"])
        self.answer(server, "keika-roots-1", [{"uri": self.b.as_uri()}])  # the old request's answer, late
        self.assertEqual(self.roots(server), [str(self.a.resolve())])
        self.answer(server, "keika-roots-2", [{"uri": self.a.as_uri()}, {"uri": self.b.as_uri()}])
        self.assertEqual(self.roots(server), [str(self.a.resolve()), str(self.b.resolve())])
        self.assertEqual(call(server, "keika_scan")["result"]["isError"], True)  # two checkouts: `root` is required

    def test_a_client_without_roots_is_not_asked_and_an_answer_with_no_directory_changes_nothing(self):
        server = Server(None)
        self.initialize(server, roots=False)
        server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(server.outbox, [])
        server.handle({"jsonrpc": "2.0", "method": "notifications/roots/list_changed"})
        self.assertEqual(server.outbox, [])
        asked = Server(None)
        self.initialize(asked)
        asked.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.answer(asked, "keika-roots-1", [{"uri": "https://example.com/"}, {"uri": (self.root / "gone").as_uri()}])
        self.assertEqual(self.roots(asked), [str(self.root.resolve())])
        self.assertIsNone(asked.handle({"jsonrpc": "2.0", "id": "keika-roots-1", "error": {"code": -32601, "message": "no"}}))

    def test_root_on_the_command_line_settles_it(self):
        server = Server([self.b])
        self.initialize(server)
        server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(server.outbox, [])
        meta = {CODEX_META: {"workspaces": {str(self.a): {"has_changes": False}}}}
        server.handle(request(2, "tools/call", {"name": "keika_repos", "arguments": {}, "_meta": meta}))
        self.assertEqual(self.roots(server), [str(self.b)])

    def test_a_codex_call_names_the_workspaces_of_its_turn(self):
        server = Server(None)
        self.initialize(server, roots=False)
        meta = {"callId": "x", CODEX_META: {"workspaces": {str(self.a): {"latest_git_commit_hash": "0", "has_changes": False}, str(self.root / "gone"): {}}}}
        answer = server.handle(request(2, "tools/call", {"name": "keika_repos", "arguments": {}, "_meta": meta}))
        self.assertEqual([r["root"] for r in answer["result"]["structuredContent"]["repos"]], [str(self.a.resolve())])
        self.assertEqual(self.roots(server), [str(self.a.resolve())])  # and a call without the metadata keeps them
        meta = {CODEX_META: {"workspaces": {}}}
        server.handle(request(3, "tools/call", {"name": "keika_repos", "arguments": {}, "_meta": meta}))
        self.assertEqual(self.roots(server), [str(self.a.resolve())])

    def test_a_plugins_server_serves_nothing_until_the_host_speaks(self):
        server = Server(None, plugin=True)
        self.assertEqual(self.roots(server), [])  # not the current directory: that is the plugin's own
        listing = call(server, "keika_repos")["result"]
        self.assertIn("No checkout yet", listing["content"][0]["text"])
        refused = call(server, "keika_scan")["result"]
        self.assertEqual((refused["isError"], refused["content"][0]["text"]), (True, "`root` is required: this server runs as a plugin and the host has not named a checkout; give the absolute path of the repository"))
        self.initialize(server)
        server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.answer(server, "keika-roots-1", [{"uri": self.a.as_uri()}])
        self.assertEqual(self.roots(server), [str(self.a.resolve())])  # the host's roots, as without the flag
        codex = Server(None, plugin=True)
        meta = {CODEX_META: {"workspaces": {str(self.b): {"has_changes": False}}}}
        codex.handle(request(2, "tools/call", {"name": "keika_repos", "arguments": {}, "_meta": meta}))
        self.assertEqual(self.roots(codex), [str(self.b.resolve())])  # and Codex's workspaces
        self.assertTrue(Server([self.a], plugin=True).given)  # --root settles it, flag or no flag
        self.assertEqual(self.roots(Server([self.a], plugin=True)), [str(self.a)])

    def test_a_plugins_server_takes_the_absolute_root_a_call_names_and_keeps_it(self):
        server = Server(None, plugin=True)
        answer = call(server, "keika_scan", {"root": str(self.a)})["result"]
        self.assertEqual((answer["isError"], answer["structuredContent"]["kind"]), (False, "scan"))
        self.assertEqual(self.roots(server), [str(self.a.resolve())])
        self.assertEqual(call(server, "keika_scan")["result"]["isError"], False)  # the only checkout now: `root` may be left out
        for bad in ("nowhere", "lib", str(self.root / "gone"), str(self.a / "a.py")):  # a name it was not given, a relative path, a missing or a non-directory path
            refused = call(server, "keika_scan", {"root": bad})["result"]
            self.assertEqual((refused["isError"], refused["content"][0]["text"]), (True, f"`{bad}` is not a root this server was started with; `keika_repos` lists them; a plugin's server takes the absolute path of a repository"), bad)
        self.assertEqual(call(server, "keika_scan", {"root": str(self.b)})["result"]["isError"], False)
        self.assertEqual(self.roots(server), [str(self.a.resolve()), str(self.b.resolve())])
        self.assertEqual(call(server, "keika_scan", {"root": "lib"})["result"]["isError"], False)  # by the name it was given
        self.assertEqual(call(server, "keika_scan")["result"]["isError"], True)  # two checkouts: `root` is required again
        plain = Server(None)  # without the flag, an unknown absolute path stays refused, as before
        self.assertEqual(call(plain, "keika_scan", {"root": str(self.a)})["result"]["content"][0]["text"], f"`{self.a}` is not a root this server was started with; `keika_repos` lists them")

    def test_over_the_wire_the_request_follows_the_message_that_made_it(self):
        server = Server(None)
        lines = [
            json.dumps(request(0, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {"roots": {}}, "clientInfo": {"name": "t", "version": "0"}})),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": "keika-roots-1", "result": {"roots": [{"uri": self.a.as_uri()}]}}),
            json.dumps(request(1, "tools/call", {"name": "keika_repos", "arguments": {}})),
        ]
        out = io.StringIO()
        self.assertEqual(server.serve(io.StringIO("\n".join(lines) + "\n"), out), 0)
        written = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([(m.get("id"), m.get("method")) for m in written], [(0, None), ("keika-roots-1", "roots/list"), (1, None)])
        self.assertEqual(written[2]["result"]["structuredContent"]["repos"][0]["root"], str(self.a.resolve()))


class Point:
    """An entry point as `importlib.metadata` hands one out."""

    def __init__(self, name, loaded=None, error=None):
        self.name, self._loaded, self._error = name, loaded, error

    def load(self):
        if self._error:
            raise self._error
        return self._loaded


class AddedToolsTest(Repo):
    """Another installed package adds tools through the `keika.tools` entry points."""

    def adding(self, *points):
        return unittest.mock.patch.object(mcp, "entry_points", return_value=list(points))

    def test_a_package_adds_a_tool_that_knows_the_checkout_the_client_and_the_call(self):
        seen = []

        def recall(args, call):
            seen.append((args, call))
            return f"{len(args['query'])} letters\n", {"kind": "recall", "query": args["query"]}

        spec = {"name": "memory_recall", "title": "Recall", "description": "What is remembered about this project.", "properties": {"root": {"type": "string"}, "query": {"type": "string"}}, "required": ["query"], "run": recall, "annotations": {"readOnlyHint": True}}
        with self.adding(Point("memory", lambda: [spec])) as asked:
            server = Server([self.root])
        asked.assert_called_once_with(group="keika.tools")
        server.handle(request(0, "initialize", {"protocolVersion": LEGACY[0], "capabilities": {}, "clientInfo": {"name": "claude-code", "version": "2.1"}}))
        listed = server.handle(request(1, "tools/list"))["result"]["tools"]
        self.assertEqual([t["name"] for t in listed], [t.name for t in TOOLS] + ["memory_recall"])  # Keika's own first
        added = listed[-1]
        self.assertEqual((added["title"], added["inputSchema"]["required"]), ("Recall", ["query"]))
        self.assertEqual(added["inputSchema"]["properties"]["root"], mcp.ROOT)  # a checkout means what it means for Keika's own tools
        self.assertEqual(added["annotations"], {"readOnlyHint": True})
        result = server.handle(request(2, "tools/call", {"name": "memory_recall", "arguments": {"query": "cache"}, "_meta": {"progressToken": 7}}))["result"]
        self.assertEqual((result["content"][0]["text"], result["structuredContent"], result["isError"]), ("5 letters\n", {"kind": "recall", "query": "cache"}, False))
        ((args, called),) = seen
        self.assertEqual(args, {"query": "cache"})
        self.assertEqual(called, {"root": str(server.checkouts[0].root), "client": {"name": "claude-code", "version": "2.1"}, "meta": {"progressToken": 7}})
        result = call(server, "memory_recall", {"query": "x", "root": "elsewhere"})["result"]
        self.assertTrue(result["isError"])  # the same sentence as Keika's own tools for a root it does not serve
        self.assertIn("is not a root this server was started with", result["content"][0]["text"])

    def test_what_a_package_gets_wrong_stays_its_own(self):
        def mistaken(args, call):
            raise ValueError("no memory called x")

        specs = [
            {"name": "keika_scan", "description": "taken", "run": lambda a, c: ("", {})},
            {"name": "bad name!", "description": "d", "run": lambda a, c: ("", {})},
            {"name": "norun", "description": "d"},
            {"name": "mistaken", "description": "d", "run": mistaken},
            {"name": "broken", "description": "d", "run": lambda a, c: "text only"},
            {"name": "fine", "description": "d", "properties": {"n": {}}, "run": lambda a, c: ("ok\n", {"n": a.get("n"), "root": c["root"]})},
        ]
        err = io.StringIO()
        with self.adding(Point("b-pkg", lambda: specs), Point("a-gone", error=ImportError("no such module"))), contextlib.redirect_stderr(err):
            server = Server([self.root])
        self.assertEqual([t.name for t in server.tools][len(TOOLS):], ["mistaken", "broken", "fine"])
        self.assertIs(server.by_name["keika_scan"], mcp.BY_NAME["keika_scan"])  # Keika's own keep their names
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 4, lines)  # the package that would not load, the taken name, the bad name, the missing run
        self.assertTrue(lines[0].startswith("keika mcp: the tools of a-gone were left out"), lines[0])
        listed = {t["name"]: t for t in server.handle(request(1, "tools/list"))["result"]["tools"]}
        self.assertNotIn("annotations", listed["fine"])  # not declared read-only on the package's behalf
        self.assertEqual(listed["keika_scan"]["annotations"], mcp.ANNOTATIONS)
        self.assertEqual(call(server, "mistaken")["result"], {"content": [{"type": "text", "text": "no memory called x"}], "isError": True})
        self.assertEqual(call(server, "broken")["error"]["code"], mcp.INTERNAL_ERROR)  # the server stays up and says so
        self.assertEqual(call(server, "fine", {"other": 1})["error"]["code"], mcp.INVALID_PARAMS)
        self.assertEqual(call(server, "fine", {"n": [1, "a"]})["result"]["structuredContent"], {"n": [1, "a"], "root": None})  # no type given, none checked

    def test_without_a_package_the_tools_are_keikas_own(self):
        with unittest.mock.patch.object(mcp, "entry_points", side_effect=OSError("unreadable")):
            server = Server([self.root])
        self.assertEqual([t.name for t in server.tools], [t.name for t in TOOLS])


class ProcessTest(Repo):
    def test_stdout_carries_only_responses_and_eof_ends_the_server(self):
        lines = [
            json.dumps(request(1, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "not json at all",
            json.dumps(request(2, "tools/call", {"name": "keika_scan", "arguments": {}})),
            json.dumps(request("x", "server/discover", version=CURRENT)),
        ]
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.run([sys.executable, "-m", "keika", "mcp", "--root", str(self.root)], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=120, cwd=self.root, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r.get("id") for r in responses], [1, None, 2, "x"])
        self.assertEqual(responses[1]["error"]["code"], -32700)
        self.assertEqual(responses[2]["result"]["structuredContent"]["kind"], "scan")
        self.assertEqual(responses[3]["result"]["supportedVersions"][0], CURRENT)

    def test_plugin_on_the_command_line_leaves_the_plugins_directory_alone(self):
        lines = [
            json.dumps(request(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps(request(2, "tools/call", {"name": "keika_repos", "arguments": {}})),
            json.dumps(request(3, "tools/call", {"name": "keika_scan", "arguments": {"root": str(self.root)}})),
        ]
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.run([sys.executable, "-m", "keika", "mcp", "--plugin"], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=120, cwd=ROOT, env=env)  # started in the plugin's own checkout, as a host does
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r.get("id") for r in responses], [1, 2, 3])
        self.assertEqual(responses[1]["result"]["structuredContent"]["repos"], [])  # not this checkout
        self.assertEqual((responses[2]["result"]["structuredContent"]["kind"], responses[2]["result"]["structuredContent"]["meta"]["repo"]["name"]), ("scan", self.root.name))

    def test_a_missing_root_is_refused_before_serving(self):
        with self.assertRaises(SystemExit) as caught:
            main(["mcp", "--root", str(self.root / "nowhere")])
        self.assertEqual(str(caught.exception), f"keika: {self.root / 'nowhere'}: not a directory")


if __name__ == "__main__":
    unittest.main()
