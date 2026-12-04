import json

from helpers import CODE, Home, git, write

from keika_memory import paths, places, store
from keika_memory.places import Refused


class Writing(Home):
    def test_an_entry_carries_its_source(self):
        root = self.repo("app")
        head = git(root, "rev-parse", "HEAD").strip()
        place = places.place(root)
        e = store.add(place, "project", "decision", "  The parser is hand-written: the grammar has no generator here.  ", ["src/app.py:3-5", "src/app.py"])
        self.assertEqual(e["text"], "The parser is hand-written: the grammar has no generator here.")
        src = e["source"]
        self.assertEqual((src["agent"], src["model"], src["session"], src["via"]), ("person", None, None, "command"))
        self.assertEqual((src["project"], src["checkout"], src["commit"]), (str(root), str(root), head))
        self.assertEqual([(f["path"], f["start"], f["end"]) for f in src["files"]], [("src/app.py", 3, 5), ("src/app.py", None, None)])
        self.assertEqual((e["level"], e["project"], e["module"], e["state"]), ("project", str(root), None, "holds"))
        writes = store.audit()
        self.assertEqual([(w["op"], w["entry"], w["level"], w["place"], w["kind"], w["who"], w["via"]) for w in writes], [("add", e["id"], "project", str(root), "decision", "person", "command")])

    def test_what_is_refused(self):
        root = self.repo("app")
        place = places.place(root)
        for args, said in (
            (("project", "fact", ""), "empty"),
            (("project", "fact", "x" * (store.TEXT + 1)), "at most"),
            (("project", "fact", "a\x00b"), "control character"),
            (("project", "rumour", "x"), "kind is one of"),
            (("team", "fact", "x"), "level is one of"),
            (("module", "fact", "x"), "in no module"),
        ):
            with self.subTest(args=args), self.assertRaisesRegex(Refused, said):
                store.add(place, *args)
        for spec, said in (("../outside.py", "outside"), ("src", "not a file"), ("src/app.py:0-3", "not a range"), ("src/app.py:25-31", "not a range"), ("src/app.py:9-3", "not a range")):
            with self.subTest(spec=spec), self.assertRaisesRegex(Refused, said):
                store.add(place, "project", "fact", "x", [spec])
        with self.assertRaisesRegex(Refused, "no model and no session"):
            store.add(place, "project", "fact", "x", model="m")
        self.assertFalse(paths.database().exists(), "nothing refused made the store")

    def test_reading_makes_no_store(self):
        root = self.repo("app")
        self.assertEqual(store.entries(places.place(root)), [])
        self.assertEqual(store.audit(), [])
        self.assertEqual(store.totals()["entries"], 0)
        with self.assertRaisesRegex(Refused, "no entry yet"):
            store.entry("abcd1234")
        self.assertFalse(paths.home().exists())

    def test_an_id_or_its_start(self):
        root = self.repo("app")
        e = store.add(places.place(root), "project", "fact", "One.")
        self.assertEqual(store.entry(e["id"][:4])["id"], e["id"])
        self.assertEqual(store.entry(e["id"].upper())["id"], e["id"])
        with self.assertRaisesRegex(Refused, "no entry is"):
            store.entry("zz")
        with self.assertRaisesRegex(Refused, "no entry is"):
            store.entry(e["id"][:3])


