// The panel's three cards, one per moment, in words and as HTML, from the JSON of `keika brief`, `keika landed`
// and `keika scan`: a heavy number, the rest of its sentence, one line of detail, and a caption that names the
// command and when it was asked. Every number is one of those objects' own; nothing is computed here. The HTML
// wears the editor's theme (its colour variables only), carries a content security policy with a nonce, and has
// one piece of motion: a thin line while a card is being asked.

"use strict";

const PAGES = ["brief", "landed", "scan"];
const TITLES = { brief: "This change", landed: "Landed", scan: "The system" };
const COMMANDS = { brief: "keika brief", landed: "keika landed", scan: "keika scan" };

function many(n, one, several) {
  return `${n} ${n === 1 ? one : several || `${one}s`}`;
}

function group(n) {
  return typeof n === "number" ? n.toLocaleString("en-US") : String(n);
}

/** "just now", "2 min ago", "1 h ago", "3 d ago": when a card was asked, against now. */
function when(at, now) {
  if (typeof at !== "number") return "";
  const s = Math.max(0, Math.round((now - at) / 1000));
  if (s < 45) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 36) return `${h} h ago`;
  return `${Math.round(h / 24)} d ago`;
}

function findings(counts) {
  if (!counts) return null;
  const parts = [];
  if (counts.block > 0) parts.push(`${counts.block} block`);
  if (counts.warn > 0) parts.push(`${counts.warn} warn`);
  return parts.length ? parts.join(" · ") : null;
}

/** The change in hand, from the brief. */
function changeCard(brief) {
  const change = brief.change || {};
  const since = typeof change.since === "string" && change.since ? change.since : "the default branch";
  const files = typeof change.files === "number" ? change.files : 0;
  const first = brief.attention && Array.isArray(brief.attention.files) && brief.attention.files[0] ? brief.attention.files[0].path : null;
  const detail = [];
  const found = findings(brief.consequences && brief.consequences.counts);
  if (found) detail.push(found);
  const people = brief.people || {};
  if (files) {
    const reviewers = Array.isArray(people.reviewers) ? people.reviewers.length : 0;
    detail.push(reviewers ? `${reviewers} can look` : "no second reader");
  }
  const companions = brief.attention && Array.isArray(brief.attention.companions) ? brief.attention.companions.length : 0;
  if (companions) detail.push(`${many(companions, "companion")} untouched`);
  const candidates = brief.validation && brief.validation.candidates ? brief.validation.candidates.count : 0;
  if (candidates) detail.push(`${many(candidates, "candidate test")}`);
  const after = files ? `${files === 1 ? "file" : "files"} changed${first ? `, read ${first} first` : ""}` : `files changed since ${since}: nothing in hand`;
  return {
    id: "brief",
    title: TITLES.brief,
    current: true,
    scope: change.uncommitted && !(Array.isArray(change.commits) && change.commits.length) ? "uncommitted" : `vs ${since}`,
    number: files,
    after,
    detail: detail.join(" · "),
    caption: `BRIEF · SINCE ${since.toUpperCase()}`,
    prompt: files ? `Keika's brief of the change since ${since}: ${many(files, "file")} changed${first ? `, read ${first} first` : ""}${detail.length ? `; ${detail.join(", ")}` : ""}. Run \`keika brief --since ${since}\` for the page and deal with its warn and block findings before handing the change over.` : `Keika finds no change since ${since}.`,
  };
}

/** What landed on the branch, from `landed`. */
function landedCard(landed) {
  const summary = landed.summary || {};
  const days = landed.settings && typeof landed.settings.days === "number" ? landed.settings.days : 30;
  const changes = typeof summary.changes === "number" ? summary.changes : 0;
  const fixed = typeof summary.fixed_after === "number" ? summary.fixed_after : 0;
  const detail = [];
  if (typeof summary.people === "number") detail.push(many(summary.people, "person", "people"));
  if (typeof summary.code_lines === "number") detail.push(`${group(summary.code_lines)} lines`);
  const found = findings(summary.findings);
  if (found) detail.push(found);
  if (summary.no_tests > 0) detail.push(`${summary.no_tests} without tests`);
  const untouched = landed.foretold && landed.foretold.companions ? landed.foretold.companions.untouched : 0;
  if (untouched > 0) detail.push(`${many(untouched, "companion")} untouched`);
  return {
    id: "landed",
    title: TITLES.landed,
    current: false,
    scope: `${days} days`,
    number: changes,
    after: changes ? `${changes === 1 ? "change" : "changes"} landed, ${fixed} followed by a fix` : `changes landed in ${days} days`,
    detail: detail.join(" · "),
    caption: `LANDED · ${days} DAYS`,
    prompt: `Keika's landed page for the last ${days} days: ${many(changes, "change")}, ${fixed} followed by a fix${detail.length ? `; ${detail.join(", ")}` : ""}. Run \`keika landed --days ${days}\` and look first at the changes whose findings were followed by a fix.`,
  };
}

