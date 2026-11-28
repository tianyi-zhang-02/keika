"""`tessri/landed.py`: what landed on a branch, change by change, judged as it would have been when it landed, with
what happened afterwards; per person and per finding kind; cached per change."""

import contextlib
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempRepo, git, write_tree
from tessri import cache, config, gitlog, landed
from tessri.cli import main

ALICE = ("Alice Adams", "alice@example.com")
BOB = ("Bob Brown", "bob@example.com")
CAROL = ("Carol Chen", "carol@example.com")
BOT = ("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com")
DAY = 86400


class Branch(TempRepo):
    """Alice builds `pkg` over months (core.py always with its test and the CHANGELOG). Then, within the last 60 days:
    Bob's squashed pull request #12 edits core.py alone (45 days ago) and Alice fixes it (40); Carol's pull request #13
    deletes util.py, which app.py still imports and the notes name, and adds an orphan, merged by Alice (36) and
    reverted by her (31); a bot bumps the CHANGELOG (12); Alice's #14 adds greet.py with a test (3)."""

    def setUp(self):
        super().setUp()
        self.now = time.time()
        git(self.root, "init", "-q", "-b", "main")
        core = lambda n: f"def run():\n    return {n}\n"  # noqa: E731
        self.commit({
            "pkg/__init__.py": "", "pkg/core.py": core(1), "pkg/util.py": "def helper():\n    return 2\n",
            "pkg/app.py": "from pkg.core import run\nfrom pkg.util import helper\n\n\ndef main():\n    return run() + helper()\n\n\nif __name__ == \"__main__\":\n    main()\n",
            "tests/test_core.py": "from pkg.core import run\n\n\ndef test_run():\n    assert run() == 1\n",
            "docs/notes.md": "See pkg/util.py.\n", "CHANGELOG.md": "- init\n",
        }, ALICE, 200, "init")
        for n, days in ((2, 150), (3, 120), (4, 100)):
            self.commit({"pkg/core.py": core(n), "tests/test_core.py": f"from pkg.core import run\n\n\ndef test_run():\n    assert run() == {n}\n", "CHANGELOG.md": f"- core {n}\n"}, ALICE, days, f"core {n}")
        self.commit({"pkg/core.py": "def run():\n    return 4 * 1\n"}, BOB, 45, "Speed up run (#12)")
        self.commit({"pkg/core.py": core(4), "tests/test_core.py": "from pkg.core import run\n\n\ndef test_run():\n    assert run() == 4  # fixed\n"}, ALICE, 40, "fix: run returned the wrong value")
        git(self.root, "checkout", "-q", "-b", "feature")
        (self.root / "pkg/util.py").unlink()
        self.commit({}, CAROL, 38, "Drop util\n\nReviewed-by: Dana Doe <dana@example.com>")
        self.commit({"pkg/new_orphan.py": "x = 1\n"}, CAROL, 37, "Add a file")
        git(self.root, "checkout", "-q", "main")
        git(self.root, "merge", "-q", "--no-ff", "-m", "Merge pull request #13 from carol/feature", "-m", "Remove util", "feature", when=self.when(36), author=ALICE)
        self.merged = self.sha("HEAD")
        git(self.root, "revert", "--no-edit", "-m", "1", "HEAD", when=self.when(31), author=ALICE)
        self.commit({"CHANGELOG.md": "- bump\n"}, BOT, 12, "chore: bump")
        self.commit({"pkg/greet.py": "def hi():\n    return 'hi'\n", "pkg/app.py": "from pkg.core import run\nfrom pkg.greet import hi\nfrom pkg.util import helper\n\n\ndef main():\n    return run() + helper() + len(hi())\n\n\nif __name__ == \"__main__\":\n    main()\n", "tests/test_greet.py": "from pkg.greet import hi\n\n\ndef test_hi():\n    assert hi() == 'hi'\n"}, ALICE, 3, "Add greeting (#14)")
        self.cfg = config.Config()
        self.cfg.store = cache.for_repository(self.root, True)

    def when(self, days_ago):
        return time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(self.now - days_ago * DAY))

    def sha(self, rev):
        import subprocess

        return subprocess.run(["git", "-C", str(self.root), "rev-parse", rev], capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, files, who, days_ago, message):
        write_tree(self.root, files)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", message, when=self.when(days_ago), author=who)

    def landed(self, **kw):
        return landed.compute(self.root, self.cfg, days=60, now=self.now, **kw)


