import json

from helpers import Home, git, run

from keika_memory import paths


class Command(Home):
    def setUp(self):
        super().setUp()
        self.a = self.repo("a")
        self.b = self.repo("b")
        self.projects([(self.a, "web"), (self.b, "web")])

    def memory(self, *argv):
        return run("memory", *argv)

    def added(self, *argv):
        code, out, err = self.memory("add", *argv, "--format", "json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_the_list_by_level_with_each_source(self):
        own = self.added("Run the suite with KEIKA_CORE set.", "--kind", "convention", "--project", str(self.a), "--file", "src/app.py:2-3")
        shared = self.added("Pages never load from the network.", "--kind", "decision", "--project", str(self.a), "--level", "module")
        mine = self.added("Replies in Chinese, files in English.", "--kind", "preference", "--project", str(self.a), "--level", "person")
        code, out, err = self.memory("--project", str(self.b), "--format", "json")
        self.assertEqual(code, 0, err)
        doc = json.loads(out)
        self.assertEqual((doc["kind"], doc["project"], doc["module"], doc["shared_with"], doc["mode"]), ("memory", str(self.b), "web", [str(self.a)], "off"))
        self.assertEqual({g["level"]: [e["id"] for e in g["entries"]] for g in doc["levels"]}, {"project": [], "module": [shared["id"]], "person": [mine["id"]]})
        self.assertEqual(doc["counts"], {"decision": 1, "preference": 1})
        self.assertEqual(doc["recalled"], 0, "nothing is recalled while memory is off")
        code, out, _ = self.memory("list", "--project", str(self.a))
        self.assertEqual(code, 0)
        self.assertIn("Memory of a, in the module web with b", out)
        self.assertIn(f"{own['id']}  convention  Run the suite with KEIKA_CORE set.", out)
        self.assertIn("rests on src/app.py:2-3", out)
        self.assertIn("The module web's (1)", out)
        self.assertIn("Memory is off", out)
        code, out, _ = self.memory("list", "--project", str(self.a), "--level", "person", "--format", "json")
        self.assertEqual([g["level"] for g in json.loads(out)["levels"]], ["person"])
        code, out, _ = self.memory("--project", str(self.a), "--kind", "decision", "--format", "json")
        self.assertEqual([e["id"] for g in json.loads(out)["levels"] for e in g["entries"]], [shared["id"]])

    def test_show_correct_and_forget(self):
        e = self.added("The cache is per process.", "--kind", "fact", "--project", str(self.a), "--file", "src/app.py:5")
        code, out, err = self.memory("correct", e["id"][:5], "The cache is per test process.", "--format", "json")
        self.assertEqual(code, 0, err)
        new = json.loads(out)
        self.assertEqual((new["replaces"], new["text"], new["kind"]), (e["id"], "The cache is per test process.", "fact"))
        code, out, _ = self.memory("show", new["id"])
        self.assertIn("a fact, a's own", out)
        self.assertIn("rests on  src/app.py:5", out)
        self.assertIn(f"versions  {e['id']}", out)
        self.assertIn("(this one)", out)
        code, out, _ = self.memory("--project", str(self.a), "--replaced")
        self.assertIn(f"replaced by {new['id']}", out)
        code, _, err = self.memory("forget", new["id"][:6])
        self.assertEqual(code, 2)
        self.assertIn("whole id", err)
        code, out, err = self.memory("forget", new["id"])
        self.assertEqual(code, 0, err)
        self.assertIn(f"Forgot {new['id']} and its 1 earlier version ({e['id']})", out)
        code, _, err = self.memory("show", new["id"])
        self.assertEqual(code, 2)
        self.assertIn(f"keika: no entry is {new['id']}", err)

    def test_a_switch_for_each_project_and_no_agent_on_the_command_line(self):
        code, _, err = self.memory("add", "An agent's.", "--kind", "lesson", "--project", str(self.a), "--agent", "claude")
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --agent claude", err)
        code, out, err = self.memory("learn", "--project", str(self.a), "--format", "json")
        self.assertEqual(code, 0, err)
        status = json.loads(out)
        self.assertEqual((status["mode"], status["mode_title"], status["module"], status["shared_with"], status["elsewhere"]), ("learn", "use and learn", "web", [str(self.b)], {}))
        code, out, _ = self.memory("status", "--project", str(self.b), "--format", "json")
        status = json.loads(out)
        self.assertEqual((status["mode"], list(status["elsewhere"])), ("off", [str(self.a)]), "b keeps its own switch")
        self.added("Mine.", "--kind", "preference", "--project", str(self.a), "--level", "person")
        code, out, _ = self.memory("status", "--project", str(self.a))
        self.assertIn("Memory is on to use and learn in this project", out)
        self.assertIn("a is in the module web, with b", out)
        self.assertIn("1 entry (0 of projects, 0 of modules, 1 yours), 0 versions replaced, 2 writes audited", out)
        code, out, _ = self.memory("status", "--project", str(self.b))
        self.assertIn("Memory is off in this project", out)
        self.assertIn("Switched on elsewhere: a (use and learn).", out)
        code, out, _ = self.memory("off", "--project", str(self.a))
        self.assertIn("Memory is off in this project", out)
        for op in ("add", "correct"):
            code, out, _ = self.memory(op, "--help")
            self.assertNotIn("--agent", out)
            self.assertNotIn("--session", out)

    def test_the_audit(self):
        self.added("A's.", "--kind", "fact", "--project", str(self.a))
        self.added("B's.", "--kind", "fact", "--project", str(self.b))
        self.memory("use", "--project", str(self.a))
        self.memory("learn", "--project", str(self.b))
        code, out, _ = self.memory("audit", "--project", str(self.a), "--format", "json")
        rows = json.loads(out)["writes"]
        self.assertEqual([(r["op"], r["place"]) for r in rows], [("switch", str(self.a)), ("add", str(self.a))], "a's own switch, not b's")
        code, out, _ = self.memory("audit", "--everywhere")
        self.assertEqual(len(out.strip().splitlines()), 4)
        self.assertIn("switch   a: off to use, by you through the command line", out)
        self.assertIn("switch   b: off to use and learn", out)
        self.assertIn("add      ", out)

    def test_refusals_are_one_line_and_exit_2(self):
        for argv, said in (
            (("add", "x", "--kind", "fact", "--project", str(self.a), "--file", "nope.py"), "nope.py is not a file"),
            (("add", "x", "--kind", "fact", "--project", str(self.tmp / "missing")), "is not a directory"),
            (("correct", "abcd"), "no entry yet"),
        ):
            with self.subTest(argv=argv):
                code, out, err = self.memory(*argv)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith("keika: ") and err.count("\n") == 1, err)
        code, _, err = self.memory("add", "x", "--project", str(self.a))
        self.assertEqual(code, 2)
        self.assertIn("--kind", err)

    def test_a_worktree_has_its_project(self):
        tree = self.tmp / "a-tree"
        git(self.a, "worktree", "add", "-q", "-b", "side", str(tree))
        e = self.added("From the worktree.", "--kind", "fact", "--project", str(tree), "--file", "src/app.py:1")
        self.assertEqual((e["project"], e["source"]["checkout"]), (str(self.a), str(tree)))
        code, out, _ = self.memory("--project", str(self.a), "--format", "json")
        self.assertEqual(json.loads(out)["levels"][0]["entries"][0]["id"], e["id"])

    def test_listing_writes_nothing(self):
        self.assertEqual(self.memory("--project", str(self.a))[0], 0)
        self.assertEqual(self.memory("status", "--project", str(self.a))[0], 0)
        self.assertEqual(self.memory("audit", "--project", str(self.a))[0], 0)
        self.assertFalse(paths.home().exists())


if __name__ == "__main__":
    import unittest

    unittest.main()