/** The system itself, from `scan`. */
function systemCard(scan) {
  const summary = scan.summary || {};
  const ownership = scan.ownership || {};
  const owned = ownership.available !== false && ownership.no_active_owner;
  const orphans = summary.orphans ? summary.orphans.files : 0;
  const number = owned ? ownership.no_active_owner.files : orphans;
  const after = owned ? `${number === 1 ? "file" : "files"} with no active owner` : `${number === 1 ? "file" : "files"} nothing reaches`;
  const detail = [];
  if (owned) detail.push(`${orphans} nothing reaches`);
  if (owned && typeof ownership.bus_factor === "number") detail.push(`bus factor ${ownership.bus_factor}`);
  if (summary.reachability_coverage && typeof summary.reachability_coverage.share_of_code === "number") detail.push(`${summary.reachability_coverage.share_of_code}% of the code analysed`);
  if (!owned) detail.push("no usable history");
  return {
    id: "scan",
    title: TITLES.scan,
    current: false,
    scope: `${many(typeof summary.files === "number" ? summary.files : 0, "file")}${typeof summary.code_lines === "number" ? ` · ${group(summary.code_lines)} lines` : ""}`,
    number,
    after,
    detail: detail.join(" · "),
    caption: "SCAN",
    prompt: `Keika's scan of the repository: ${many(number, "file")} ${owned ? "with no active owner" : "nothing reaches"}${detail.length ? `; ${detail.join(", ")}` : ""}. Run \`keika scan .\` and \`keika why <file>\` for the evidence before touching any of them.`,
  };
}

const BUILD = { brief: changeCard, landed: landedCard, scan: systemCard };

/**
 * The three cards from what the server answered: `results` maps a page to `{json, at}` when it answered,
 * `{error, at}` when it could not, and nothing while it is being asked.
 */
function cards(results, now) {
  return PAGES.map((id) => {
    const got = results[id];
    if (!got) return { id, title: TITLES[id], current: id === "brief", loading: true, caption: COMMANDS[id].toUpperCase() };
    if (got.error || !got.json) return { id, title: TITLES[id], current: id === "brief", error: got.error || "no answer", caption: `${COMMANDS[id].toUpperCase()} · ${when(got.at, now)}` };
    const card = BUILD[id](got.json);
    card.caption = `${card.caption} · ${when(got.at, now)}`.replace(/ · $/, "");
    return card;
  });
}