class ChangesTest(Branch):
    def test_the_first_parent_line_is_read_with_who_brought_each_change(self):
        r = self.landed()
        self.assertEqual(r["kind"], "landed")
        self.assertEqual([c["pull"] for c in r["changes"]], [14, None, None, 13, None, 12])
        self.assertEqual([c["by"]["name"] for c in r["changes"]], ["Alice Adams", "dependabot[bot]", "Alice Adams", "Carol Chen", "Alice Adams", "Bob Brown"])
        self.assertEqual([c["by"]["bot"] for c in r["changes"]], [False, True, False, False, False, False])
        greet, bump, revert, merge, fix, speed = r["changes"]
        self.assertEqual((greet["title"], greet["merge"], greet["from"]), ("Add greeting", False, None))
        self.assertEqual((merge["title"], merge["merge"], merge["from"], merge["merged_by"]), ("Remove util", True, "carol/feature", "Alice Adams"))
        self.assertEqual(merge["people"], [{"name": "Carol Chen", "commits": 2}])
        self.assertEqual(merge["reviewers"], ["Dana Doe"])
        self.assertEqual((speed["reviewers"], speed["people"], speed["merged_by"]), ([], [], None))
        self.assertTrue(revert["subject"].startswith("Revert"))
        self.assertEqual(r["range"], {"first": speed["when"], "last": greet["when"]})
        self.assertNotIn("@", str(r))

    def test_each_change_is_judged_as_check_would_have_when_it_landed(self):
        r = self.landed()
        greet, bump, revert, merge, fix, speed = r["changes"]
        self.assertEqual(speed["files"], {"total": 1, "code": 1, "other": 0, "added": 0, "modified": 1, "moved": 0, "deleted": 0, "lines": 2, "other_lines": 0, "tests": 0})
        self.assertEqual(speed["eval"]["structure"], "complete")
        self.assertEqual(speed["eval"]["summary"], {"info": 0, "warn": 0, "block": 0})
        self.assertEqual(speed["eval"]["companions"], [
            {"path": "CHANGELOG.md", "with": [{"path": "pkg/core.py", "together": 4, "of": 4}]},
            {"path": "tests/test_core.py", "with": [{"path": "pkg/core.py", "together": 4, "of": 4}]},
        ])  # Alice's four commits to core.py up to the base all carried both; Bob brought neither
        self.assertEqual(speed["eval"]["definitions"]["files"], {"pkg/core.py": {"changed": ["run"], "added": [], "removed": []}})
        self.assertEqual(speed["outside"], {"available": True, "files": ["pkg/core.py"], "lines": 2})  # Bob had never maintained it
        kinds = {f["kind"]: f["severity"] for f in merge["eval"]["findings"]}
        self.assertEqual(kinds.get("dangling-import"), "block")  # app.py, untouched, still imports the deleted util.py
        self.assertEqual(kinds.get("new-orphan"), "warn")
        self.assertIn("dangling-reference", kinds)  # docs/notes.md still names it
        self.assertEqual(merge["files"]["tests"], 0)
        self.assertEqual(merge["outside"], {"available": True, "files": [], "lines": 0})  # a deleted file and a new one are nobody's area
        self.assertEqual([f["kind"] for f in revert["eval"]["findings"]], ["orphan-resolved"])  # util.py is reached again, the orphan is gone
        self.assertEqual(fix["eval"]["companions"], [{"path": "CHANGELOG.md", "with": [{"path": "tests/test_core.py", "together": 4, "of": 4}, {"path": "pkg/core.py", "together": 4, "of": 5}]}])  # the test is in the change
        self.assertEqual(greet["files"]["tests"], 1)
        self.assertEqual(greet["eval"]["definitions"]["added"], 2)  # hi and test_hi
        self.assertEqual((bump["eval"]["structure"], bump["eval"]["reason"]), ("skipped", "no-code-changes"))
        self.assertEqual(bump["eval"]["definitions"]["available"], False)

    def test_afterwards_is_a_fix_or_revert_within_the_window_and_the_companions_touched(self):
        r = self.landed()
        greet, bump, revert, merge, fix, speed = r["changes"]
        self.assertEqual([c["outcome"]["known"] for c in r["changes"]], [False, False, True, True, True, True])
        o = speed["outcome"]
        self.assertEqual((o["fixed"], o["fixed_files"], o["fix_commits"], o["reverted_by"]), (True, ["pkg/core.py"], 1, None))
        self.assertEqual((o["fixes"][0]["subject"], o["fixes"][0]["files"]), ("fix: run returned the wrong value", ["pkg/core.py"]))
        self.assertEqual((o["companions_untouched"], o["companions_touched"]), (2, ["tests/test_core.py"]))  # the fix brought the test, not the CHANGELOG
        o = merge["outcome"]
        self.assertTrue(o["reverted_by"]["subject"].startswith("Revert"))
        self.assertEqual((o["fixed"], o["fixed_files"]), (True, ["pkg/new_orphan.py"]))  # the revert removed it again; util.py was deleted, so it is not followed
        self.assertEqual((revert["outcome"]["fixed"], revert["outcome"]["reverted_by"]), (False, None))
        self.assertEqual((fix["outcome"]["fixed"], fix["outcome"]["companions_touched"]), (False, ["CHANGELOG.md"]))  # the bot's bump, 28 days later
        self.assertEqual(greet["outcome"]["fixed"], False)

    def test_people_and_what_each_finding_kind_foretold(self):
        r = self.landed()
        self.assertEqual([(p["name"], p["bot"], p["changes"]) for p in r["people"]], [("Alice Adams", False, 3), ("Carol Chen", False, 1), ("Bob Brown", False, 1), ("dependabot[bot]", True, 1)])
        bob = r["people"][2]
        self.assertEqual((bob["lines"], bob["no_tests"], bob["with_findings"], bob["outside"]), (2, 1, 0, {"available": True, "lines": 2, "files": 1}))
        self.assertEqual(bob["areas"], [{"name": "pkg", "lines": 2}])
        carol = r["people"][1]
        self.assertEqual((carol["with_findings"], carol["findings"]["block"]), (1, 1))
        f = r["foretold"]
        self.assertEqual(f["known_changes"], 4)  # #12, the fix, #13 and the revert; the bot's change touched no code
        by_kind = {k["kind"]: k for k in f["kinds"]}
        self.assertEqual({k: (v["changes"], v["fixed"], v["others"], v["others_fixed"], v["enough"]) for k, v in by_kind.items() if k == "dangling-import"}, {"dangling-import": (1, 1, 3, 1, False)})
        self.assertEqual(f["any_finding"], {"changes": 1, "fixed": 1, "others": 3, "others_fixed": 1, "enough": False})
        self.assertEqual(f["companions"], {"changes": 2, "untouched": 3, "touched_after": 2})
        s = r["summary"]
        self.assertEqual((s["changes"], s["pulls"], s["merges"], s["people"], s["bots"]), (6, 3, 1, 3, 1))
        self.assertEqual((s["with_findings"], s["no_tests"], s["known"], s["fixed_after"], s["reverted"]), (1, 3, 4, 2, 1))

    def test_the_page(self):
        text = landed.markdown(self.landed())
        self.assertIn("# What landed on HEAD in the last 60 days", text)
        self.assertIn("| Bob Brown | 1 | 2 | `pkg` 2 | 0 | 1 | 2 (100%) |", text)
        self.assertIn("| dependabot[bot] (bot) | 1 | 0 | - | 0 | 0 | unknown |", text)
        self.assertIn("| `dangling-import` (block) | 1 (few) | 1 (100%) | 3 | 1 (33%) |", text)
        self.assertIn("- Of the 3 companions that 2 changes left untouched, 2 were touched within 30 days after.", text)
        self.assertIn("| #12 Speed up run | Bob Brown | 1 code file +1 −1, 1 definition, no test | 2 companions untouched | fixed ", text)
        self.assertIn("| #13 Remove util | Carol Chen | 2 code files +1 −2, 1 definition, no test | block: dangling-import; warn: new-orphan", text)
        self.assertIn("reverted ", text)
        self.assertIn("| #14 Add greeting | Alice Adams | 3 code files +", text)
        self.assertIn("| too recent |", text)
        self.assertIn("| dependabot[bot] (bot) | 1 file, no code | - | too recent |", text)
        short = landed.markdown(self.landed(), limit=2)
        self.assertIn("… and 4 more", short)

    def test_a_change_is_evaluated_once_and_read_from_the_cache_after(self):
        first = self.landed()
        self.assertEqual(first["meta"]["analysis"], {"changes": 6, "evaluated": 6, "from_cache": 0})
        with mock.patch.object(landed, "evaluate", side_effect=AssertionError("evaluated again")):
            again = landed.compute(self.root, self.cfg, days=60, now=self.now)
        self.assertEqual(again["meta"]["analysis"], {"changes": 6, "evaluated": 0, "from_cache": 6})
        self.assertEqual(again["changes"], first["changes"])
        self.cfg.store = None
        with mock.patch.object(landed, "evaluate", wraps=landed.evaluate) as spy:
            self.landed()
        self.assertEqual(spy.call_count, 6)

    def test_the_window_and_the_days_are_settings(self):
        r = self.landed(window=3)
        speed = r["changes"][-1]
        self.assertEqual((speed["outcome"]["known"], speed["outcome"]["fixed"]), (True, False))  # the fix came five days later
        self.assertEqual(landed.compute(self.root, self.cfg, days=5, now=self.now)["summary"]["changes"], 1)
        self.assertEqual(landed.compute(self.root, self.cfg, days=5, branch="feature", now=self.now)["summary"]["changes"], 0)
        text = landed.markdown(landed.compute(self.root, self.cfg, days=5, branch="feature", now=self.now))
        self.assertIn("Nothing landed on `feature` in the last 5 days.", text)

    def test_errors(self):
        with self.assertRaisesRegex(landed.LandedError, "not a commit, branch or tag"):
            self.landed(branch="nowhere")
        with tempfile.TemporaryDirectory() as plain:  # outside the fixture's repository
            write_tree(Path(plain), {"a.py": "x = 1\n"})
            with self.assertRaisesRegex(landed.LandedError, "needs a git repository"):
                landed.compute(Path(plain), config.Config(), now=self.now)


