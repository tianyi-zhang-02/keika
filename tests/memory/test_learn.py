"""Learning through the hooks: the listener's object faked as `keika hook` hands it over (so the suite does not need a
keika that sends the transcript), the reading done in this process against a stand-in for the door, and once in a
process of its own, as the listener starts it. Every transcript here is made up."""

import contextlib
import io
import json
import os
import time
from pathlib import Path
from unittest import mock

from helpers import FakeDoor, Home, claude_transcript

from keika_memory import learn, panel, paths, places, report, store, waiting

TURNS = [
    ("user", "The importer dropped rows again when a file ended without a newline. Please find out why and fix it so it cannot happen again."),
    ("assistant", "The reader split on newlines and lost the last row when the file had no trailing newline. I changed it to read the last row as well, and added a test with such a file. All tests pass."),
    ("user", "Thank you. In this project every fix comes with a test that fails before it; please keep doing that, and keep the tests in tests/ beside the code they check."),
    ("assistant", "Understood: a failing test first, in tests/, for every fix."),
]
ANSWER = json.dumps([
    {"kind": "convention", "text": "Every fix comes with a test that fails before it.", "level": "project"},
    {"kind": "lesson", "text": "A file without a trailing newline lost its last row; read the last row too.", "level": "project"},
])


def event(**given):
    """What `keika hook` hands a listener, with the transcript (keika#62)."""
    return {"host": "claude", "kind": "stop", "session": "hook-session-1", "cwd": None, "root": None, "files": [], "transcript": None, "at": 1_800_000_000.0, **given}


