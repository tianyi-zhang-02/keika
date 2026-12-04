"""Memory on the page of `keika app`: first what waits for the person (what the model served here drew from an
agent's transcript, each with where it came from, to confirm, edit or reject), then what this project has, as tabs by
kind with their counts, what a newer entry replaced, and the audit of every write; and the forms that write, through
the page's door. A panel: the shell finds
it through the `keika.panels` entry point and knows nothing else of it.

The tabs are radio buttons and labels, so the section reads the same with scripts off. Every form is a plain form:
the shell puts the page's token into it when it draws the page, keeps the door, and takes the token out before the
handler sees the request. A form is answered with the page it came from (303); a program that posts JSON is answered
with JSON.

| Address | Does |
|---|---|
| `GET /memory.json` | the object the section is drawn from; `kind`, `level` narrow it |
| `POST /memory/add` | `text`, `kind`, `level` (project, module, person), `files` (one per line: `path`, `path:12`, `path:10-20`) |
| `POST /memory/correct` | `id`, and `text`, `kind` as they are now; what it rests on is found again in the code now |
| `POST /memory/forget` | `id`: the entry and every version of it |
| `POST /memory/confirm` | `id`, and `text`, `kind`, `level` as the person changed them: the candidate, written as an entry |
| `POST /memory/reject` | `id`: the candidate left out, and not proposed again |
| `POST /memory/import` | `take`, one or more: the items of Claude Code's and Codex's files named, as new entries |
| `POST /memory/switch` | `to`: off, use, learn, for this project |

What is written here is written by the person, through the page (`via: panel`)."""

from __future__ import annotations

import html
import json
import time
from pathlib import Path
from typing import Callable, Mapping
from urllib.parse import parse_qs

from . import imports, learn, places, report, source, store, waiting

id = "memory"  # noqa: A001 - the panel's name: its anchor on the page and its JSON, /memory.json
title = "Memory"
order = 40
AUDIT = 30  # writes the section shows
BACK = "/#memory"
MODE = {"off": "Memory is off in this project: no agent at work here is given any of it", "use": "Agents at work here read memory and write nothing to it", "learn": "Agents at work here read memory and write to it: use and learn"}
TABS = ("all", *store.KINDS, "replaced", "audit")


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


def data(root: Path, query: Mapping[str, list[str]]) -> dict:
    """What the project at `root` has: every entry of its three levels with its source and whether it holds, the
    versions newer ones replaced, and the writes that touched them. `kind` and `level` narrow the entries."""

    def last(name: str) -> str | None:
        return (query.get(name) or [None])[-1] or None

    kind, level = last("kind"), last("level")
    if kind is not None and kind not in store.KINDS:
        raise ValueError(f"`kind` is one of {', '.join(store.KINDS)}")
    if level is not None and level not in store.LEVELS:
        raise ValueError(f"`level` is one of {', '.join(store.LEVELS)}")
    try:
        place = places.place(root)
    except places.Refused as refused:
        raise ValueError(str(refused)) from refused
    doc = report.listing(place, level, kind, replaced=True)
    doc["candidates"] = waiting.waiting(place)
    doc["learning"] = learn.last(place.project)
    doc["offered"] = imports.offered(place)
    doc["projections"] = [imports.projection(place, t) for t in imports.TARGETS]
    doc["audit"] = store.audit(place, AUDIT)
    doc["store"] = str(store.paths.database())
    return doc


def shown(doc: Mapping) -> bool:
    """On the page while memory is on in this project, while it has an entry, or while something waits for the person:
    off and empty, it is not there."""
    return doc.get("mode") != "off" or bool(doc.get("candidates")) or any(g["entries"] for g in doc.get("levels", []))


# The section.


def _entries(doc: Mapping) -> tuple[list[dict], list[dict]]:
    """(what is now, newest first; the versions newer ones replaced, newest first)."""
    every = [e for g in doc["levels"] for e in g["entries"]]
    every.sort(key=lambda e: e["at"], reverse=True)
    return [e for e in every if not e["replaced_by"]], [e for e in every if e["replaced_by"]]


def _level(e: Mapping) -> str:
    return {"project": "this project", "module": f"module {e['module']}", "person": "yours"}[e["level"]]