function escape(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

const STYLE = `
:root { color-scheme: light dark; }
body { margin: 0; padding: 8px 12px 16px; font-family: var(--vscode-font-family); font-size: var(--vscode-font-size, 13px); color: var(--vscode-foreground); background: var(--vscode-sideBar-background); }
header { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; padding: 4px 0 6px; }
header .mark { font-size: 10px; font-weight: 600; letter-spacing: .14em; color: var(--vscode-descriptionForeground); }
header .folder { font-size: 11px; color: var(--vscode-descriptionForeground); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
header .links { display: flex; gap: 10px; flex: none; }
.card { position: relative; padding: 12px 0 14px; border-bottom: 1px solid var(--vscode-sideBarSectionHeader-border, var(--vscode-editorWidget-border, rgba(128,128,128,.35))); }
.card:last-of-type { border-bottom: 0; }
.head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.title { font-weight: 600; display: flex; align-items: center; gap: 6px; min-width: 0; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--vscode-focusBorder); flex: none; }
.scope { font-size: 11px; color: var(--vscode-descriptionForeground); white-space: nowrap; }
.line { margin-top: 6px; display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.number { font-size: 32px; line-height: 1; font-weight: 700; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.after { min-width: 0; overflow-wrap: anywhere; }
.detail { margin-top: 6px; font-size: 12px; color: var(--vscode-descriptionForeground); overflow-wrap: anywhere; }
.caption { margin-top: 8px; font-family: var(--vscode-editor-font-family, monospace); font-size: 10px; letter-spacing: .08em; color: var(--vscode-descriptionForeground); }
.actions { margin-top: 8px; display: flex; gap: 12px; font-size: 12px; }
.actions a, header a { color: var(--vscode-textLink-foreground); text-decoration: none; cursor: pointer; }
.actions a:hover, header a:hover { text-decoration: underline; }
a:focus-visible { outline: 1px solid var(--vscode-focusBorder); outline-offset: 2px; }
.muted { color: var(--vscode-descriptionForeground); }
.card.loading::before { content: ""; position: absolute; top: 0; left: 0; height: 1px; width: 40%; background: var(--vscode-progressBar-background, var(--vscode-focusBorder)); animation: sweep 1.2s ease-in-out infinite; }
@keyframes sweep { from { transform: translateX(-100%); } to { transform: translateX(250%); } }
@media (prefers-reduced-motion: reduce) { .card.loading::before { animation: none; width: 100%; opacity: .5; } }
@media (max-width: 260px) { .number { font-size: 28px; } .head { flex-wrap: wrap; } }
`;

const SCRIPT = `
(function () {
  var vscode = acquireVsCodeApi();
  document.addEventListener("click", function (event) {
    var el = event.target.closest("[data-act]");
    if (!el) return;
    event.preventDefault();
    vscode.postMessage({ act: el.dataset.act, page: el.dataset.page || null, text: el.dataset.text || null });
  });
})();
`;

function cardHtml(card) {
  const head = `<div class="head"><span class="title">${card.current ? '<span class="dot" aria-label="now"></span>' : ""}${escape(card.title)}</span>${card.scope ? `<span class="scope">${escape(card.scope)}</span>` : ""}</div>`;
  if (card.loading) return `<section class="card loading" data-page="${card.id}">${head}<div class="detail muted">asking…</div><div class="caption">${escape(card.caption)}</div></section>`;
  if (card.error) return `<section class="card" data-page="${card.id}">${head}<div class="detail">Keika could not answer: ${escape(card.error)}</div><div class="caption">${escape(card.caption)}</div><div class="actions"><a href="#" data-act="refresh">Ask again</a></div></section>`;
  return [
    `<section class="card" data-page="${card.id}">`,
    head,
    `<div class="line"><span class="number">${escape(group(card.number))}</span><span class="after">${escape(card.after)}</span></div>`,
    card.detail ? `<div class="detail">${escape(card.detail)}</div>` : "",
    `<div class="caption">${escape(card.caption)}</div>`,
    `<div class="actions"><a href="#" data-act="open" data-page="${card.id}">Open the page</a><a href="#" data-act="copy" data-page="${card.id}" data-text="${escape(card.prompt)}">Hand to the agent</a></div>`,
    `</section>`,
  ].join("");
}

/**
 * The panel's HTML. `state`: `{folder, cards, nonce, several, workstation}`; without a folder, the one line that says so.
 */
function render(state) {
  const nonce = state.nonce;
  const body = state.folder
    ? `<header><span class="mark">KEIKA</span>${state.several ? `<span class="folder" title="${escape(state.folder)}">${escape(state.folder)}</span>` : ""}<span class="links">${state.workstation ? `<a href="#" data-act="app" title="Open the folder's page in the browser">Workstation</a>` : ""}<a href="#" data-act="refresh">Refresh</a></span></header>${(state.cards || []).map(cardHtml).join("")}`
    : `<header><span class="mark">KEIKA</span></header><p class="muted">Open a folder of a repository: the panel reads it.</p>`;
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}';"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Keika</title><style nonce="${nonce}">${STYLE}</style></head><body>${body}<script nonce="${nonce}">${SCRIPT}</script></body></html>`;
}

module.exports = { PAGES, TITLES, COMMANDS, cards, render, when, changeCard, landedCard, systemCard, escape };