class DiffBetweenCommitsTest(Branch):
    def test_two_commits_are_compared_without_the_working_tree(self):
        write_tree(self.root, {"pkg/untracked.py": "u = 1\n"})
        found = gitlog.diff(self.root, "HEAD~1", "HEAD")
        self.assertEqual(sorted(found), ["pkg/app.py", "pkg/greet.py", "tests/test_greet.py"])
        self.assertEqual((found["pkg/greet.py"].state, found["pkg/greet.py"].added), ("added", 2))
        self.assertIn("pkg/untracked.py", gitlog.diff(self.root, "HEAD"))


class CommandTest(Branch):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["landed", "--repo", str(self.root), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_markdown_and_json(self):
        code, out, _ = self.run_cli("--days", "60")
        self.assertEqual(code, 0)
        self.assertIn("## Who brought them", out)
        code, out, _ = self.run_cli("--days", "60", "--format", "json")
        self.assertEqual(code, 0)
        import json

        doc = json.loads(out)
        self.assertEqual((doc["kind"], doc["settings"]["days"], doc["summary"]["changes"]), ("landed", 60, 6))
        code, _, err = self.run_cli("--branch", "nowhere")
        self.assertEqual((code, "not a commit" in err), (2, True))


if __name__ == "__main__":
    unittest.main()
