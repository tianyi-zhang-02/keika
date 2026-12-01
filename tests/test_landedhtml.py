"""`keika/landedhtml.py`: the landed result as one offline page, the figures first."""

import contextlib
import io
import unittest
from datetime import date
from html.parser import HTMLParser

from test_landed import Branch
from keika import landed, landedhtml
from keika.cli import main


class Nesting(HTMLParser):
    """Keeps the stack of open elements, so a stray or missing tag fails a test."""

    VOID = {"meta", "br", "link"}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.wrong = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.wrong.append((tag, self.stack[-3:]))


class PageTest(Branch):
    def page(self, limit=landed.LISTED, days=60, **kw):
        result = landed.compute(self.root, self.cfg, days=days, now=self.now, **kw)
        return result, landedhtml.render(result, limit)

    def test_the_page_is_one_offline_file_carrying_the_result(self):
        result, page = self.page()
        self.assertTrue(page.startswith("<!doctype html>"))
        nesting = Nesting()
        nesting.feed(page)
        nesting.close()
        self.assertEqual((nesting.wrong, nesting.stack), ([], []))
        self.assertNotIn("http", page)  # no font, script, image or link outside the file
        self.assertEqual(page.count("@"), page.count("@media"))  # nobody's address, anywhere
        self.assertIn("<title>What landed: " + self.root.name + "</title>", page)
        self.assertIn('<h1><b class="n">6</b> changes landed on <code>HEAD</code> in 60 days, <b class="n">2</b> followed by a fix.</h1>', page)
        # the headline figures
        self.assertIn('<div class="label">Changes</div><div class="value">6</div><div class="note">3 pull requests, 3 other commits', page)
        self.assertIn('<div class="label">People</div><div class="value">3</div><div class="note">brought them, and 1 bot</div>', page)
        self.assertIn('<div class="label">Asked for attention</div><div class="value">1</div><div class="note">carried a block or warn finding as they landed: 1 block, 1 warn</div>', page)
        self.assertIn('<div class="label">No test touched</div><div class="value">3</div>', page)
        self.assertIn('<div class="label">Outcome known</div><div class="value">4</div><div class="note">2 were followed by a fix within 30 days, 1 reverted; 2 are too recent</div>', page)
        # the whole result is in the page as text
        self.assertIn('<details id="json"><summary>The full result as JSON</summary><pre>{', page)
        self.assertIn('&quot;kind&quot;: &quot;landed&quot;', page)
        self.assertIn("4 of 6 changes evaluated in this run, 2 read from the cache" if result["meta"]["analysis"]["from_cache"] == 2 else f'{result["meta"]["analysis"]["evaluated"]} of 6 changes evaluated in this run', page)

    def test_each_section_opens_with_a_sentence_and_closes_with_the_line_that_names_its_evidence(self):
        result, page = self.page()
        self.assertRegex(page, r'<h2><b class="n">1</b> change landed on \d{4}-\d{2}-\d{2}, the busiest day; <b class="n">[\d,]+</b> lines of code on \d{4}-\d{2}-\d{2}\.</h2>')
        self.assertIn('<h2><b class="n">3</b> people and <b class="n">1</b> bot brought them, Alice Adams the most with <b class="n">3</b> changes.</h2>', page)
        self.assertIn('<h2><b class="n">1</b> change carried a block or warn finding as it landed; <b class="n">1</b> was followed by a fix, against <b class="n">1</b> of <b class="n">3</b> without one.</h2>', page)
        self.assertIn('<h2><b class="n">6</b> changes, newest first; <b class="n">1</b> carried a block or warn finding as they landed, <b class="n">3</b> touched no test.</h2>', page)
        lines = [l[l.index('<p class="src">') + len('<p class="src">'):] for l in page.split('</p>') if '<p class="src">' in l]
        r = result["range"]
        self.assertEqual(lines, [
            f"keika landed --days 60 · first-parent line of HEAD · {r['first']} to {r['last']} · a fix or revert within 30 days counts as the outcome",
            f"keika landed --days 60 · first-parent line of HEAD · {r['first']} to {r['last']} · per day",
            "keika landed --days 60 · per person, ordered by changes brought · bots last",
            "keika landed --days 60 · changes whose 30-day window has closed · outcome: a fix or revert commit touching the changed files",
            "keika landed --days 60 · check at each landing · fix window 30 days · newest first",
        ])
        self.assertEqual(page.count('<b class="n">') + page.count('<b class="lab"'), page.count('</b>'))  # every number in a sentence is one of these; the charts label a column each
        _, page = self.page(window=100, branch="HEAD")
        self.assertIn('<h2>No outcome is known yet: the 100-day window after the oldest change is still open.</h2>', page)
        self.assertIn("keika landed --days 60 --window 100 · changes whose 100-day window has closed", page)
        self.assertNotIn('class="tile" style', page)

    def test_when_they_landed_is_two_column_charts_and_their_table(self):
        result, page = self.page()
        self.assertIn("<h3>Changes per day</h3>", page)
        self.assertIn("<h3>Lines of code per day</h3>", page)
        self.assertEqual(page.count('<div class="slot"'), 2 * 43)  # 43 days from Bob's #12 to Alice's #14, in each chart
        self.assertEqual(page.count('<i class="colbar"'), 6 + 5)  # a column where a change landed; the bot's day has no code lines
        self.assertEqual(page.count('<b class="lab"'), 2)  # the tallest column of each chart is labelled
        self.assertEqual(page.count('<small class="xl"'), 2 * 6)  # a date every eighth day; the last day is too close to the sixth date for one of its own
        by_day = {c["when"]: c for c in result["changes"]}
        largest = max(result["changes"], key=lambda c: c["files"]["lines"])
        self.assertIn(f'<p class="cap">Most on {largest["when"]}: {largest["files"]["lines"]} lines in 1 change.</p>', page)
        self.assertIn("<summary>As a table</summary>", page)
        for when, c in by_day.items():
            self.assertIn(f'<tr><td class="when">{when}</td><td class="num">1</td><td class="num">{c["files"]["lines"]}</td></tr>', page)
        merge = next(c for c in result["changes"] if c["pull"] == 13)
        self.assertIn(f'data-tip="{merge["when"]}&#10;1 change&#10;#13 Remove util"', page)
        # a long range is drawn per week
        _, page = self.page(days=250)
        self.assertIn("<h3>Changes per week</h3>", page)
        self.assertIn("week of ", page)
        self.assertIn('<span class="sub">unavailable</span>', page)  # the first commit has no base to compare with

    def test_who_brought_them_is_review_demand_with_bars(self):
        _, page = self.page()
        self.assertIn("Review demand, not a leaderboard: ordered by changes brought, bots last.", page)
        rows = page.split("<tbody>")[2].split("</tbody>")[0].split("<tr>")[1:]
        self.assertEqual([r.split("</td>")[0][4:].split(" <span")[0] for r in rows], ["Alice Adams", "Carol Chen", "Bob Brown", "dependabot[bot]"])
        bob = rows[2]
        self.assertIn('<span class="hbar" style="width:33.3%"></span></span>1</td>', bob)  # one change against Alice's three
        self.assertIn('<span class="chip"><code>pkg</code> 2</span>', bob)
        self.assertIn('<td class="num">0</td><td class="num">1</td>', bob)  # no finding, no test touched
        self.assertIn('<span style="width:100.0%"></span></span>2 <span class="sub">(100%)</span>', bob)  # both lines outside the code he had maintained
        self.assertIn('data-tip="2 of 2 lines, in 1 file"', bob)
        self.assertIn('dependabot[bot] <span class="sub">(bot)</span>', rows[3])
        self.assertIn('<span class="sub">unknown</span>', rows[3])

    def test_what_each_finding_kind_foretold_is_a_pair_of_bars_per_kind(self):
        _, page = self.page()
        self.assertIn('<i class="f"></i>followed by a fix</span><span><i class="r"></i>not followed by one</span>', page)
        self.assertIn('<div class="name"><code>dangling-import</code> <span class="sev block">block</span> <span class="sub">(few: under 5)</span></div>', page)
        self.assertIn('<span class="who">carried it</span><div class="bar" style="width:33.3%" data-tip="carried it: 1 change, 1 of 1 followed by a fix"', page)
        self.assertIn('<span class="seg fixed end" style="flex:1"></span></div><span class="fig">1 of 1 followed by a fix</span>', page)
        self.assertIn('<span class="who">did not</span><div class="bar" style="width:100.0%" data-tip="did not: 3 changes, 1 of 3 followed by a fix"', page)
        self.assertIn('<span class="seg fixed" style="flex:1"></span><span class="seg rest end" style="flex:2"></span>', page)
        self.assertIn('<div class="name">any block or warn <span class="sub">(few: under 5)</span></div>', page)
        self.assertIn("Fewer than 5 changes carry any one kind: the counts say little yet.", page)
        self.assertIn('<span style="width:66.7%"></span></div><p class="cap">Of the 3 companions that 2 changes left untouched, 2 were touched within 30 days after.</p>', page)
        # while every window is open there is nothing to compare, and the page says so instead of drawing an empty chart
        _, page = self.page(window=100)
        self.assertIn("No change that touched code is old enough: its outcome is known once 100 days have passed.", page)
        self.assertIn("the 100-day window after the oldest is still open", page)
        self.assertNotIn('<div class="pairs">', page)

    def test_the_changes_newest_first_with_their_evidence_folded_away(self):
        result, page = self.page()
        rows = page.split("<tbody>")[3].split("</tbody>")[0].split("<tr>")[1:]
        self.assertEqual(len(rows), 6)
        greet, bump, revert, merge, fix, speed = rows
        self.assertIn('<span class="title">#14 Add greeting</span>', greet)
        self.assertIn("3 code files +9 −1, 3 definitions", greet)
        self.assertIn('<span class="sub">too recent</span>', greet)
        self.assertIn('dependabot[bot] <span class="sub">(bot)</span>', bump)
        self.assertIn('<span class="sub">-</span>', bump)  # no code, nothing judged
        self.assertIn("<code>" + result["changes"][2]["sha"] + "</code> Revert", revert)
        self.assertIn('<span class="title">#13 Remove util</span><div class="sub">from carol/feature</div>', merge)
        self.assertIn('<span class="sev block">block</span> <code>dangling-import</code><br><span class="sev warn">warn</span> <code>new-orphan</code>', merge)
        self.assertIn('<span class="after rev">reverted ' + result["changes"][2]["when"] + "</span><br>", merge)
        self.assertIn("<code>pkg/new_orphan.py</code>", merge)
        self.assertIn("Carol Chen (2 commits); merged by Alice Adams</li><li>Reviewed-by: Dana Doe</li>", merge)
        self.assertIn("<code>pkg/app.py</code> usually changes with", merge) if "usually changes with" in merge else None
        self.assertIn('<span class="title">#12 Speed up run</span>', speed)
        self.assertIn("no test", speed)
        self.assertIn('<span class="after fix">fixed ' + fix.split('<td class="when">')[1][:10] + "</span>: <code>pkg/core.py</code><br>1 companion touched after", speed)
        self.assertIn("<summary>Evidence</summary><ul><li><code>pkg/core.py</code>: changed run</li><li><code>CHANGELOG.md</code> usually changes with <code>pkg/core.py</code> 4 of 4; untouched</li>", speed)
        # the rest fold away under a counted disclosure, in order
        _, page = self.page(limit=2)
        self.assertIn('<details class="more"><summary>4 more, older (6 in all)</summary>', page)
        self.assertEqual(page.count('<span class="title">'), 6)

    def test_nothing_landed(self):
        _, page = self.page(days=1)
        self.assertIn('<h1>Nothing landed on <code>HEAD</code> in 1 day.</h1>', page)
        self.assertIn('<p class="src">keika landed --days 1 · first-parent line of HEAD</p>', page)
        self.assertNotIn('class="slot"', page)
        self.assertIn("<h2>Read this with care</h2>", page)


class CommandTest(Branch):
    def test_html_from_the_command_line(self):
        out = self.root.parent / (self.root.name + "-landed.html")
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = main(["landed", "--repo", str(self.root), "--days", "60", "--format", "html", "--limit", "1", "--out", str(out)])
        self.assertEqual(code, 0)
        page = out.read_text(encoding="utf-8")
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertIn("<summary>5 more, older (6 in all)</summary>", page)
        self.assertEqual(page.count("@"), page.count("@media"))


if __name__ == "__main__":
    unittest.main()