class Levels(Home):
    def test_three_levels_and_a_move_between_modules(self):
        a, b, c = self.repo("a"), self.repo("b"), self.repo("c")
        self.projects([(a, "web"), (b, "web"), (c, "tools")])
        own = store.add(places.place(a), "project", "fact", "A's own.")
        shared = store.add(places.place(a), "module", "convention", "The web module's.")
        mine = store.add(places.place(c), "person", "preference", "Yours everywhere.")
        ids = lambda root: {e["id"] for e in store.entries(places.place(root))}  # noqa: E731
        self.assertEqual(ids(a), {own["id"], shared["id"], mine["id"]})
        self.assertEqual(ids(b), {shared["id"], mine["id"]})
        self.assertEqual(ids(c), {mine["id"]})
        self.assertEqual((shared["project"], shared["module"], shared["source"]["project"]), (None, "web", str(a)))
        # the engine moves b to tools, and a to no module: what they share changes, and nothing of their own
        self.projects([(a, None), (b, "tools"), (c, "tools")])
        self.assertEqual(ids(a), {own["id"], mine["id"]})
        self.assertEqual(ids(b), {mine["id"]})
        self.projects([(a, "web"), (b, "web"), (c, "tools")])
        self.assertEqual(ids(b), {shared["id"], mine["id"]})
        self.assertEqual({e["id"] for e in store.entries(places.place(a), ["module"])}, {shared["id"]})

    def test_a_worktree_is_its_project(self):
        main = self.repo("main")
        tree = self.tmp / "tree"
        git(main, "worktree", "add", "-q", "-b", "side", str(tree))
        here = places.place(tree)
        self.assertEqual((here.project, here.checkout, here.listed), (str(main), str(tree), False))
        e = store.add(here, "project", "fact", "Written in the worktree.", ["src/app.py:1-2"])
        self.assertEqual((e["source"]["project"], e["source"]["checkout"]), (str(main), str(tree)))
        self.assertEqual([x["id"] for x in store.entries(places.place(main))], [e["id"]])
        # once the worktree is gone, the files are read in the project's own checkout
        git(main, "worktree", "remove", str(tree))
        self.assertEqual(store.entry(e["id"])["state"], "holds")


class Versions(Home):
    def test_a_correction_replaces_and_keeps_what_it_replaced(self):
        root = self.repo("app")
        place = places.place(root)
        old = store.add(place, "project", "fact", "The cache lives in /tmp.", ["src/app.py:4-6"])
        new = store.correct(old["id"], "The cache lives in the user's cache directory.", kind="decision")
        self.assertEqual((new["replaces"], new["kind"], new["level"], new["project"]), (old["id"], "decision", "project", str(root)))
        self.assertEqual([f["path"] for f in new["source"]["files"]], ["src/app.py"])
        self.assertEqual([e["id"] for e in store.entries(place)], [new["id"]])
        both = store.entries(place, replaced=True)
        self.assertEqual({e["id"]: e["replaced_by"] for e in both}, {new["id"]: None, old["id"]: new["id"]})
        self.assertEqual([v["id"] for v in store.entry(old["id"])["versions"]], [old["id"], new["id"]])
        with self.assertRaisesRegex(Refused, "was replaced by"):
            store.correct(old["id"], "again")
        self.assertEqual([(w["op"], w["note"]) for w in store.audit()], [("correct", f"replaces {old['id']}"), ("add", None)])

    def test_a_correction_with_nothing_given_anchors_it_to_the_code_now(self):
        root = self.repo("app")
        e = store.add(places.place(root), "project", "fact", "Lines four to six.", ["src/app.py:4-6"])
        write(root, {"src/app.py": "new first\nnew second\n" + CODE})
        head = self.commit(root)
        moved = store.entry(e["id"])
        self.assertEqual((moved["state"], moved["rests"][0]["now"]), ("holds", [6, 8]))
        new = store.correct(e["id"])
        self.assertEqual((new["source"]["files"][0]["start"], new["source"]["files"][0]["end"], new["source"]["commit"]), (6, 8, head))
        self.assertEqual(new["text"], "Lines four to six.")
        write(root, {"src/app.py": "nothing of it\n"})
        with self.assertRaisesRegex(Refused, "not there any more"):
            store.correct(new["id"])
        renamed = store.correct(new["id"], files=[])
        self.assertEqual(renamed["source"]["files"], [])

    def test_forgetting_removes_every_version_and_keeps_only_that_it_happened(self):
        root = self.repo("app")
        place = places.place(root)
        secret = "The staging host is reached through the third tunnel."
        old = store.add(place, "project", "reference", secret)
        new = store.correct(old["id"], secret + " Ask first.")
        other = store.add(place, "project", "fact", "Something else.")
        self.assertEqual(store.forget(new["id"]), [old["id"], new["id"]])
        self.assertEqual([e["id"] for e in store.entries(place, replaced=True)], [other["id"]])
        last = store.audit()[0]
        self.assertEqual((last["op"], last["entry"], last["kind"], last["who"]), ("forget", new["id"], "reference", "person"))
        self.assertIn(old["id"], last["note"])
        for file in paths.home().iterdir():
            self.assertNotIn(b"third tunnel", file.read_bytes(), f"{file.name} still holds what was forgotten")
        with self.assertRaisesRegex(Refused, "no entry is"):
            store.entry(old["id"])


