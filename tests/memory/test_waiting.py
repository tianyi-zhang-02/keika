"""What waits for the person: transcripts read as the agents write them, the model asked through a stand-in for the
door (no model runs, nothing is paid for), candidates proposed, confirmed, edited and rejected, and the panel showing
them first. Every transcript here is made up."""

import json
import re
import sqlite3
import urllib.parse

from helpers import FakeDoor, Home, claude_transcript, codex_transcript, run, well_nested

from keika_memory import distill, panel, paths, places, store, waiting
from keika_memory.places import Refused

TURNS = [
    ("user", "Please make the store keep its own directory."),
    ("assistant", "Done: the store lives under KEIKA_MEMORY_HOME, never in a repository."),
    ("user", "Good. Always run the suite with KEIKA_CORE set."),
    ("assistant", "Noted; the suite passes with KEIKA_CORE pointing at the core."),
]
ANSWER = """Here is what is worth keeping:
```json
[
  {"kind": "convention", "text": "Run the suite with KEIKA_CORE set to the core's checkout.", "level": "project", "files": ["src/app.py:2-3", "src/nope.py", "../outside.py"]},
  {"kind": "preferences", "text": "The person wants each slice merged on green.", "level": "person"},
  {"kind": "rumour", "text": "Not a kind."},
  {"kind": "fact", "text": "The key is sk-abcdefghijklmnopqrstuvwx and works."},
  {"kind": "fact", "text": "The store is kept outside every repository."}
]
```"""


class Reading(Home):
    def test_a_transcript_of_claude_code(self):
        t = distill.read(claude_transcript(self.tmp / "c.jsonl", TURNS))
        self.assertEqual((t.form, t.agent, t.model, t.session, t.cwd), ("claude", "claude", "claude-test-model", "sess-claude-1", "/work/app"))
        self.assertEqual([who for _, who, _ in t.said], ["user", "assistant", "user", "assistant"])
        every = " ".join(text for _, _, text in t.said)
        self.assertNotIn("Not read", every, "tool calls, their output, thinking, reminders and side chains are left out")
        self.assertEqual(t.said[0][2], "Please make the store keep its own directory.")

    def test_a_transcript_of_codex(self):
        t = distill.read(codex_transcript(self.tmp / "x.jsonl", TURNS))
        self.assertEqual((t.form, t.agent, t.model, t.session), ("codex", "codex", "codex-test-model", "sess-codex-1"))
        self.assertEqual(len(t.said), 4)
        self.assertNotIn("Not read", " ".join(text for _, _, text in t.said))

    def test_plain_text_and_what_is_not_a_file(self):
        (self.tmp / "notes.md").write_text("We decided to keep one store.\n\nIt holds three levels.\n", encoding="utf-8")
        t = distill.read(self.tmp / "notes.md")
        self.assertEqual((t.form, t.agent, t.session, [n for n, _, _ in t.said]), ("text", None, None, [1, 3]))
        with self.assertRaisesRegex(Refused, "is not a file"):
            distill.read(self.tmp / "missing.jsonl")

    def test_the_newest_part_when_it_is_too_long(self):
        t = distill.read(claude_transcript(self.tmp / "c.jsonl", [("user", f"Turn {i}: " + "word " * 40) for i in range(30)]))
        text, span, left = distill.excerpt(t, 1, 1000)
        self.assertLessEqual(len(text), 1000 + 300)
        self.assertIn("Turn 29", text)
        self.assertNotIn("Turn 0:", text)
        self.assertEqual(span[1], t.said[-1][0])
        self.assertEqual(left, len([s for s in t.said if s[0] < span[0]]))
        self.assertGreater(left, 0)

    def test_what_the_model_answers_is_read_leniently(self):
        found = distill.items(ANSWER)
        self.assertEqual([f["kind"] for f in found], ["convention", "preference", "rumour", "fact", "fact"])
        self.assertEqual(distill.items('{"kind": "lesson", "text": "One."}\n{"kind": "fact", "text": "Two."}'), [{"kind": "lesson", "text": "One.", "level": "project", "files": []}, {"kind": "fact", "text": "Two.", "level": "project", "files": []}])
        self.assertEqual(distill.items("Nothing to keep."), [])
        self.assertEqual(distill.items("[1, 2, {\"kind\": 3}]"), [{"kind": "3", "text": "", "level": "project", "files": []}])