class Heard(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.place = places.place(self.root)
        self.transcript = claude_transcript(self.tmp / "s.jsonl", TURNS, session="what-the-file-says")

    def heard(self, one):
        out = io.StringIO()
        with mock.patch.object(learn, "_start") as start, contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            learn.heard(one)
        self.assertEqual(out.getvalue(), "", "a listener prints nothing: what the hook prints is the host's")
        return [c.args[0] for c in start.call_args_list]

    def test_only_a_stop_or_a_compaction_with_a_transcript_in_a_project_set_to_learn(self):
        ok = event(root=str(self.root), transcript=str(self.transcript))
        self.assertEqual(self.heard(ok), [], "off: nothing")
        store.switch(self.place, "use")
        self.assertEqual(self.heard(ok), [], "use: nothing")
        store.switch(self.place, "learn")
        for one in (event(root=str(self.root), transcript=str(self.transcript), kind=k) for k in ("edit", "invocation", None)):
            self.assertEqual(self.heard(one), [])
        self.assertEqual(self.heard(event(root=str(self.root))), [], "no transcript: nothing")
        [job] = self.heard(ok)
        self.assertEqual((job["host"], job["kind"], job["session"], job["transcript"], job["where"]), ("claude", "stop", "hook-session-1", str(self.transcript), str(self.root)))
        [job] = self.heard(event(cwd=str(self.root), transcript=str(self.transcript), kind="compact", host="Bad Host!", session="x" * 500))
        self.assertEqual((job["kind"], job["host"], job["session"]), ("compact", "agent", None))

    def test_nothing_it_is_handed_makes_it_fail(self):
        store.switch(self.place, "learn")
        for one in (None, [], {}, event(root=5, transcript=str(self.transcript)), event(root=str(self.tmp / "gone"), transcript="x"), event(root=str(self.root), transcript=["x"])):
            with self.subTest(one=one):
                self.assertEqual(self.heard(one), [])
        (self.desk).mkdir(parents=True, exist_ok=True)
        (self.desk / "projects.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.heard(event(root=str(self.root), transcript=str(self.transcript))), [], "an engine's list it cannot read: nothing, silently")


class Reading(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.place = places.place(self.root)
        self.transcript = claude_transcript(self.tmp / "s.jsonl", TURNS, session="what-the-file-says")
        self.door = FakeDoor(answer=ANSWER)
        self.addCleanup(self.door.close)
        store.switch(self.place, "learn")

    def job(self, **given):
        return {"host": "codex", "kind": "stop", "session": "hook-session-9", "transcript": str(self.transcript), "where": str(self.root), "at": 1.0, **given}

    def test_what_the_hook_names_is_the_source(self):
        doc = learn.learn(self.job(), door=self.door.url)
        self.assertEqual([c["kind"] for c in doc["proposed"]], ["convention", "lesson"])
        c = doc["proposed"][0]
        self.assertEqual((c["via"], c["from"]["agent"], c["from"]["session"]), ("hook", "codex", "hook-session-9"), "the hook's host and session, not what the transcript says of itself")
        self.assertEqual(self.door.asked[0]["headers"]["keika-session"], "hook-session-9")
        self.assertEqual([(w["op"], w["who"], w["via"]) for w in store.audit(self.place)][:2], [("propose", "codex", "hook"), ("propose", "codex", "hook")])
        self.assertEqual(store.entries(self.place), [], "nothing is written to memory: it waits for the person")
        e = waiting.confirm(c["id"])
        self.assertEqual((e["source"]["agent"], e["source"]["session"], e["source"]["via"]), ("codex", "hook-session-9", "transcript"))
        heard = learn.last(self.place.project)
        self.assertEqual((heard["host"], heard["proposed"], heard["transcript"], heard["outcome"]), ("codex", 2, "s.jsonl", "lines 2-6 read; 2 proposed, drafted by fake-coder-0.5b"))
        self.assertNotIn("importer", learn.log_file().read_text(encoding="utf-8"), "the log keeps nothing of what was said")
        status = report.status(self.place)
        self.assertEqual(status["learning"]["proposed"], 2)
        self.assertIn("The last session heard: ", report.status_text(status))
        self.assertIn("codex&#x27;s session hook-session-9 at its stop: lines 2-6 read", panel.section(panel.data(self.root, {})))

    def test_a_stop_with_little_new_is_left_to_add_up_and_a_compaction_reads_it(self):
        learn.learn(self.job(), door=self.door.url)
        with self.transcript.open("a", encoding="utf-8") as more:
            more.write(json.dumps({"type": "user", "sessionId": "x", "message": {"role": "user", "content": "Short."}}) + "\n")
        doc = learn.learn(self.job(), door=self.door.url)
        self.assertEqual((doc["nothing"], len(self.door.asked)), ("less than 400 characters were said since the last reading", 1))
        doc = learn.learn(self.job(kind="compact"), door=self.door.url)
        self.assertEqual((doc["span"], len(self.door.asked)), ([9, 9], 2))
        self.assertEqual(learn.learn(self.job(kind="compact"), door=self.door.url)["nothing"], "nothing new was said since the last reading")

    def test_what_is_not_read(self):
        (self.tmp / "notes.txt").write_text("A plain file. " * 60, encoding="utf-8")
        for job, said in (
            (self.job(transcript=str(self.tmp / "notes.txt")), "nothing asked: a transcript memory does not read (text)"),
            (self.job(transcript=str(self.tmp / "gone.jsonl")), "is not a file"),
        ):
            with self.subTest(job=job["transcript"]):
                learn.learn(job, door=self.door.url)
                self.assertIn(said, learn.last()["outcome"])
        store.switch(self.place, "use")
        self.assertEqual(learn.learn(self.job(), door=self.door.url)["outcome"], "off")
        self.assertEqual(learn.last()["outcome"], "not read: memory is use in this project")
        self.assertEqual(self.door.asked, [], "no call was made for any of them")
        store.switch(self.place, "learn")
        closed = FakeDoor()
        closed.close()
        learn.learn(self.job(), door=closed.url)
        self.assertIn("not read: the door at", learn.last()["outcome"])
        self.assertEqual(waiting.waiting(self.place), [])

    def test_one_reading_of_a_transcript_at_a_time(self):
        with learn._alone(str(self.transcript)) as free:
            self.assertTrue(free)
            self.assertEqual(learn.learn(self.job(), door=self.door.url)["outcome"], "busy")
        self.assertEqual(self.door.asked, [])
        self.assertEqual(len(learn.learn(self.job(), door=self.door.url)["proposed"]), 2)

    def test_the_log_keeps_the_last_lines(self):
        for i in range(2 * learn.KEEP + 1):
            learn.note({"host": "claude", "kind": "stop", "project": "p"}, f"outcome {i}")
        lines = learn.log_file().read_text(encoding="utf-8").splitlines()
        self.assertEqual((len(lines), json.loads(lines[-1])["outcome"]), (learn.KEEP, f"outcome {2 * learn.KEEP}"))


class AProcessOfItsOwn(Home):
    def test_the_listener_starts_the_reading_and_returns(self):
        root = self.repo("app")
        place = places.place(root)
        store.switch(place, "learn")
        transcript = claude_transcript(self.tmp / "s.jsonl", TURNS)
        door = FakeDoor(answer=ANSWER)
        self.addCleanup(door.close)
        import keika

        path = os.pathsep.join([str(Path(keika.__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", "")])
        with mock.patch.dict(os.environ, {"KEIKA_DOOR": door.url, "PYTHONPATH": path}):
            clock = time.monotonic()
            learn.heard(event(root=str(root), transcript=str(transcript)))
            self.assertLess(time.monotonic() - clock, 5, "the hook is not kept waiting for the model")
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and not learn.last():
                time.sleep(0.2)
        for started in learn.STARTED:
            started.wait(timeout=60)
        learn.STARTED.clear()
        heard = learn.last()
        self.assertIsNotNone(heard, "the reading's process wrote its line")
        self.assertEqual((heard["host"], heard["session"], heard["proposed"]), ("claude", "hook-session-1", 2))
        self.assertEqual(len(waiting.waiting(place)), 2)
        self.assertTrue(paths.database().exists())


if __name__ == "__main__":
    import unittest

    unittest.main()