def _who(src: Mapping) -> str:
    return "you" if src["agent"] == store.PERSON else src["agent"] + (f" ({src['model']})" if src["model"] else "")


def _when(at: float | None) -> str:
    """A moment in this machine's own time: the service and the page are on this machine."""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at)) if at else ""


def _source(e: Mapping) -> str:
    src = e["source"]
    parts = [f'<span class="chip">{_e(e["kind"])}</span>', f'<span class="chip">{_e(_level(e))}</span>', f"<code>{_e(e['id'])}</code>", _e(_who(src)), f'<time datetime="{_e(e["written"])}">{_e(_when(e["at"]))}</time>']
    if src["session"]:
        parts.append(f"session {_e(src['session'])}")
    parts.append(f"at {_e(src['commit'][:8])}" if src["commit"] else "no commit")
    files = ", ".join(source.label(f) for f in src["files"])
    parts.append(f"rests on {_e(files)}" if files else "rests on no file")
    if src["via"] != "command":
        parts.append(f"through {_e(report.VIA.get(src['via'], src['via']))}")
    if src.get("from"):
        f = src["from"]
        parts.append(f"from {_e(report.origin(f))}" + ("" if f.get("via") == "import" else f", drafted by {_e(f['drafted']['model'] or 'a model')}") + (", edited by you" if f["edited"] else ""))
    return '<p class="src">' + " · ".join(parts) + "</p>"


def _kinds(chosen: str) -> str:
    return "".join(f'<option value="{_e(k)}"{" selected" if k == chosen else ""}>{_e(k)}: {_e(v)}</option>' for k, v in store.KINDS.items())


def _entry(e: Mapping, older: int) -> str:
    state = e["state"]
    said = ""
    if state == "changed":
        said = f'<p class="cap mem-warn">Changed: {_e(e["why"])}. Given to agents with this warning; correcting it anchors it to the code now.</p>'
    elif state == "gone":
        said = f'<p class="cap fail">Not given to agents: {_e(e["why"])}.</p>'
    replaces = f'<p class="cap">Replaces <a href="#mem-v-{_e(e["replaces"])}">{_e(e["replaces"])}</a>.</p>' if e["replaces"] else ""
    versions = f" and {_n(older, 'earlier version')}" if older else ""
    fix = (
        f'<details class="mem-act"><summary>Correct</summary><form method="post" action="/memory/correct">'
        f'<input type="hidden" name="id" value="{_e(e["id"])}"><input type="hidden" name="back" value="{BACK}">'
        f'<label>What it says<textarea name="text" rows="3" maxlength="{store.TEXT}" required>{_e(e["text"])}</textarea></label>'
        f'<label>Kind <select name="kind">{_kinds(e["kind"])}</select></label>'
        f'<p class="cap">Writes a new version that is given to agents from then on, resting on the same lines where they are now; this one is kept as replaced.</p>'
        f'<button type="submit">Write the new version</button></form></details>'
    )
    forget = (
        f'<details class="mem-act"><summary>Forget</summary><form method="post" action="/memory/forget">'
        f'<input type="hidden" name="id" value="{_e(e["id"])}"><input type="hidden" name="back" value="{BACK}">'
        f'<p class="cap">Removes {_e(e["id"])}{versions} from this machine. The audit keeps that it was forgotten, and nothing of what it said.</p>'
        f'<button type="submit">Forget {_e(e["id"])}{versions}</button></form></details>'
    )
    return f'<li class="mem-e mem-{_e(state)} mem-k-{_e(e["kind"])}" id="mem-e-{_e(e["id"])}"><p class="mem-x">{_e(e["text"])}</p>{_source(e)}{said}{replaces}{fix}{forget}</li>'


def _list(found: list[dict], older: Mapping[str, int]) -> str:
    """Every entry of now, once: the tab of a kind shows its own and hides the rest, with the kind's sentence, or says
    that there is none of it."""
    said = "".join(f'<p class="cap mem-kc mem-kc-{k}">{_e(k.capitalize())}: {_e(v)}.</p>' for k, v in store.KINDS.items())
    none = "".join(f'<p class="cap mem-none mem-none-{k}">None of this kind yet.</p>' for k in store.KINDS if not any(e["kind"] == k for e in found))
    if not found:
        none += '<p class="cap mem-none mem-none-all">Nothing yet. Add what this project, its module or every project should remember, with the files it rests on.</p>'
    listed = '<ul class="mem-l">' + "".join(_entry(e, older.get(e["id"], 0)) for e in found) + "</ul>" if found else ""
    return said + none + listed


