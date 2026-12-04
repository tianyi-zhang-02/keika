"""The panel: its object and its section built and checked with no shell; its routes called as the shell calls them;
and, where keika-review is installed or its checkout is named by `KEIKA_REVIEW`, hosted by the real service."""

import importlib
import json
import os
import re
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from helpers import CODE, FakeDoor, Home, claude_transcript, well_nested, write

from keika_memory import distill, panel, places, store


def post(root, route, fields, json_body=False):
    """What the shell hands a route: the headers in lower case with `:root`, and the body."""
    if json_body:
        headers, body = {"content-type": "application/json"}, json.dumps(fields).encode()
    else:
        headers, body = {"content-type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode(fields).encode()
    return panel.routes[("POST", route)]({**headers, ":root": str(root)}, body)


class Section(Home):
    def setUp(self):
        super().setUp()
        self.a = self.repo("a", {"src/app.py": CODE, "src/old.py": CODE})
        self.b = self.repo("b")
        self.projects([(self.a, "web"), (self.b, "web")])

    def test_off_and_empty_it_is_not_on_the_page(self):
        doc = panel.data(self.a, {})
        self.assertFalse(panel.shown(doc))
        self.assertEqual((doc["kind"], doc["mode"], doc["audit"]), ("memory", "off", []))
        store.add(places.place(self.a), "project", "fact", "One.")
        self.assertTrue(panel.shown(panel.data(self.a, {})), "an entry of its own shows it, off as it is")
        self.assertFalse(panel.shown(panel.data(self.b, {})))
        store.switch(places.place(self.b), "use")
        self.assertTrue(panel.shown(panel.data(self.b, {})))

    def test_refused_arguments(self):
        for query, said in (({"kind": ["rumour"]}, "`kind`"), ({"level": ["team"]}, "`level`")):
            with self.subTest(query=query), self.assertRaisesRegex(ValueError, said):
                panel.data(self.a, query)
        self.assertEqual([g["level"] for g in panel.data(self.a, {"level": ["person"]})["levels"]], ["person"])

    def test_tabs_by_kind_what_replaced_what_and_the_audit(self):
        place = places.place(self.a)
        store.switch(place, "learn")
        held = store.add(place, "project", "decision", "Pages <never> load from the network & say so.", ["src/app.py:2-3"])
        edited = store.add(place, "module", "convention", "Each product has its own home.", ["src/app.py:10"], agent="claude", model="m-1", session="s-1", via="hook")
        gone = store.add(place, "person", "fact", "Old code.", ["src/old.py"])
        old = store.add(place, "project", "lesson", "First wording.")
        new = store.correct(old["id"], "Second wording.")
        (self.a / "src/old.py").unlink()
        write(self.a, {"src/app.py": CODE.replace("line 10\n", "line ten\n")})
        doc = panel.data(self.a, {})
        html = panel.section(doc)
        self.assertTrue(well_nested(html), html)
        self.assertIn('Memory: <b class="n">4</b> entries for a</h2>', html)
        self.assertIn("It is in the module web, with b.", html)
        self.assertIn("1 entry not given to agents", html)
        for tab, n in (("all", 4), ("convention", 1), ("decision", 1), ("fact", 1), ("lesson", 1), ("preference", 0), ("reference", 0), ("replaced", 1), ("audit", 6)):
            self.assertRegex(html, rf'<label for="mem-tab-{tab}" class="mem-tl[^"]*">\w+ <b>{n}</b></label>', tab)
        self.assertIn("Pages &lt;never&gt; load from the network &amp; say so.", html)
        self.assertNotIn("<never>", html)
        self.assertIn(f'id="mem-e-{held["id"]}"', html)
        self.assertIn(f'class="mem-e mem-changed mem-k-convention" id="mem-e-{edited["id"]}"', html)
        self.assertIn(f'class="mem-e mem-gone mem-k-fact" id="mem-e-{gone["id"]}"', html)
        self.assertIn("Changed: src/app.py:10, which it rests on, changed since", html)
        self.assertIn("claude (m-1)", html)
        self.assertIn("through a hook", html)
        self.assertIn("Not given to agents: src/old.py, which it rests on, is gone.", html)
        self.assertIn(f'id="mem-v-{old["id"]}"', html)
        self.assertIn(f'Replaced by <a href="#mem-e-{new["id"]}">{new["id"]}</a>', html)
        self.assertIn(f'Forget {new["id"]} and 1 earlier version', html)
        self.assertIn("<td>off to use and learn</td>", html)
        self.assertEqual(len(re.findall(r'<form [^>]*method="post"', html)), 2 * 4 + 2, "a correct and a forget for each entry of now, an add and the switch")
        self.assertEqual(set(re.findall(r'action="([^"]+)"', html)), {"/memory/correct", "/memory/forget", "/memory/add", "/memory/switch"})
        self.assertNotIn("token", html, "the shell puts the token in; the panel draws none")
        self.assertEqual(len(re.findall(r'\bid="([^"]+)"', html)), len(set(re.findall(r'\bid="([^"]+)"', html))), "every id once")
        self.assertIn(f'class="mem-e mem-holds mem-k-decision" id="mem-e-{held["id"]}"', html)
        self.assertIn('<p class="cap mem-none mem-none-preference">None of this kind yet.</p>', html)
        self.assertNotIn("mem-none-decision", html)
        for t in ("replaced", "audit"):
            self.assertIn(f"#mem-tab-{t}:checked~#mem-p-{t}{{display:block}}", panel.style)
        for k in store.KINDS:
            self.assertIn(f"#mem-tab-{k}:checked~.mem-pl .mem-e:not(.mem-k-{k}){{display:none}}", panel.style)
            self.assertIn(f"#mem-tab-{k}:checked~.mem-pl", panel.style)
        self.assertIn('<option value="module">the module web&#x27;s, shared with its projects</option>', html)
        alone = self.repo("alone")
        self.assertNotIn('value="module"', panel.section(panel.data(alone, {})), "a project in no module is offered no module")


class Routes(Home):
    def setUp(self):
        super().setUp()
        self.a = self.repo("a")
        self.projects([(self.a, "web")])

    def test_a_form_writes_and_goes_back(self):
        code, kind, back = post(self.a, "/memory/add", {"text": "From the page.", "kind": "decision", "level": "module", "files": "src/app.py:3-4\n\nsrc/app.py\n", "back": "/#memory"})
        self.assertEqual((code, kind, back), (303, "", "/#memory"))
        [e] = store.entries(places.place(self.a))
        self.assertEqual((e["level"], e["module"], e["kind"], e["source"]["via"], e["source"]["agent"]), ("module", "web", "decision", "panel", "person"))
        self.assertEqual([f["start"] for f in e["source"]["files"]], [3, None])
        self.assertEqual(post(self.a, "/memory/correct", {"id": e["id"], "text": "From the page, again.", "kind": "fact", "back": "/#memory"})[0], 303)
        [now] = store.entries(places.place(self.a))
        self.assertEqual((now["text"], now["kind"], now["replaces"], now["source"]["via"]), ("From the page, again.", "fact", e["id"], "panel"))
        self.assertEqual(post(self.a, "/memory/switch", {"to": "use", "back": "/#memory"})[0], 303)
        self.assertEqual(store.mode(places.place(self.a)), "use")
        self.assertEqual(post(self.a, "/memory/forget", {"id": now["id"], "back": "/#memory"})[0], 303)
        self.assertEqual(store.entries(places.place(self.a), replaced=True), [])
        self.assertEqual([(w["op"], w["via"]) for w in store.audit()], [("forget", "panel"), ("switch", "panel"), ("correct", "panel"), ("add", "panel")])

    def test_a_program_gets_json(self):
        code, kind, text = post(self.a, "/memory/add", {"text": "From a program.", "kind": "fact", "files": ["src/app.py:1"]}, json_body=True)
        self.assertEqual((code, kind), (200, "application/json; charset=utf-8"))
        made = json.loads(text)
        self.assertEqual((made["text"], made["source"]["files"][0]["path"]), ("From a program.", "src/app.py"))
        code, _, text = post(self.a, "/memory/forget", {"id": made["id"]}, json_body=True)
        self.assertEqual((code, json.loads(text)), (200, {"forgot": [made["id"]]}))

    def test_what_is_refused(self):
        code, kind, text = post(self.a, "/memory/add", {"text": "", "kind": "fact", "back": "/#memory"})
        self.assertEqual((code, kind), (409, "text/html; charset=utf-8"))
        self.assertIn("its text is empty", text)
        self.assertIn('<a href="/#memory">Back</a>', text)
        code, kind, text = post(self.a, "/memory/add", {"text": "x", "kind": "fact", "files": "../etc/passwd"})
        self.assertEqual((code, text.startswith("keika: ")), (409, True))
        self.assertIn("outside", text)
        self.assertEqual(post(self.a, "/memory/add", {"text": "x", "kind": "fact", "back": "https://elsewhere.example/"})[0], 400)
        self.assertEqual(post(self.a, "/memory/add", {"text": "x"})[0], 400)
        self.assertEqual(post(self.a, "/memory/forget", {"id": "abcd"})[0], 400)
        self.assertEqual(post(self.a, "/memory/switch", {"to": "on"})[0], 409)
        self.assertEqual(panel.routes[("POST", "/memory/add")]({"content-type": "application/json"}, b'{"text": "x", "kind": "fact"}')[0], 409, "no `:root`: no project")
        self.assertEqual(panel.routes[("POST", "/memory/add")]({"content-type": "application/json", ":root": str(self.a)}, b"[1]")[0], 400)
        self.assertEqual(store.entries(places.place(self.a)), [])


def _review():
    """keika-review, installed or from the checkout `KEIKA_REVIEW` names; None when it is in neither place."""
    try:
        return importlib.import_module("keika_review")
    except ImportError:
        given = os.environ.get("KEIKA_REVIEW")
        if not given or not (Path(given) / "keika_review" / "__init__.py").is_file():
            return None
        sys.path.insert(0, given)
        return importlib.import_module("keika_review")


@unittest.skipUnless(_review(), "keika-review is not installed and KEIKA_REVIEW names no checkout of it")
class Hosted(Home):
    """The panel on the real service: on its page, its JSON, and its forms through the shell's door."""

    def setUp(self):
        super().setUp()
        from keika_review import app, panels

        self.assertIsNone(panels.check(panel, set()))
        self.root = self.repo("hosted")
        self.projects([(self.root, "web")])
        store.add(places.place(self.root), "project", "fact", "Hosted.", ["src/app.py:2"])
        self.served = app.App(self.root, port=0, use_cache=False, hosted=[panel])
        self.served.start()
        self.addCleanup(self.served.stop)

    def open(self, path, data=None, headers=None):
        request = urllib.request.Request(self.served.url.rstrip("/") + path, data=data, headers=headers or {})

        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        try:
            with urllib.request.build_opener(Stay).open(request, timeout=60) as answer:
                return answer.status, answer.headers, answer.read().decode()
        except urllib.error.HTTPError as answer:
            with answer:
                return answer.code, answer.headers, answer.read().decode()

    def test_on_the_page_and_through_the_door(self):
        code, _, page = self.open("/")
        self.assertEqual(code, 200)
        self.assertIn('id="memory"', page)
        self.assertIn("Memory: <b class=\"n\">1</b> entry for hosted", page)
        token = re.search(r'<meta name="keika-token" content="([^"]+)"', page).group(1)
        self.assertIn(f'name="token" value="{token}"', page, "the shell armed the panel's forms")
        code, _, text = self.open("/memory.json?kind=fact")
        self.assertEqual((code, json.loads(text)["levels"][0]["entries"][0]["text"]), (200, "Hosted."))
        self.assertEqual(self.open("/memory.json?kind=rumour")[0], 400)
        origin = self.served.url.rstrip("/")
        form = {"text": "Through the door.", "kind": "lesson", "back": "/#memory"}
        page_headers = {"Origin": origin, "Content-Type": "application/x-www-form-urlencoded"}
        code, _, _ = self.open("/memory/add", urllib.parse.urlencode(form).encode(), page_headers)
        self.assertEqual(code, 403, "from the page without its token")
        code, _, _ = self.open("/memory/add", urllib.parse.urlencode({**form, "token": "stale"}).encode(), page_headers)
        self.assertEqual(code, 403)
        code, _, _ = self.open("/memory/add", urllib.parse.urlencode(form).encode(), {**page_headers, "Origin": "http://elsewhere.example"})
        self.assertEqual(code, 403)
        code, headers, _ = self.open("/memory/add", urllib.parse.urlencode({**form, "token": token}).encode(), page_headers)
        self.assertEqual((code, headers["Location"]), (303, "/#memory"))
        self.assertEqual({e["text"] for e in store.entries(places.place(self.root))}, {"Hosted.", "Through the door."})
        _, _, page = self.open("/")
        self.assertIn("Memory: <b class=\"n\">2</b> entries for hosted", page)

    def test_ticked_items_are_imported_through_the_door(self):
        write(self.root, {"CLAUDE.md": "- The first rule of this project, offered.\n- The second rule of this project, offered.\n- The third rule, left unticked.\n"})
        offered = [o for o in panel.imports.offered(places.place(self.root)) if o["state"] == "new"]
        _, _, page = self.open("/")
        self.assertIn("Import from Claude Code and Codex (3 new)", page)
        token = re.search(r'<meta name="keika-token" content="([^"]+)"', page).group(1)
        headers = {"Origin": self.served.url.rstrip("/"), "Content-Type": "application/x-www-form-urlencoded"}
        body = urllib.parse.urlencode({"take": [offered[0]["id"], offered[1]["id"]], "back": "/#memory", "token": token}, doseq=True).encode()
        code, _, _ = self.open("/memory/import", body, headers)
        self.assertEqual(code, 303)
        texts = {e["text"] for e in store.entries(places.place(self.root))}
        self.assertEqual(texts, {"Hosted.", "The first rule of this project, offered.", "The second rule of this project, offered."})

    def test_what_waits_is_confirmed_through_the_door(self):
        door = FakeDoor(answer='[{"kind": "lesson", "text": "Waited on the page."}]')
        self.addCleanup(door.close)
        distill.distill(claude_transcript(self.tmp / "s.jsonl", [("user", "Something worth keeping.")]), places.place(self.root), door=door.url)
        [waiting] = panel.waiting.waiting(places.place(self.root))
        code, _, page = self.open("/")
        self.assertLess(page.index("Waiting for you"), page.index('name="mem-tab"'))
        token = re.search(r'<meta name="keika-token" content="([^"]+)"', page).group(1)
        headers = {"Origin": self.served.url.rstrip("/"), "Content-Type": "application/x-www-form-urlencoded"}
        code, _, _ = self.open("/memory/confirm", urllib.parse.urlencode({"id": waiting["id"], "back": "/#memory"}).encode(), headers)
        self.assertEqual(code, 403, "from the page without its token")
        code, _, _ = self.open("/memory/confirm", urllib.parse.urlencode({"id": waiting["id"], "back": "/#memory", "token": token}).encode(), headers)
        self.assertEqual(code, 303)
        self.assertIn("Waited on the page.", {e["text"] for e in store.entries(places.place(self.root))})


if __name__ == "__main__":
    unittest.main()