class Door(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.place = places.place(self.root)
        self.transcript = claude_transcript(self.tmp / "session.jsonl", TURNS)

    def door(self, **kwargs):
        door = FakeDoor(**kwargs)
        self.addCleanup(door.close)
        return door

    def test_only_the_door_on_this_machine(self):
        for url in ("https://127.0.0.1:8766", "http://192.168.1.4:8766", "http://example.com", "http://user:pw@127.0.0.1:8766", "http://127.0.0.1:8766?x=1"):
            with self.subTest(url=url), self.assertRaisesRegex(Refused, "only the door on this machine"):
                distill.address(url)
        self.assertEqual(distill.address("http://127.0.0.1:9/v1/"), "http://127.0.0.1:9")

    def test_nothing_is_asked_unless_the_door_serves_the_model_here(self):
        for kwargs, said in (({"pin": "outside/big-model"}, "pinned to outside/big-model"), ({"serving": None}, "serves no model here"), ({"kind": "other"}, "is not the door")):
            door = self.door(**kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(Refused, said):
                distill.distill(self.transcript, self.place, door=door.url, again=True)
            self.assertEqual(door.asked, [], "no chat request was sent")
        door = self.door()
        door.close()
        with self.assertRaisesRegex(Refused, "does not answer"):
            distill.distill(self.transcript, self.place, door=door.url)
        self.assertFalse(paths.database().exists(), "a refused reading writes nothing")
        door = self.door(pin="here", answer="[]")
        self.assertEqual(distill.distill(self.transcript, self.place, door=door.url)["proposed"], [])

    def test_the_call_the_door_gets(self):
        door = self.door(answer="[]")
        distill.distill(self.transcript, self.place, door=door.url)
        [asked] = door.asked
        body, headers = asked["body"], asked["headers"]
        self.assertEqual((asked["path"], body["model"], body["temperature"], body["chat_template_kwargs"]), ("/v1/chat/completions", "here", 0, {"enable_thinking": False}))
        self.assertNotIn("/", body["model"], "a model of a source is named SOURCE/MODEL; this names the one served here")
        self.assertEqual(urllib.parse.unquote(headers["keika-project"]), str(self.root))
        self.assertEqual(headers["keika-session"], "sess-claude-1")
        self.assertNotIn("origin", headers)
        self.assertNotIn("authorization", headers)
        said = body["messages"][1]["content"]
        self.assertIn("Always run the suite with KEIKA_CORE set.", said)
        self.assertNotIn("Not read", said)


class WhatIsLeftOut(Home):
    def test_repeats_questions_and_turns_copied_whole(self):
        root = self.repo("app")
        long_turn = "The agent explained at length that the cache is rebuilt from scratch whenever the schema version changes, which takes a while on a large project."
        transcript = claude_transcript(self.tmp / "s.jsonl", [("user", "Why is it slow?"), ("assistant", long_turn)])
        answer = json.dumps([
            {"kind": "lesson", "text": "The cache is rebuilt when its schema changes."},
            {"kind": "lesson", "text": "The cache is rebuilt when its schema changes."},
            {"kind": "lesson", "text": "the cache is rebuilt when its schema changes"},
            {"kind": "fact", "text": "Why is it slow?"},
            {"kind": "fact", "text": long_turn},
        ])
        door = FakeDoor(answer=answer)
        self.addCleanup(door.close)
        done = distill.distill(transcript, places.place(root), door=door.url)
        self.assertEqual(([c["text"] for c in done["proposed"]], done["repeated"]), (["The cache is rebuilt when its schema changes."], 2))
        self.assertEqual([r["why"] for r in done["refused"]], ["a question is not something to remember", "a whole turn of the session copied, not drawn from it"])
        self.assertEqual(done["drafted_by"], "fake-coder-0.5b", "the door's name for what it serves, not the name the runtime echoes")


class Waiting(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.other = self.repo("other")
        self.place = places.place(self.root)
        self.transcript = claude_transcript(self.tmp / "session.jsonl", TURNS)
        self.door = FakeDoor(answer=ANSWER)
        self.addCleanup(self.door.close)
        store.add(self.place, "project", "fact", "The store is kept outside every repository!")

    def distill(self, **kwargs):
        return distill.distill(self.transcript, self.place, door=self.door.url, **kwargs)

    def test_proposed_with_where_each_came_from_and_nothing_written(self):
        done = self.distill()
        self.assertEqual([c["kind"] for c in done["proposed"]], ["convention", "preference"])
        self.assertEqual((done["known"], done["rejected"], len(done["refused"])), (1, 0, 2))
        self.assertIn("looks like it holds a key", " ".join(r["why"] for r in done["refused"]))
        self.assertNotIn("sk-abc", json.dumps(done), "a candidate that looks like a key is not kept, nor said back")
        first, second = done["proposed"]
        self.assertEqual([f["path"] for f in first["files"]], ["src/app.py"], "files the model named that are not there are left out")
        self.assertEqual((first["files"][0]["start"], first["files"][0]["end"]), (2, 3))
        self.assertEqual((first["level"], second["level"]), ("project", "person"))
        f = first["from"]
        self.assertEqual((f["agent"], f["model"], f["session"], f["thing"]), ("claude", "claude-test-model", "sess-claude-1", str(self.transcript.resolve())))
        self.assertEqual(f["span"], [2, 6], "from the person's first message to the agent's last text")
        self.assertTrue(f["version"].startswith("sha256:"))
        self.assertEqual(first["drafted"], {"model": "fake-coder-0.5b", "through": self.door.url + "/v1"})
        self.assertEqual(len(store.entries(self.place)), 1, "nothing is written to memory by proposing")
        store.switch(self.place, "learn")
        self.assertEqual([e["text"] for e in store.recall(self.place)], ["The store is kept outside every repository!"], "a candidate is never given to an agent")
        self.assertEqual([c["id"] for c in waiting.waiting(self.place)], [first["id"], second["id"]])
        self.assertEqual([(w["op"], w["entry"]) for w in store.audit(self.place) if w["op"] == "propose"], [("propose", second["id"]), ("propose", first["id"])])

    def test_a_reading_goes_on_from_where_the_last_stopped(self):
        self.distill()
        done = self.distill()
        self.assertEqual((done["span"], done["nothing"], len(self.door.asked)), (None, "nothing new was said since the last reading", 1))
        with self.transcript.open("a", encoding="utf-8") as more:
            more.write(json.dumps({"type": "user", "sessionId": "sess-claude-1", "message": {"role": "user", "content": "One more thing: commits end with the attribution line."}}) + "\n")
        done = self.distill()
        self.assertEqual(done["span"], [9, 9])
        self.assertIn("One more thing", self.door.asked[-1]["body"]["messages"][1]["content"])
        self.assertNotIn("Please make the store", self.door.asked[-1]["body"]["messages"][1]["content"])
        self.assertEqual((done["proposed"], done["known"]), ([], 3), "what waits already, or is an entry, is not proposed again")
        done = self.distill(again=True)
        self.assertEqual(done["span"][0], 2)
        self.transcript.write_text(self.transcript.read_text(encoding="utf-8").replace("Please make", "Please, make"), encoding="utf-8")
        self.assertEqual(self.distill()["span"][0], 2, "a transcript changed before where the reading stopped is read again from the start")

    def test_confirmed_as_it_is_with_its_source(self):
        first, _ = self.distill()["proposed"]
        e = waiting.confirm(first["id"][:5])
        src = e["source"]
        self.assertEqual((e["text"], e["kind"], e["level"], e["candidate"]), (first["text"], "convention", "project", first["id"]))
        self.assertEqual((src["agent"], src["model"], src["session"], src["via"]), ("claude", "claude-test-model", "sess-claude-1", "transcript"))
        self.assertEqual((src["files"][0]["path"], src["commit"] is not None, e["state"]), ("src/app.py", True, "holds"))
        self.assertEqual((src["from"]["span"], src["from"]["drafted"]["model"], src["from"]["edited"]), ([2, 6], "fake-coder-0.5b", False))
        self.assertEqual(waiting.candidate(first["id"])["state"], "confirmed")
        self.assertIsNone(waiting.candidate(first["id"])["text"], "the entry holds what it says now")
        with self.assertRaisesRegex(Refused, "was confirmed already: it is the entry"):
            waiting.confirm(first["id"])
        store.switch(self.place, "use")
        self.assertIn(e["id"], [r["id"] for r in store.recall(self.place)])
        self.assertEqual([w["op"] for w in store.audit(self.place)][:1], ["switch"])
        self.assertIn(("confirm", e["id"], f"candidate {first['id']}"), [(w["op"], w["entry"], w["note"]) for w in store.audit(self.place)])

    def test_confirmed_as_edited(self):
        first, second = self.distill()["proposed"]
        e = waiting.confirm(second["id"], "Merge each slice once both checks are green.", "convention", "project")
        self.assertEqual((e["text"], e["kind"], e["level"], e["project"], e["source"]["from"]["edited"]), ("Merge each slice once both checks are green.", "convention", "project", str(self.root), True))
        with self.assertRaisesRegex(Refused, "in no module"):
            waiting.confirm(first["id"], level="module")
        with self.assertRaisesRegex(Refused, "at most 2000"):
            waiting.confirm(first["id"], "x" * 2001)
        self.assertEqual(waiting.candidate(first["id"])["state"], "waiting", "a refused confirmation leaves it waiting")

    def test_rejected_is_not_kept_and_not_proposed_again(self):
        first, second = self.distill()["proposed"]
        done = waiting.reject(first["id"])
        self.assertEqual((done["state"], done["text"]), ("rejected", None))
        waiting.reject(second["id"])
        again = self.distill(again=True)
        self.assertEqual((again["proposed"], again["known"], again["rejected"]), ([], 1, 2))
        elsewhere = distill.distill(self.transcript, places.place(self.other), door=self.door.url, again=True)
        self.assertEqual([c["kind"] for c in elsewhere["proposed"]], ["convention", "fact"], "the person's rejected for every project; a project's only for it")
        for file in (paths.database(), paths.database().with_name("memory.db-wal")):
            if file.exists():
                self.assertNotIn(b"The person wants each slice merged on green", file.read_bytes(), f"{file.name} keeps nothing of a rejected candidate")
        self.assertEqual([w["op"] for w in store.audit(self.place)][:2], ["reject", "reject"])

    def test_forgetting_what_was_confirmed_leaves_nothing_and_it_is_not_proposed_again(self):
        first, _ = self.distill()["proposed"]
        e = waiting.confirm(first["id"])
        store.forget(e["id"])
        for file in (paths.database(), paths.database().with_name("memory.db-wal")):
            if file.exists():
                self.assertNotIn(b"Run the suite with KEIKA_CORE set to the core", file.read_bytes())
        again = self.distill(again=True)
        self.assertEqual((again["proposed"], again["known"]), ([], 3), "forgotten stays forgotten")


class Upgrade(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.place = places.place(self.root)

    def test_a_store_of_the_first_version_is_brought_up(self):
        self.home.mkdir(parents=True)
        db = sqlite3.connect(paths.database())
        db.execute("CREATE TABLE entry (id TEXT PRIMARY KEY, level TEXT NOT NULL, project TEXT, module TEXT, kind TEXT NOT NULL, text TEXT NOT NULL, agent TEXT NOT NULL, model TEXT, session TEXT, via TEXT NOT NULL, origin TEXT, checkout TEXT, at_commit TEXT, files TEXT NOT NULL, written REAL NOT NULL, replaces TEXT, replaced_by TEXT)")
        db.execute("INSERT INTO entry VALUES ('0a1b2c3d', 'person', NULL, NULL, 'preference', 'Kept from before.', 'person', NULL, NULL, 'command', ?, ?, NULL, '[]', 1.0, NULL, NULL)", (str(self.root), str(self.root)))
        db.execute("PRAGMA user_version=1")
        db.commit()
        db.close()
        self.assertEqual([e["text"] for e in store.entries(self.place)], ["Kept from before."])
        door = FakeDoor(answer=ANSWER)
        self.addCleanup(door.close)
        distill.distill(claude_transcript(self.tmp / "s.jsonl", TURNS), self.place, door=door.url)
        self.assertEqual(len(waiting.waiting(self.place)), 3)
        e = waiting.confirm(waiting.waiting(self.place)[0]["id"])
        self.assertEqual(store.entry(e["id"])["candidate"], waiting.candidate(e["candidate"])["id"])



class CommandAndPanel(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.projects([(self.root, "web")])
        self.place = places.place(self.root)
        self.transcript = codex_transcript(self.tmp / "rollout.jsonl", TURNS)
        self.door = FakeDoor(answer=ANSWER)
        self.addCleanup(self.door.close)

    def test_the_command(self):
        code, out, err = run("memory", "distill", str(self.transcript), "--project", str(self.root), "--door", self.door.url)
        self.assertEqual(code, 0, err)
        self.assertIn("Read lines 4-10 of rollout.jsonl, codex's session sess-codex-1; fake-coder-0.5b answered through the door.", out)
        self.assertIn("Proposed 3 candidates, waiting for you:", out)
        self.assertIn("Left out: 2 not an entry", out)
        code, out, _ = run("memory", "waiting", "--project", str(self.root), "--format", "json")
        found = json.loads(out)["waiting"]
        self.assertEqual(len(found), 3)
        code, out, _ = run("memory", "waiting", "--project", str(self.root))
        self.assertIn("from codex's session sess-codex-1, lines 4-10 of rollout.jsonl; drafted by fake-coder-0.5b", out)
        code, out, err = run("memory", "confirm", found[0]["id"])
        self.assertEqual(code, 0, err)
        self.assertIn("through a transcript, confirmed by you", out)
        self.assertIn("from      codex's session sess-codex-1, lines 4-10 of rollout.jsonl; drafted by fake-coder-0.5b", out)
        code, out, err = run("memory", "confirm", found[1]["id"], "Edited by the person.", "--level", "module")
        self.assertEqual(code, 0, err)
        self.assertIn("and edited by you", out)
        code, out, err = run("memory", "reject", found[2]["id"])
        self.assertEqual((code, out), (0, f"Rejected {found[2]['id']}: not written, and not proposed again. What it said is not kept.\n"))
        code, _, err = run("memory", "reject", found[2]["id"])
        self.assertEqual(code, 2)
        self.assertIn("was rejected already", err)
        code, out, _ = run("memory", "audit", "--project", str(self.root))
        self.assertEqual([line.split()[2] for line in out.strip().splitlines()], ["reject", "confirm", "confirm", "propose", "propose", "propose"])
        code, _, err = run("memory", "distill", str(self.transcript), "--door", "http://10.0.0.2:8766")
        self.assertEqual(code, 2)
        self.assertIn("only the door on this machine", err)

    def test_the_panel_shows_what_waits_first(self):
        self.assertFalse(panel.shown(panel.data(self.root, {})))
        distill.distill(self.transcript, self.place, door=self.door.url)
        doc = panel.data(self.root, {})
        self.assertTrue(panel.shown(doc), "what waits shows the panel, off as memory is")
        html = panel.section(doc)
        self.assertTrue(well_nested(html))
        self.assertLess(html.index("Waiting for you"), html.index('name="mem-tab"'), "first, before the entries")
        self.assertEqual(html.count('class="mem-e mem-c"'), 3)
        self.assertIn("from codex&#x27;s session sess-codex-1, lines 4-10 of rollout.jsonl", html)
        self.assertIn("drafted by fake-coder-0.5b", html)
        self.assertEqual(set(re.findall(r'action="(/memory/(?:confirm|reject))"', html)), {"/memory/confirm", "/memory/reject"})
        self.assertIn("Confirm as edited", html)
        first, second, third = (c["id"] for c in doc["candidates"])
        post = panel.routes[("POST", "/memory/confirm")]
        code, _, back = post({"content-type": "application/x-www-form-urlencoded", ":root": str(self.root)}, urllib.parse.urlencode({"id": first, "back": "/#memory"}).encode())
        self.assertEqual((code, back), (303, "/#memory"))
        code, kind, text = post({"content-type": "application/json", ":root": str(self.root)}, json.dumps({"id": second, "text": "Edited on the page.", "kind": "lesson", "level": "person"}).encode())
        self.assertEqual((code, json.loads(text)["text"], json.loads(text)["level"]), (200, "Edited on the page.", "person"))
        code, _, _ = panel.routes[("POST", "/memory/reject")]({"content-type": "application/x-www-form-urlencoded", ":root": str(self.root)}, urllib.parse.urlencode({"id": third, "back": "/#memory"}).encode())
        self.assertEqual(code, 303)
        self.assertEqual(panel.routes[("POST", "/memory/reject")]({"content-type": "application/json", ":root": str(self.root)}, json.dumps({"id": third}).encode())[0], 409)
        doc = panel.data(self.root, {})
        self.assertEqual((doc["candidates"], doc["rejected"]), ([], 1))
        html = panel.section(doc)
        self.assertNotIn("Waiting for you", html)
        self.assertIn("through a transcript, confirmed by you", html)
        self.assertIn("edited by you", html)
        self.assertEqual([(w["op"], w["via"]) for w in store.audit(self.place)][:3], [("reject", "panel"), ("confirm", "panel"), ("confirm", "panel")])


if __name__ == "__main__":
    import unittest

    unittest.main()