def _levels(doc: Mapping, chosen: str) -> str:
    levels = [("project", f"{doc['name']}'s own")]
    if doc["module"]:
        levels.append(("module", f"the module {doc['module']}'s, shared with its projects"))
    levels.append(("person", "yours, in every project"))
    return "".join(f'<option value="{_e(v)}"{" selected" if v == chosen else ""}>{_e(t)}</option>' for v, t in levels)


def _candidate(c: Mapping, doc: Mapping) -> str:
    f = c["from"]
    level = {"project": "this project", "module": f"module {c['module']}", "person": "yours"}[c["level"]]
    parts = [
        f'<span class="chip">{_e(c["kind"])}</span>',
        f'<span class="chip">{_e(level)}</span>',
        f"<code>{_e(c['id'])}</code>",
        f"from {_e(report.origin(f))}",
        f"drafted by {_e(c['drafted']['model'] or 'a model')}",
        f'<time datetime="{_e(c["proposed"])}">{_e(_when(c["at"]))}</time>',
    ]
    if f.get("model"):
        parts.insert(4, f"the agent on {_e(f['model'])}")
    files = ", ".join(source.label(x) for x in c["files"])
    if files:
        parts.append(f"rests on {_e(files)}")
    ident = _e(c["id"])
    keep = (
        f'<form class="mem-do" method="post" action="/memory/confirm"><input type="hidden" name="id" value="{ident}"><input type="hidden" name="back" value="{BACK}">'
        f'<button type="submit">Confirm</button></form>'
    )
    edit = (
        f'<details class="mem-act"><summary>Edit</summary><form method="post" action="/memory/confirm">'
        f'<input type="hidden" name="id" value="{ident}"><input type="hidden" name="back" value="{BACK}">'
        f'<label>What it says<textarea name="text" rows="3" maxlength="{store.TEXT}" required>{_e(c["text"])}</textarea></label>'
        f'<label>Kind <select name="kind">{_kinds(c["kind"])}</select></label>'
        f'<label>Whose <select name="level">{_levels(doc, c["level"])}</select></label>'
        f'<button type="submit">Confirm as edited</button></form></details>'
    )
    drop = (
        f'<form class="mem-do" method="post" action="/memory/reject"><input type="hidden" name="id" value="{ident}"><input type="hidden" name="back" value="{BACK}">'
        f'<button type="submit">Reject</button></form>'
    )
    return f'<li class="mem-e mem-c" id="mem-c-{ident}"><p class="mem-x">{_e(c["text"])}</p><p class="src">{" · ".join(parts)}</p><div class="mem-row">{keep}{edit}{drop}</div></li>'


def _waiting(doc: Mapping) -> str:
    """What waits for the person, first: each candidate with where it came from, and confirm, edit, reject."""
    found = doc.get("candidates") or []
    if not found:
        return ""
    rejected = f" {_e(_n(doc['rejected'], 'candidate'))} rejected before {'is' if doc['rejected'] == 1 else 'are'} not proposed again." if doc.get("rejected") else ""
    return (
        f'<section class="mem-w" aria-label="Waiting for you"><h3>Waiting for you <b class="n">{len(found)}</b></h3>'
        f'<p class="cap">Drawn by the model served on this machine from an agent\'s transcript. Nothing of it is given to an agent until you confirm it; '
        f"what you reject is not kept, and is not proposed again.{rejected}</p>"
        f'<ul class="mem-l">{"".join(_candidate(c, doc) for c in found)}</ul></section>'
    )


