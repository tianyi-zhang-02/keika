"""`tessri` with no command: the command the state of the repository calls for, put in front."""

import contextlib
import io
import tempfile
import unittest

from helpers import git, write_tree
from test_landed import ALICE, Branch
from tessri import cli
from tessri.cli import main


class ChooseTest(Branch):
    def test_a_clean_checkout_of_the_default_branch_is_what_landed(self):
        self.assertEqual(cli.choose(self.root), ("landed", "nothing in hand on main: what landed in the last 30 days"))

    def test_uncommitted_work_is_a_change_in_hand(self):
        write_tree(self.root, {"pkg/extra.py": "x = 2\n"})
        self.assertEqual(cli.choose(self.root), ("brief", "a change in hand (1 uncommitted file): the brief"))

    def test_commits_on_a_branch_are_a_change_in_hand(self):
        git(self.root, "checkout", "-q", "-b", "topic")
        self.commit({"pkg/core.py": "def run():\n    return 5\n"}, ALICE, 1, "Try five")
        self.assertEqual(cli.choose(self.root), ("brief", "a change in hand (1 commit since main): the brief"))
        write_tree(self.root, {"notes.txt": "n\n", "pkg/extra.py": "x = 2\n"})
        self.assertEqual(cli.choose(self.root), ("brief", "a change in hand (1 commit since main and 2 uncommitted files): the brief"))

    def test_no_repository_is_refused_with_its_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(cli.since.CheckError) as held:
                cli.choose(cli.Path(tmp).resolve())
            self.assertIn("is not inside a git repository", str(held.exception))


class CommandTest(Branch):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_no_command_on_a_clean_default_branch_prints_what_landed(self):
        code, out, _ = self.run_main(["--repo", str(self.root), "--limit", "2"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("# What landed on HEAD in the last 30 days"), out[:80])

    def test_a_directory_alone_names_the_repository_and_a_change_in_hand_gets_the_brief(self):
        write_tree(self.root, {"pkg/extra.py": "x = 2\n"})
        code, out, _ = self.run_main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("# Review brief: "), out[:80])
        self.assertIn("\n`main` (base ", out)
        self.assertIn("plus 1 uncommitted file", out)

    def test_options_reach_the_command_it_picked(self):
        write_tree(self.root, {"pkg/extra.py": "x = 2\n"})
        out = self.root.parent / (self.root.name + "-brief.html")
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        code, text, err = self.run_main(["--repo", str(self.root), "--format", "html", "--out", str(out)])
        self.assertEqual((code, text), (0, ""))
        self.assertIn(f"tessri: wrote {out}", err)
        self.assertTrue(out.read_text(encoding="utf-8").startswith("<!doctype html>"))

    def test_no_repository_names_the_reason_and_a_command_that_needs_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as held:
                main(["--repo", tmp])
        message = str(held.exception)
        self.assertIn("is not inside a git repository", message)
        self.assertIn(f"`tessri scan {tmp}` reads the files alone", message)

    def test_a_word_that_is_neither_a_command_nor_a_directory_is_refused(self):
        with self.assertRaises(SystemExit) as held:
            main(["frobnicate", "--repo", str(self.root)])
        self.assertIn("`frobnicate` is neither a command (scan, why, graph", str(held.exception))

    def test_help_explains_the_default(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as held:
            main(["--help"])
        self.assertEqual(held.exception.code, 0)
        self.assertIn("With no command, tessri reads the state of the repository and picks", out.getvalue())
        self.assertIn("usage: tessri [-h]", out.getvalue())


if __name__ == "__main__":
    unittest.main()
