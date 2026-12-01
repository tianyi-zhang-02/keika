"use strict";

// The panel's cards from the three JSON objects, in words and as HTML: the numbers are the objects' own, the
// sentences say what each number is, and the page wears the editor's colours only.

const test = require("node:test");
const assert = require("node:assert/strict");
const cards = require("../lib/cards");

const BRIEF = {
  change: { since: "origin/main", uncommitted: true, commits: [], files: 6, code_files: 4, lines: 186 },
  attention: { files: [{ path: "keika/cli.py", rank: 1 }, { path: "keika/brief.py", rank: 2 }], companions: [{ path: "docs/a.md" }, { path: "docs/b.md" }] },
  consequences: { counts: { info: 1, warn: 2, block: 0 } },
  people: { reviewers: [] },
  validation: { candidates: { count: 12 } },
};
const LANDED = { settings: { days: 30 }, summary: { changes: 8, fixed_after: 2, people: 1, code_lines: 4896, findings: { info: 3, warn: 1, block: 0 }, no_tests: 3 }, foretold: { companions: { untouched: 3 } } };
const SCAN = { summary: { files: 61, code_lines: 9000, orphans: { files: 1 }, reachability_coverage: { share_of_code: 92.4 } }, ownership: { available: true, no_active_owner: { files: 2 }, bus_factor: 1 } };

test("the change in hand: the files, the file to read first, who can look, the findings, the tests", () => {
  const card = cards.changeCard(BRIEF);
  assert.deepEqual([card.id, card.title, card.current, card.scope, card.number], ["brief", "This change", true, "uncommitted", 6]);
  assert.equal(card.after, "files changed, read keika/cli.py first");
  assert.equal(card.detail, "2 warn · no second reader · 2 companions untouched · 12 candidate tests");
  assert.equal(card.caption, "BRIEF · SINCE ORIGIN/MAIN");
  assert.equal(card.prompt, "Keika's brief of the change since origin/main: 6 files changed, read keika/cli.py first; 2 warn, no second reader, 2 companions untouched, 12 candidate tests. Run `keika brief --since origin/main` for the page and deal with its warn and block findings before handing the change over.");
  const committed = cards.changeCard({ ...BRIEF, change: { ...BRIEF.change, commits: [{ sha: "a" }], files: 1 }, people: { reviewers: [{ name: "B" }, { name: "C" }] }, consequences: { counts: { block: 1, warn: 0 } } });
  assert.deepEqual([committed.scope, committed.number, committed.after], ["vs origin/main", 1, "file changed, read keika/cli.py first"]);
  assert.equal(committed.detail, "1 block · 2 can look · 2 companions untouched · 12 candidate tests");
  const clean = cards.changeCard({ change: { since: "main", files: 0 } });
  assert.deepEqual([clean.number, clean.after, clean.detail, clean.prompt], [0, "files changed since main: nothing in hand", "", "Keika finds no change since main."]);
  assert.equal(cards.changeCard({}).scope, "vs the default branch");
});