def _replaced(gone_by: list[dict], now: Mapping[str, dict]) -> str:
    if not gone_by:
        return '<p class="cap">No entry has been corrected: a correction keeps the version it replaces here.</p>'
    rows = []
    for e in gone_by:
        by = e["replaced_by"]
        newer = now.get(by)
        to = f'<a href="#mem-e-{_e(by)}">{_e(by)}</a>' if newer else f'<a href="#mem-v-{_e(by)}">{_e(by)}</a>'
        rows.append(f'<li class="mem-e mem-old" id="mem-v-{_e(e["id"])}"><p class="mem-x">{_e(e["text"])}</p>{_source(e)}<p class="cap">Replaced by {to}; not given to agents.</p></li>')
    return '<ul class="mem-l">' + "".join(rows) + "</ul>"


def _audit(rows: list[dict]) -> str:
    if not rows:
        return '<p class="cap">Nothing has been written to this project\'s memory yet.</p>'
    body = []
    for r in rows:
        who = "you" if r["who"] == store.PERSON else r["who"]
        what = r["note"] if r["op"] == "switch" else (r["entry"] or "")
        level = {"project": "this project", "module": f"module {r['place']}", "person": "yours"}.get(r["level"] or "", "")
        note = "" if r["op"] == "switch" else (r["note"] or "")
        body.append(f'<tr><td><time datetime="{_e(r["when"])}">{_e(_when(r["at"]))}</time></td><td>{_e(r["op"])}</td><td>{_e(what)}</td><td>{_e(r["kind"] or "")}</td><td>{_e(level)}</td><td>{_e(who)}</td><td>{_e(report.VIA.get(r["via"], r["via"]))}</td><td>{_e(note)}</td></tr>')
    head = "".join(f"<th>{h}</th>" for h in ("When", "Write", "Entry", "Kind", "Level", "By", "Through", ""))
    return f'<div class="scroll"><table class="mem-a"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def _add(doc: Mapping) -> str:
    options = _levels(doc, "project")
    return (
        f'<details class="mem-new"><summary>Add an entry</summary><form method="post" action="/memory/add">'
        f'<input type="hidden" name="back" value="{BACK}">'
        f'<label>What it says<textarea name="text" rows="3" maxlength="{store.TEXT}" required></textarea></label>'
        f'<label>Kind <select name="kind">{_kinds("fact")}</select></label>'
        f'<label>Whose <select name="level">{options}</select></label>'
        f'<label>Rests on, one a line: <code>path</code>, <code>path:12</code> or <code>path:10-20</code><textarea name="files" rows="2"></textarea></label>'
        f'<button type="submit">Add it</button></form></details>'
    )


def _offered(doc: Mapping) -> str:
    """What Claude Code and Codex keep, offered item by item, none ticked."""
    found = doc.get("offered") or []
    if not found:
        return ""
    takeable = [o for o in found if o["state"] in ("new", "forgotten")]
    rows = []
    for o in found:
        can = o["state"] in ("new", "forgotten")
        note = {"in memory": f"in memory as {o.get('entry')}", "too long": f"longer than {store.TEXT} characters: take part of it by hand", "forgotten": "taken once, then forgotten"}.get(o["state"], "")
        box = f'<input type="checkbox" name="take" value="{_e(o["id"])}">' if can else '<input type="checkbox" disabled>'
        rows.append(
            f'<li class="mem-e mem-i{"" if can else " mem-old"}"><label class="mem-pick">{box}<span class="mem-x">{_e(o["text"])}</span></label>'
            f'<p class="src"><span class="chip">{_e(o["kind"])}</span> · <span class="chip">{_e("yours" if o["level"] == "person" else "this project")}</span> · '
            f'{_e(o["where"])} · lines {o["span"][0]}-{o["span"][1]} of {_e(Path(o["thing"]).name)}' + (f" · {_e(note)}" if note else "") + "</p></li>"
        )
    counts = ", ".join(f"{n} {k}" for k, n in imports.summary(found).items())
    return (
        f'<details class="mem-new"><summary>Import from Claude Code and Codex ({_e(counts)})</summary>'
        f'<form method="post" action="/memory/import"><input type="hidden" name="back" value="{BACK}">'
        f'<p class="cap">Read from their files and never written there. Nothing is ticked: what you tick becomes an entry of memory with the file and lines it came from, and nothing already in memory is changed.</p>'
        f'<ul class="mem-l">{"".join(rows)}</ul>'
        + ('<button type="submit">Import the ticked</button>' if takeable else "")
        + "</form></details>"
    )


