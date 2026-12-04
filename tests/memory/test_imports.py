"""What the agents keep, offered and taken, and the projection previewed: the agents' directories are made up in the
test's own (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`), never the person's, and every file here is invented."""

import hashlib
import json
import re
import urllib.parse
from pathlib import Path

from helpers import CODE, Home, run, well_nested, write

from keika_memory import imports, panel, paths, places, store
from keika_memory.places import Refused

CLAUDE_MD = """# Working here

- Run the suite with `python -m unittest` before every commit.
- Keep the public API in api.py;
  nothing else is imported from outside.

```bash
echo this is code, not an item
```

| a | table |
|---|---|

1. Releases are cut from main only.

A paragraph that says the docs live in docs/ and are written in English.
ok
"""
FEEDBACK = """---
name: short commits
description: the person wants commit messages short
type: feedback
---

Commit messages are one line, in English.

**Why:** the history is read in one screen.
"""
PROJECT = """---
name: store home
description: where the store lives
metadata:
  type: project
---

The store lives under its own home directory, never in a repository.
"""


def _slug(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


class Offered(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("work/app", {"src/app.py": CODE, "CLAUDE.md": CLAUDE_MD})
        self.place = places.place(self.root)
        own = self.claude / "projects" / _slug(self.root) / "memory"
        write(own, {"MEMORY.md": "- [short commits](feedback_short.md) — an index, not a memory\n", "feedback_short.md": FEEDBACK, "project_store.md": PROJECT, "empty.md": "---\nname: x\ntype: user\n---\n"})
        above = self.claude / "projects" / _slug(self.root.parent) / "memory"
        write(above, {"reference_board.md": "---\nname: board\ntype: reference\n---\n\nThe team's board is the Projects tab of the repository.\n"})
        write(self.codex, {"AGENTS.md": "- Reply in the language the person writes in.\n- The key is sk-abcdefghijklmnopqrstuvwx, keep it.\n- Short.\n", "memories_v2/notes.md": "- The person prefers small pull requests over large ones.\n"})
        self.before = {p: p.read_bytes() for p in [*self.claude.rglob("*.md"), *self.codex.rglob("*.md"), self.root / "CLAUDE.md"]}

    def test_each_item_with_its_source_and_nothing_written(self):
        found = imports.offered(self.place)
        by_text = {o["text"]: o for o in found}
        self.assertEqual(set(by_text), {
            "Commit messages are one line, in English.\n\n**Why:** the history is read in one screen.",
            "The store lives under its own home directory, never in a repository.",
            "The team's board is the Projects tab of the repository.",
            "Run the suite with `python -m unittest` before every commit.",
            "Keep the public API in api.py; nothing else is imported from outside.",
            "Releases are cut from main only.",
            "A paragraph that says the docs live in docs/ and are written in English. ok",
            "Reply in the language the person writes in.",
            "The person prefers small pull requests over large ones.",
        }, "no index, no empty memory, no code, no table, no heading, nothing short, nothing that looks like a key")
        fb = by_text["Commit messages are one line, in English.\n\n**Why:** the history is read in one screen."]
        self.assertEqual((fb["agent"], fb["kind"], fb["level"], fb["where"], fb["state"]), ("claude", "preference", "person", "Claude Code's memory of this project: short commits", "new"))
        self.assertEqual(fb["span"], [7, 9])
        self.assertEqual(fb["version"], "sha256:" + hashlib.sha256(FEEDBACK.encode()).hexdigest())
        self.assertEqual(by_text["The store lives under its own home directory, never in a repository."][("kind")], "fact")
        board = by_text["The team's board is the Projects tab of the repository."]
        self.assertEqual((board["kind"], board["where"]), ("reference", "Claude Code's memory of work: board"))
        api = by_text["Keep the public API in api.py; nothing else is imported from outside."]
        self.assertEqual((api["agent"], api["kind"], api["level"], api["span"], api["where"]), ("claude", "convention", "project", [4, 5], "CLAUDE.md of this project"))
        reply = by_text["Reply in the language the person writes in."]
        self.assertEqual((reply["agent"], reply["kind"], reply["level"]), ("codex", "preference", "person"))
        self.assertEqual({p: p.read_bytes() for p in self.before}, self.before, "their files are read, never written")
        self.assertFalse(paths.database().exists(), "offering writes nothing to memory either")

    def test_taken_only_when_named_merge_only(self):
        with self.assertRaisesRegex(Refused, "nothing is taken unless named"):
            imports.take(self.place, [])
        found = {o["text"]: o["id"] for o in imports.offered(self.place)}
        store.add(self.place, "project", "fact", "Releases are cut from main only!")
        mine = found["Run the suite with `python -m unittest` before every commit."]
        done = imports.take(self.place, [mine, found["Releases are cut from main only."], "zzzz9999"])
        [e] = done["taken"]
        self.assertEqual([s["why"] for s in done["skipped"]], [f"in memory already, as {store.entries(self.place)[-1]['id']}", "no item is offered by that id now"])
        src = e["source"]
        self.assertEqual((e["text"], e["kind"], e["level"], src["agent"], src["via"], src["files"]), ("Run the suite with `python -m unittest` before every commit.", "convention", "project", "claude", "import", []))
        self.assertEqual((src["from"]["thing"], src["from"]["span"], src["from"]["via"], src["from"]["drafted"]["through"]), (str(self.root / "CLAUDE.md"), [3, 3], "import", "CLAUDE.md of this project"))
        self.assertEqual(store.audit(self.place)[0]["op"], "import")
        self.assertEqual(store.audit(self.place)[0]["note"], "from CLAUDE.md of this project, lines 3-3")
        self.assertEqual(len(store.entries(self.place)), 2, "nothing else was taken")
        again = {o["id"]: o for o in imports.offered(self.place)}[mine]
        self.assertEqual((again["state"], again["entry"]), ("in memory", e["id"]))
        self.assertEqual(imports.take(self.place, [mine])["skipped"][0]["why"], f"in memory already, as {e['id']}")
        store.forget(e["id"])
        self.assertEqual({o["id"]: o for o in imports.offered(self.place)}[mine]["state"], "forgotten")
        self.assertEqual(len(imports.take(self.place, [mine])["taken"]), 1, "taken again once forgotten")
        self.assertEqual({p: p.read_bytes() for p in self.before}, self.before)

    def test_a_memory_too_long_is_offered_as_its_description(self):
        own = self.claude / "projects" / _slug(self.root) / "memory"
        write(own, {"project_long.md": "---\nname: the long one\ndescription: The importer keeps every row, the last one included.\ntype: project\n---\n\n" + "A long account. " * 200 + "\n"})
        [one] = [o for o in imports.offered(self.place) if "the long one" in o["where"]]
        self.assertEqual((one["text"], one["state"], one["span"][0]), ("The importer keeps every row, the last one included.", "new", 7))
        self.assertIn("(its description; the whole is 3199 characters)", one["where"])

    def test_too_long_is_shown_and_not_taken(self):
        write(self.root, {"AGENTS.md": "- " + "word " * 500 + "\n"})
        [long] = [o for o in imports.offered(self.place) if o["where"] == "AGENTS.md of this project"]
        self.assertEqual(long["state"], "too long")
        self.assertEqual(imports.take(self.place, [long["id"]])["skipped"][0]["why"], "too long")

    def test_the_command(self):
        code, out, err = run("memory", "import", "--project", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("None is taken unless you name it.", out)
        self.assertIn("Claude Code's memory of this project", out)
        ids = [o["id"] for o in json.loads(run("memory", "import", "--project", str(self.root), "--format", "json")[1])["items"]][:2]
        code, out, err = run("memory", "import", "--project", str(self.root), "--take", ",".join(ids))
        self.assertEqual((code, out.count("Took ")), (0, 2), err)
        self.assertIn("from Claude Code's memory of this project: short commits, lines 7-9 of feedback_short.md", out)


class Projection(Home):
    def setUp(self):
        super().setUp()
        self.root = self.repo("app")
        self.place = places.place(self.root)
        store.add(self.place, "project", "convention", "Every fix comes with a failing test first.", ["src/app.py:2-3"])
        store.add(self.place, "person", "preference", "Short commit messages.")
        store.add(self.place, "project", "fact", "Line one is about to change.", ["src/app.py:1"])
        write(self.root, {"src/app.py": CODE.replace("line 1\n", "line one\n")})

    def test_a_new_file_previewed_and_nothing_written(self):
        doc = imports.projection(self.place, "claude")
        self.assertEqual((doc["target"], doc["exists"], doc["entries"], doc["left_out"], doc["written"]), ("CLAUDE.md", False, 1, {"person": 1, "changed": 1, "gone": 0}, False))
        self.assertIn("+- Every fix comes with a failing test first. (convention; rests on src/app.py:2-3)", doc["diff"])
        self.assertNotIn("Short commit messages", doc["section"], "the person's own stays out of a repository")
        self.assertFalse((self.root / "CLAUDE.md").exists())
        with self.assertRaisesRegex(Refused, "projected into CLAUDE.md, AGENTS.md"):
            imports.projection(self.place, "readme")

    def test_added_to_a_file_or_replaced_where_it_is_and_never_offered_back(self):
        write(self.root, {"AGENTS.md": "# Agents\n\n- Use the house style for every new module in this project.\n"})
        doc = imports.projection(self.place, "agents")
        self.assertTrue(doc["diff"].startswith("--- a/AGENTS.md\n+++ b/AGENTS.md\n"))
        self.assertNotIn("-- Use the house style", doc["diff"], "what the file says stays")
        write(self.root, {"AGENTS.md": "# Agents\n\n" + doc["section"] + "\n- Use the house style for every new module in this project.\n"})
        self.assertTrue(imports.projection(self.place, "agents")["same"])
        store.add(self.place, "project", "decision", "Releases are cut from main, and why: one line of history.")
        doc = imports.projection(self.place, "agents")
        self.assertIn("+- Releases are cut from main, and why: one line of history. (decision)", doc["diff"])
        self.assertEqual([line for line in doc["diff"].splitlines() if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))], ["+- Releases are cut from main, and why: one line of history. (decision)"], "replaced where it is: one line added")
        offered = [o["text"] for o in imports.offered(self.place)]
        self.assertEqual(offered, ["Use the house style for every new module in this project."], "what the projection put there is not offered back")

    def test_the_command(self):
        code, out, err = run("memory", "projection", "--project", str(self.root), "--into", "claude")
        self.assertEqual(code, 0, err)
        self.assertIn("CLAUDE.md, as memory would make it: 1 entry; left out: 1 of yours (a repository is shared); 1 whose code changed since. A preview: nothing is written.", out)
        self.assertFalse((self.root / "CLAUDE.md").exists())


class OnThePage(Home):
    def test_offered_unticked_taken_through_the_form_and_previewed(self):
        root = self.repo("app", {"src/app.py": CODE, "CLAUDE.md": CLAUDE_MD})
        place = places.place(root)
        store.switch(place, "use")
        store.add(place, "project", "fact", "Releases are cut from main only.")
        doc = panel.data(root, {})
        html = panel.section(doc)
        self.assertTrue(well_nested(html))
        self.assertIn("Import from Claude Code and Codex (3 new, 1 in memory)", html)
        self.assertEqual(len(re.findall(r'<input type="checkbox" name="take"', html)), 3)
        self.assertNotIn("checked", re.sub(r'id="mem-tab-all" class="mem-r" checked', "", html), "nothing is ticked")
        self.assertEqual(html.count('<input type="checkbox" disabled>'), 1)
        self.assertIn("Projection into CLAUDE.md and AGENTS.md (a preview)", html)
        self.assertIn("Nothing is written into the repository.", html)
        ids = [o["id"] for o in doc["offered"] if o["state"] == "new"][:2]
        body = urllib.parse.urlencode({"take": ids, "back": "/#memory"}, doseq=True).encode()
        code, _, back = panel.routes[("POST", "/memory/import")]({"content-type": "application/x-www-form-urlencoded", ":root": str(root)}, body)
        self.assertEqual((code, back), (303, "/#memory"))
        self.assertEqual(sorted(w["via"] for w in store.audit(place) if w["op"] == "import"), ["panel", "panel"])
        self.assertEqual(panel.routes[("POST", "/memory/import")]({"content-type": "application/json", ":root": str(root)}, b'{"take": []}')[0], 409)
        self.assertEqual(Path(root / "CLAUDE.md").read_text(encoding="utf-8"), CLAUDE_MD)


if __name__ == "__main__":
    import unittest

    unittest.main()