test("what landed: the changes, the fixes that followed, the people and the lines", () => {
  const card = cards.landedCard(LANDED);
  assert.deepEqual([card.id, card.title, card.current, card.scope, card.number], ["landed", "Landed", false, "30 days", 8]);
  assert.equal(card.after, "changes landed, 2 followed by a fix");
  assert.equal(card.detail, "1 person · 4,896 lines · 1 warn · 3 without tests · 3 companions untouched");
  assert.equal(card.caption, "LANDED · 30 DAYS");
  assert.match(card.prompt, /^Keika's landed page for the last 30 days: 8 changes, 2 followed by a fix; 1 person, 4,896 lines/);
  const quiet = cards.landedCard({ settings: { days: 7 }, summary: { changes: 0, people: 0 } });
  assert.deepEqual([quiet.scope, quiet.number, quiet.after, quiet.detail], ["7 days", 0, "changes landed in 7 days", "0 people"]);
});

test("the system: the files with no active owner, those nothing reaches, the bus factor; without history, the orphans", () => {
  const card = cards.systemCard(SCAN);
  assert.deepEqual([card.id, card.title, card.current, card.scope, card.number], ["scan", "The system", false, "61 files · 9,000 lines", 2]);
  assert.equal(card.after, "files with no active owner");
  assert.equal(card.detail, "1 nothing reaches · bus factor 1 · 92.4% of the code analysed");
  assert.equal(card.caption, "SCAN");
  assert.match(card.prompt, /^Keika's scan of the repository: 2 files with no active owner; 1 nothing reaches, bus factor 1/);
  const plain = cards.systemCard({ summary: { files: 3, orphans: { files: 1 } }, ownership: { available: false } });
  assert.deepEqual([plain.scope, plain.number, plain.after, plain.detail], ["3 files", 1, "file nothing reaches", "no usable history"]);
});

test("the three cards follow what the server answered: asking, answered, or why not", () => {
  const now = 1_000_000_000_000;
  const [asking] = cards.cards({}, now);
  assert.deepEqual([asking.id, asking.loading, asking.caption, asking.current], ["brief", true, "KEIKA BRIEF", true]);
  const [, landed, scan] = cards.cards({ landed: { json: LANDED, at: now - 120_000 }, scan: { error: "`.` is not a root this server was started with", at: now - 3_600_000 } }, now);
  assert.equal(landed.caption, "LANDED · 30 DAYS · 2 min ago");
  assert.deepEqual([scan.error, scan.caption], ["`.` is not a root this server was started with", "KEIKA SCAN · 1 h ago"]);
  assert.deepEqual([cards.when(now, now), cards.when(now - 90_000, now), cards.when(now - 5 * 3_600_000, now), cards.when(now - 3 * 86_400_000, now), cards.when(undefined, now)], ["just now", "2 min ago", "5 h ago", "3 d ago", ""]);
});

test("the HTML carries the policy, the editor's colours only, the cards' words escaped, and the three actions", () => {
  const now = Date.now();
  const html = cards.render({ folder: "repo <1>", several: true, nonce: "n0nce", cards: cards.cards({ brief: { json: { ...BRIEF, attention: { files: [{ path: "a/<b>.py" }] } }, at: now }, landed: { json: LANDED, at: now }, scan: {} }, now) });
  assert.match(html, /^<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-n0nce'; script-src 'nonce-n0nce';">/);
  assert.ok(html.includes('<style nonce="n0nce">') && html.includes('<script nonce="n0nce">'));
  assert.ok(html.includes("repo &lt;1&gt;") && html.includes("read a/&lt;b&gt;.py first") && !html.includes("<b>.py"));
  assert.doesNotMatch(html.replace(/<style[\s\S]*?<\/style>/, ""), /#[0-9a-f]{3,6}\b|rgb\(/i);
  assert.ok(/var\(--vscode-[a-zA-Z-]+\)/.test(html) && !/#[0-9a-f]{6}/i.test(html.match(/<style[\s\S]*?<\/style>/)[0]));
  assert.equal((html.match(/data-act="open"/g) || []).length, 2);
  assert.equal((html.match(/data-act="copy"/g) || []).length, 2);
  assert.equal((html.match(/data-act="refresh"/g) || []).length, 2); // the header's, and the unanswered card's "Ask again"
  assert.ok(html.includes('<span class="dot" aria-label="now"></span>This change'));
  assert.equal((html.match(/class="dot"/g) || []).length, 1); // only the current moment
  assert.ok(html.includes("Keika could not answer: no answer"));
  assert.ok(html.includes("prefers-reduced-motion"));
  const none = cards.render({ folder: null, nonce: "x", cards: [] });
  assert.ok(none.includes("Open a folder of a repository") && !none.includes('data-act="'));
});