def _projections(doc: Mapping) -> str:
    """What the project remembers as a section of CLAUDE.md and AGENTS.md: a preview, written nowhere."""
    found = doc.get("projections") or []
    if not found:
        return ""
    parts = []
    for p in found:
        left = p["left_out"]
        said = f"{_n(p['entries'], 'entry', 'entries')}" + (f"; {_n(left['person'], 'entry', 'entries')} of yours left out: a repository is shared" if left["person"] else "") + (f"; {left['changed']} whose code changed left out" if left["changed"] else "")
        body = '<p class="cap">Unchanged: the file already says this.</p>' if p["same"] else f'<pre class="mem-d">{_e(p["diff"])}</pre>'
        parts.append(f'<h4>{_e(p["target"])}</h4><p class="cap">{_e(said)}.</p>{body}')
    return (
        '<details class="mem-new"><summary>Projection into CLAUDE.md and AGENTS.md (a preview)</summary>'
        '<p class="cap">What this project remembers as a section of each file, between two markers, and the change it would make. Nothing is written into the repository.</p>'
        + "".join(parts)
        + "</details>"
    )


def _switch(mode: str) -> str:
    said = {"off": "agents are given nothing and write nothing", "use": "agents read it and write nothing", "learn": "agents read it and write to it"}
    options = "".join(f'<option value="{_e(m)}"{" selected" if m == mode else ""}>{_e(t)}: {_e(said[m])}</option>' for m, t in store.MODES.items())
    return (
        f'<form class="mem-sw" method="post" action="/memory/switch"><input type="hidden" name="back" value="{BACK}">'
        f'<label><b>What agents may do with memory</b> <select name="to">{options}</select></label>'
        f'<button type="submit">Set</button><span class="cap">For this project: every other project keeps its own switch. You read, add, correct and forget whatever it is set to.</span></form>'
    )


def section(doc: Mapping) -> str:
    """Tabs by kind with their counts, the versions replaced, the audit; the forms that write."""
    now, gone_by = _entries(doc)
    older: dict[str, int] = {}
    by_id = {e["id"]: e for e in now}
    for e in gone_by:  # how many earlier versions each entry of now has, through what it replaced
        at = e
        while at["replaced_by"] and at["replaced_by"] not in by_id:
            at = next((x for x in gone_by if x["id"] == at["replaced_by"]), {"replaced_by": None})
        if at.get("replaced_by") in by_id:
            older[at["replaced_by"]] = older.get(at["replaced_by"], 0) + 1
    recalled = [e for e in now if e["state"] != "gone"]
    shared = ""
    if doc["module"]:
        others = ", ".join(Path(p).name for p in doc["shared_with"]) or "no other project yet"
        shared = f" It is in the module {_e(doc['module'])}, with {_e(others)}."
    head = (
        f'<h2>Memory: <b class="n">{len(now)}</b> {"entry" if len(now) == 1 else "entries"} for {_e(doc["name"])}</h2>'
        f'<p class="detail">{_e(MODE[doc["mode"]])}.{shared}'
        + (f" {_e(_n(len(now) - len(recalled), 'entry', 'entries'))} not given to agents: what {'it rests' if len(now) - len(recalled) == 1 else 'they rest'} on is gone." if len(now) > len(recalled) else "")
        + "</p>"
    )
    if doc.get("learning"):
        head += f'<p class="cap">The last session heard: {_e(report.heard_line(doc["learning"]))}.</p>'
    counts = {"all": len(now), **{k: sum(1 for e in now if e["kind"] == k) for k in store.KINDS}, "replaced": len(gone_by), "audit": len(doc["audit"])}
    names = {"all": "All", **{k: k.capitalize() for k in store.KINDS}, "replaced": "Replaced", "audit": "Audit"}
    tabs = "".join(
        f'<input type="radio" name="mem-tab" id="mem-tab-{t}" class="mem-r"{" checked" if t == "all" else ""}>'
        f'<label for="mem-tab-{t}" class="mem-tl{" mem-zero" if not counts[t] else ""}">{names[t]} <b>{counts[t]}</b></label>'
        for t in TABS
    )
    panes = [f'<div class="mem-p mem-pl">{_list(now, older)}</div>']
    panes.append(f'<div class="mem-p" id="mem-p-replaced">{_replaced(gone_by, by_id)}</div>')
    panes.append(f'<div class="mem-p" id="mem-p-audit"><p class="cap">Every write that touched what {_e(doc["name"])} has, newest first, and every switch.</p>{_audit(doc["audit"])}</div>')
    src = f'<p class="src">keika memory · whether each entry holds is read from the code now · kept in {_e(doc["store"])}</p>'
    return f'{head}{_waiting(doc)}<div class="mem-t" role="group" aria-label="Entries by kind">{tabs}{"".join(panes)}</div>{_add(doc)}{_offered(doc)}{_projections(doc)}{_switch(doc["mode"])}{src}'