class Holding(Home):
    def test_a_file_gone_or_changed(self):
        root = self.repo("app", {"src/app.py": CODE, "src/old.py": CODE})
        place = places.place(root)
        store.switch(place, "use")
        gone = store.add(place, "project", "fact", "Rests on old.py.", ["src/old.py"])
        edited = store.add(place, "project", "fact", "Rests on lines 10-12.", ["src/app.py:10-12"])
        plain = store.add(place, "project", "preference", "Rests on nothing.")
        (root / "src/old.py").unlink()
        write(root, {"src/app.py": CODE.replace("line 11\n", "line eleven\n")})
        states = {e["id"]: (e["state"], e["why"]) for e in store.entries(place)}
        self.assertEqual(states[gone["id"]], ("gone", "src/old.py, which it rests on, is gone"))
        self.assertEqual(states[edited["id"]], ("changed", "src/app.py:10-12, which it rests on, changed since"))
        self.assertEqual(states[plain["id"]], ("holds", None))
        self.assertEqual({e["id"] for e in store.recall(place)}, {edited["id"], plain["id"]})

    def test_a_commit_gone_from_the_history(self):
        root = self.repo("app")
        git(root, "checkout", "-q", "-b", "idea")
        write(root, {"src/idea.py": "x = 1\n"})
        self.commit(root, "an idea")
        place = places.place(root)
        store.switch(place, "use")
        on_code = store.add(place, "project", "lesson", "The idea needs x.", ["src/app.py:1"])
        no_code = store.add(place, "person", "preference", "Short commits.")
        self.assertEqual(store.entry(on_code["id"])["state"], "holds")
        git(root, "checkout", "-q", "main")
        self.assertEqual(store.entry(on_code["id"])["state"], "holds", "on a branch is in the history")
        git(root, "branch", "-q", "-D", "idea")
        e = store.entry(on_code["id"])
        self.assertEqual(e["state"], "gone")
        self.assertIn(f"the commit {on_code['source']['commit'][:12]} it was written at is gone from the history", e["why"])
        self.assertEqual(store.entry(no_code["id"])["state"], "holds", "an entry on no code does not hang on its commit")
        self.assertEqual([x["id"] for x in store.recall(place)], [no_code["id"]])

    def test_the_project_gone(self):
        root = self.repo("app")
        e = store.add(places.place(root), "person", "fact", "From a project that will go.", ["src/app.py:2"])
        moved = self.tmp / "elsewhere"
        root.rename(moved)
        found = store.entry(e["id"])
        self.assertEqual((found["state"], found["why"]), ("gone", f"{root}, where it was written, is gone"))
        with self.assertRaisesRegex(Refused, "is gone; write it again"):
            store.correct(e["id"])

    def test_outside_git(self):
        plain = self.tmp / "plain"
        write(plain, {"notes.txt": "a\nb\n"})
        place = places.place(plain)
        self.assertEqual((place.project, place.checkout), (str(plain), str(plain)))
        e = store.add(place, "project", "fact", "Not a repository.", ["notes.txt:2"])
        self.assertIsNone(e["source"]["commit"])
        self.assertEqual(e["state"], "holds")


