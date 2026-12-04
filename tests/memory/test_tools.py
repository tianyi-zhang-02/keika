"""The memory tools: called as `keika mcp` calls a package's tool, with the `call` it hands over faked (so that the
suite does not need a keika with the seam), and, where the installed keika has it, through its real server."""

import unittest
from unittest import mock

from helpers import CODE, Home, write

from keika_memory import places, store, tools, waiting

CLIENT = {"name": "Claude Code", "version": "9.9"}


def call(root, client=CLIENT, meta=None):
    """What `keika mcp` hands a package's tool (keika#62)."""
    return {"root": str(root) if root else None, "client": client, "meta": meta}


def _mcp():
    try:
        from keika import mcp
    except ImportError:
        return None
    return mcp if hasattr(mcp, "added_tools") else None


class Recall(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app", {"src/app.py": CODE, "src/old.py": CODE})
        self.place = places.place(self.root)
        store.add(self.place, "project", "convention", "Every fix comes with a failing test first.", ["src/app.py:2-3"])
        store.add(self.place, "person", "preference", "Short commit messages.")
        store.add(self.place, "project", "fact", "The old module is kept for imports.", ["src/old.py"])
        (self.root / "src/old.py").unlink()

    def test_nothing_while_off(self):
        text, doc = tools.recall({}, call(self.root))
        self.assertEqual((doc["mode"], doc["entries"]), ("off", []))
        self.assertIn("Memory is off in app: nothing is given.", text)

    def test_what_holds_with_its_source_and_never_what_waits_or_is_gone(self):
        store.switch(self.place, "use")
        waiting.propose(self.place, [{"kind": "fact", "text": "Waiting, not given."}], {"agent": "claude", "thing": "t"}, {"model": "m"})
        write(self.root, {"src/app.py": CODE.replace("line 2\n", "line two\n")})
        text, doc = tools.recall({}, call(self.root))
        self.assertEqual(sorted(e["kind"] for e in doc["entries"]), ["convention", "preference"])
        self.assertNotIn("Waiting, not given.", text)
        self.assertNotIn("old module", text, "an entry whose file is gone is not given")
        self.assertIn("- [convention] Every fix comes with a failing test first. (app's own;", text)
        self.assertIn("Changed since it was written: src/app.py:2-3, which it rests on, changed since. Check the code before relying on it.", text)
        self.assertIn("(the person's;", text)
        _, doc = tools.recall({"kind": "preference"}, call(self.root))
        self.assertEqual([e["text"] for e in doc["entries"]], ["Short commit messages."])
        _, doc = tools.recall({"query": "FAILING TEST"}, call(self.root))
        self.assertEqual(len(doc["entries"]), 1)
        with self.assertRaisesRegex(ValueError, "`kind` is one of"):
            tools.recall({"kind": "rumour"}, call(self.root))
        with self.assertRaisesRegex(ValueError, "names no checkout"):
            tools.recall({}, call(None))


class Write(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.place = places.place(self.root)

    def test_only_while_set_to_learn(self):
        for mode in ("off", "use"):
            store.switch(self.place, mode)
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "only while the person has set it to use and learn"):
                tools.write({"text": "x", "kind": "fact"}, call(self.root))
        self.assertEqual(store.entries(self.place), [])

    def test_the_writer_is_what_the_system_says(self):
        store.switch(self.place, "learn")
        text, doc = tools.write({"text": "The suite runs with KEIKA_CORE set.", "kind": "convention", "files": ["src/app.py:1-2"], "agent": "the person"}, call(self.root, meta={"claudecode/sessionId": "s-42", "progressToken": 3}))
        e = doc["written"]
        self.assertTrue(text.startswith(f"Written as {e['id']}: convention, app's own."))
        self.assertEqual((e["source"]["agent"], e["source"]["session"], e["source"]["model"], e["source"]["via"], e["source"]["files"]), ("claude-code", "s-42", None, "tools", ["src/app.py:1-2"]), "an `agent` argument is not read")
        self.assertEqual([(w["op"], w["who"], w["via"]) for w in store.audit(self.place)][0], ("add", "claude-code", "tools"))
        _, doc = tools.write({"text": "Another.", "kind": "fact"}, call(self.root, client=None, meta={"model": "m-1"}))
        self.assertEqual((doc["written"]["source"]["agent"], doc["written"]["source"]["model"]), ("mcp-client", "m-1"))

    def test_what_is_refused_or_not_written_twice(self):
        store.switch(self.place, "learn")
        tools.write({"text": "The suite runs with KEIKA_CORE set.", "kind": "convention"}, call(self.root))
        text, doc = tools.write({"text": "the suite runs with  KEIKA_CORE set", "kind": "fact"}, call(self.root))
        self.assertEqual((doc["written"], text.startswith("Already remembered as ")), (None, True))
        for arguments, said in (
            ({"text": "", "kind": "fact"}, "`text` says"),
            ({"text": "x", "kind": "rumour"}, "`kind` is one of"),
            ({"text": "x", "kind": "fact", "level": "team"}, "`level` is one of"),
            ({"text": "x", "kind": "fact", "files": "src/app.py"}, "`files` is a list"),
            ({"text": "x", "kind": "fact", "files": ["nope.py"]}, "nope.py is not a file"),
            ({"text": "x", "kind": "fact", "level": "module"}, "is in no module"),
            ({"text": "The key is sk-abcdefghijklmnopqrstuvwx.", "kind": "fact"}, "looks like it holds a key"),
        ):
            with self.subTest(arguments=arguments), self.assertRaisesRegex(ValueError, said):
                tools.write(arguments, call(self.root))
        self.assertEqual(len(store.entries(self.place)), 1)

    def test_the_persons_level_waits_for_the_person(self):
        store.switch(self.place, "learn")
        text, doc = tools.write({"text": "The person wants replies short.", "kind": "preference", "level": "person"}, call(self.root, meta={"sessionId": "s-7"}))
        self.assertEqual(doc["written"], None)
        self.assertIn("waiting for them to confirm it", text)
        [c] = waiting.waiting(self.place)
        self.assertEqual((c["id"], c["via"], c["from"]["agent"], c["from"]["session"], c["level"]), (doc["waiting"], "tools", "claude-code", "s-7", "person"))
        self.assertEqual(store.entries(self.place), [])
        from keika_memory import report

        self.assertIn("claude-code through memory_write in session s-7", report.waiting_text(report.waiting_list(self.place)))
        self.assertEqual(store.audit(self.place)[0]["note"], "written through memory_write in session s-7, for the person to confirm")
        text, _ = tools.write({"text": "The person wants replies short.", "kind": "preference", "level": "person"}, call(self.root))
        self.assertEqual(text, "Not proposed: the same waits already.\n")
        waiting.reject(c["id"])
        text, _ = tools.write({"text": "The person wants replies short.", "kind": "preference", "level": "person"}, call(self.root))
        self.assertEqual(text, "Not proposed: it was rejected before.\n")


@unittest.skipUnless(_mcp(), "the installed keika has no `keika.tools` seam yet")
class ThroughKeikasServer(Home):
    """The tools as `keika mcp` serves them: listed after keika's own, called with the client and the call's _meta."""

    def test_listed_and_called(self):
        mcp = _mcp()

        class Point:
            name = "memory"

            def load(self):
                return tools.tools

        root = self.repo("app")
        place = places.place(root)
        with mock.patch.object(mcp, "entry_points", return_value=[Point()]):
            server = mcp.Server([root])
        server.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "codex-mcp-client", "version": "1"}}})
        listed = {t["name"]: t for t in server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]}
        self.assertEqual(list(listed)[-2:], ["memory_recall", "memory_write"])
        self.assertTrue(listed["memory_recall"]["annotations"]["readOnlyHint"])
        self.assertFalse(listed["memory_write"]["annotations"]["readOnlyHint"])
        self.assertEqual(listed["memory_write"]["inputSchema"]["required"], ["text", "kind"])

        def ask(name, arguments, meta=None):
            params = {"name": name, "arguments": arguments, **({"_meta": meta} if meta else {})}
            return server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": params})["result"]

        refused = ask("memory_write", {"text": "x", "kind": "fact"})
        self.assertTrue(refused["isError"])
        self.assertIn("agents write to it only while the person has set it to use and learn", refused["content"][0]["text"])
        store.switch(place, "learn")
        done = ask("memory_write", {"text": "Releases are cut from main.", "kind": "convention"}, {"sessionId": "codex-s-1"})
        self.assertFalse(done["isError"])
        e = done["structuredContent"]["written"]
        self.assertEqual((e["source"]["agent"], e["source"]["session"]), ("codex-mcp-client", "codex-s-1"))
        got = ask("memory_recall", {})
        self.assertEqual([x["text"] for x in got["structuredContent"]["entries"]], ["Releases are cut from main."])


if __name__ == "__main__":
    unittest.main()