style = (
    ".mem-t{display:flex;flex-wrap:wrap;gap:.3rem;margin:.6rem 0}"
    ".mem-r{position:absolute;opacity:0;pointer-events:none}"
    ".mem-tl{cursor:pointer;border:1px solid var(--line);border-radius:999px;padding:.12rem .6rem;font-size:.88em;color:var(--body)}"
    ".mem-tl b{font-weight:600;margin-left:.2rem}.mem-zero{color:var(--muted)}"
    ".mem-r:checked+.mem-tl{border-color:var(--accent);color:var(--ink);box-shadow:inset 0 0 0 1px var(--accent)}"
    ".mem-r:focus-visible+.mem-tl{outline:2px solid var(--accent);outline-offset:2px}"
    ".mem-p{display:none;flex-basis:100%;margin-top:.4rem}"
    + "".join(f"#mem-tab-{t}:checked~#mem-p-{t}{{display:block}}" for t in ("replaced", "audit"))
    + ",".join(f"#mem-tab-{t}:checked~.mem-pl" for t in ("all", *store.KINDS)) + "{display:block}"
    + ".mem-kc,.mem-none{display:none}#mem-tab-all:checked~.mem-pl .mem-none-all{display:block}"
    + "".join(f"#mem-tab-{k}:checked~.mem-pl .mem-kc-{k},#mem-tab-{k}:checked~.mem-pl .mem-none-{k}{{display:block}}#mem-tab-{k}:checked~.mem-pl .mem-e:not(.mem-k-{k}){{display:none}}" for k in store.KINDS)
    + ".mem-l{list-style:none;margin:0;padding:0}.mem-e{border-top:1px solid var(--grid);padding:.55rem 0}"
    ".mem-x{margin:0 0 .2rem;white-space:pre-wrap;color:var(--ink)}.mem-gone .mem-x,.mem-old .mem-x{color:var(--muted)}"
    ".mem-warn{color:var(--warn)}.mem-act,.mem-new{display:inline-block;margin-right:.8rem;vertical-align:top}"
    ".mem-act summary,.mem-new summary{cursor:pointer;color:var(--accent);font-size:.9em}"
    ".mem-act form,.mem-new form{display:grid;gap:.4rem;margin:.4rem 0;max-width:40rem}"
    ".mem-act textarea,.mem-new textarea{display:block;width:100%;font:inherit}"
    ".mem-sw{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin:.7rem 0 .3rem}"
    ".mem-a td,.mem-a th{padding:.15rem .5rem .15rem 0;text-align:left;white-space:nowrap}"
    ".mem-w{border:1px solid var(--accent);border-radius:8px;padding:.5rem .8rem;margin:.6rem 0}.mem-w h3{margin:0 0 .2rem;font-size:1em}"
    ".mem-pick{display:flex;gap:.5rem;align-items:baseline;cursor:pointer}.mem-d{white-space:pre-wrap;font-size:.85em;max-height:24rem;overflow:auto}"
    ".mem-w .mem-e:first-child{border-top:0}.mem-row{display:flex;flex-wrap:wrap;gap:.6rem;align-items:flex-start}.mem-do{margin:0}"
)


# The routes.