class Switch(Home):
    def test_off_until_switched_on_and_learning_apart_from_use(self):
        root = self.repo("app")
        place = places.place(root)
        self.assertEqual(store.mode(place), "off")
        store.add(place, "project", "fact", "The person writes whatever it is set to.")
        self.assertEqual(store.recall(place), [])
        with self.assertRaisesRegex(Refused, "only while it is set to use and learn there"):
            store.add(place, "project", "fact", "An agent's.", agent="claude", model="m", session="s", via="hook")
        store.switch(place, "use")
        self.assertEqual(len(store.recall(place)), 1)
        with self.assertRaisesRegex(Refused, "it is use"):
            store.add(place, "project", "fact", "An agent's.", agent="claude", via="tools")
        store.switch(place, "learn")
        e = store.add(place, "project", "lesson", "An agent's.", agent="codex", model="gpt-x", session="s-1", via="hook")
        self.assertEqual((e["source"]["agent"], e["source"]["model"], e["source"]["session"], e["source"]["via"]), ("codex", "gpt-x", "s-1", "hook"))
        with self.assertRaisesRegex(Refused, "lowercase"):
            store.add(place, "project", "fact", "x", agent="Claude Code", via="hook")
        store.switch(place, "off")
        self.assertEqual(store.recall(place), [])
        self.assertEqual([(w["note"], w["place"]) for w in store.audit() if w["op"] == "switch"], [("use and learn to off", place.project), ("use to use and learn", place.project), ("off to use", place.project)])
        with self.assertRaisesRegex(Refused, "not on"):
            store.switch(place, "on")

    def test_an_agent_writes_only_through_a_hook_or_the_tools(self):
        place = places.place(self.repo("app"))
        store.switch(place, "learn")
        for via in ("command", "panel"):
            with self.subTest(via=via), self.assertRaisesRegex(Refused, "only through a hook or the memory tools"):
                store.add(place, "project", "fact", "Said to be an agent's.", agent="claude", via=via)
        with self.assertRaisesRegex(Refused, "names the agent"):
            store.add(place, "project", "fact", "No agent named.", via="hook")
        for via in ("transcript", "import", "elsewhere"):
            with self.subTest(via=via), self.assertRaisesRegex(Refused, "is written through"):
                store.add(place, "project", "fact", "x", via=via)
        mine = store.add(place, "project", "fact", "The person's.")
        with self.assertRaisesRegex(Refused, "only through a hook or the memory tools"):
            store.correct(mine["id"], "Corrected as an agent.", agent="claude")

    def test_each_project_has_its_own_switch_and_the_shared_levels_follow_it(self):
        a, b = self.repo("a"), self.repo("b")
        self.projects([(a, "web"), (b, "web")])
        pa, pb = places.place(a), places.place(b)
        store.add(pa, "module", "decision", "The module's.")
        store.add(pa, "person", "preference", "The person's.")
        store.switch(pa, "use")
        self.assertEqual((store.mode(pa), store.mode(pb)), ("use", "off"))
        self.assertEqual(sorted(e["level"] for e in store.recall(pa)), ["module", "person"])
        self.assertEqual(store.recall(pb), [], "b is off: neither the module's nor the person's entries reach its agents")
        store.switch(pb, "learn")
        self.assertEqual(len(store.recall(pb)), 2)
        store.add(pb, "person", "lesson", "Learned in b.", agent="claude", via="hook")
        with self.assertRaisesRegex(Refused, "in a only while"):
            store.add(pa, "person", "lesson", "Learned in a.", agent="claude", via="hook")
        store.switch(pb, "off")
        self.assertEqual((store.mode(pa), store.mode(pb)), ("use", "off"))
        self.assertEqual(list(store.switches()), [str(a)])

    def test_a_switch_kept_for_the_whole_machine_is_not_read(self):
        place = places.place(self.repo("app"))
        self.home.mkdir(parents=True)
        (self.home / "settings.json").write_text('{"mode": "learn", "since": "2026-12-02T10:00:00Z"}', encoding="utf-8")
        self.assertEqual(store.mode(place), "off")
        store.switch(place, "use")
        kept = json.loads((self.home / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual((kept["version"], list(kept["projects"]), "mode" in kept), (2, [str(place.project)], False))


class EngineList(Home):
    def test_the_list_is_read_and_never_written(self):
        a = self.repo("a")
        self.projects([(a, "web")])
        before = (self.desk / "projects.json").read_bytes()
        place = places.place(a)
        self.assertEqual((place.project, place.module, place.listed), (str(a), "web", True))
        store.add(place, "module", "fact", "x")
        store.switch(place, "learn")
        self.assertEqual((self.desk / "projects.json").read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.desk.iterdir()), ["projects.json"])

    def test_a_list_it_cannot_read(self):
        self.desk.mkdir()
        (self.desk / "projects.json").write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(Refused, "not a list of projects"):
            places.place(self.repo("a"))

    def test_a_listed_worktree_is_a_project_of_its_own(self):
        main = self.repo("main")
        tree = self.tmp / "tree"
        git(main, "worktree", "add", "-q", "-b", "side", str(tree))
        self.projects([(main, "web"), (tree, "tools")])
        self.assertEqual((places.place(tree).project, places.place(tree).module), (str(tree), "tools"))
        self.assertEqual(places.place(main / "src").project, str(main))


if __name__ == "__main__":
    import unittest

    unittest.main()