def _fields(headers: Mapping, body: bytes) -> dict[str, str]:
    kind = str(headers.get("content-type") or "").partition(";")[0].strip().lower()
    text = body.decode("utf-8", "replace")
    if kind == "application/json":
        try:
            found = json.loads(text or "{}")
        except ValueError as exc:
            raise ValueError("the body is no JSON") from exc
        if not isinstance(found, dict):
            raise ValueError("the body is a JSON object")
        return {str(k): ("\n".join(map(str, v)) if isinstance(v, list) else str(v)) for k, v in found.items() if v is not None}
    return {k: ("\n".join(v) if k == "take" else v[-1]) for k, v in parse_qs(text, keep_blank_values=True, max_num_fields=400).items()}


def _here(path: str) -> bool:
    """Whether a page to go back to is one of this service's: a path that begins with one `/`, on one line."""
    return path.startswith("/") and not path.startswith("//") and "\\" not in path and len(path) <= 2048 and path.isprintable()


def _place(headers: Mapping) -> places.Place:
    root = headers.get(":root")
    if not root:
        raise places.Refused("the service that took this does not say which checkout it serves (`:root`)")
    return places.place(str(root))


def _posted(what: Callable[[Mapping, dict], object]):
    def handler(headers: Mapping, body: bytes) -> tuple[int, str, str]:
        form: dict[str, str] = {}
        try:
            form = _fields(headers, body)
            back = form.get("back")
            if back is not None and not _here(back):
                raise ValueError("`back` is a page of this service: a path that begins with one `/`")
            done = what(headers, form)
        except places.Refused as refused:
            if form.get("back") and _here(form["back"]):  # a form on a page: the sentence, and the way back to it
                return 409, "text/html; charset=utf-8", f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Not written</title></head><body style="font:14px/1.45 system-ui,sans-serif;margin:.6rem .9rem"><p>{_e(refused)}.</p><p><a href="{_e(form["back"])}">Back</a></p></body></html>'
            return 409, "text/plain; charset=utf-8", f"keika: {refused}\n"
        except ValueError as exc:
            return 400, "text/plain; charset=utf-8", f"keika: {exc}\n"
        if back is not None:
            return 303, "", back
        return 200, "application/json; charset=utf-8", json.dumps(done, ensure_ascii=False) + "\n"

    return handler


def _need(form: Mapping, name: str) -> str:
    value = (form.get(name) or "").strip()
    if not value:
        raise ValueError(f"`{name}` is missing")
    return value


def _add_one(headers: Mapping, form: Mapping) -> dict:
    files = [line.strip() for line in (form.get("files") or "").splitlines() if line.strip()]
    return store.add(_place(headers), form.get("level") or "project", _need(form, "kind"), form.get("text") or "", files, via="panel")


def _correct(headers: Mapping, form: Mapping) -> dict:
    text = form.get("text")
    kind = form.get("kind") or None
    return store.correct(_need(form, "id"), text if text is not None and text.strip() else None, kind, via="panel")


def _forget(headers: Mapping, form: Mapping) -> dict:
    ident = _need(form, "id").lower()
    if len(ident) != 8:
        raise ValueError("`id` is an entry's whole id")
    return {"forgot": store.forget(ident, via="panel")}


def _switch_to(headers: Mapping, form: Mapping) -> dict:
    return store.switch(_place(headers), _need(form, "to"), via="panel")


def _confirm(headers: Mapping, form: Mapping) -> dict:
    text = form.get("text")
    return waiting.confirm(_need(form, "id"), text if text is not None and text.strip() else None, form.get("kind") or None, form.get("level") or None, via="panel")


def _import(headers: Mapping, form: Mapping) -> dict:
    return imports.take(_place(headers), (form.get("take") or "").split(), via="panel")


def _reject(headers: Mapping, form: Mapping) -> dict:
    return waiting.reject(_need(form, "id"), via="panel")


routes = {
    ("POST", "/memory/add"): _posted(_add_one),
    ("POST", "/memory/correct"): _posted(_correct),
    ("POST", "/memory/forget"): _posted(_forget),
    ("POST", "/memory/confirm"): _posted(_confirm),
    ("POST", "/memory/reject"): _posted(_reject),
    ("POST", "/memory/import"): _posted(_import),
    ("POST", "/memory/switch"): _posted(_switch_to),
}
