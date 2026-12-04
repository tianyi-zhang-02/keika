"""What the memory says, as an object (the JSON a page or a program reads) and as text for a terminal. One object per
question, made here, so that the command line, the panel and a program read the same thing."""

from __future__ import annotations

import calendar
import time
from pathlib import Path

from keika import __version__ as core_version

from . import __version__, learn, paths, places, source, store, waiting

TITLES = {"project": "this project's own", "module": "its module's", "person": "yours, in every project"}
VIA = {"command": "the command line", "panel": "the page", "hook": "a hook", "tools": "the memory tools", "transcript": "a transcript, confirmed by you", "import": "an import you made"}
EMPTY = {
    "project": "nothing yet: `keika memory add TEXT --kind KIND` writes what this project should remember",
    "module": "nothing yet: `--level module` writes what every project of the module should have",
    "person": "nothing yet: `--level person` writes what every project should have, such as how you like the work done",
}


def tool() -> dict:
    return {"name": "keika-memory", "version": __version__, "keika": core_version}


def _shared(place: places.Place) -> list[str]:
    """The other projects of its module, by directory."""
    if not place.module:
        return []
    return [p for p in places.modules().get(place.module, []) if p != place.project]


def listing(place: places.Place, level: str | None = None, kind: str | None = None, replaced: bool = False) -> dict:
    """What the project at `place` has, by level: every entry with its source and whether it holds. `counts` is the
    entries of each kind that are recalled (all but those gone)."""
    levels = [level] if level else list(store.LEVELS)
    checks = source.Checks()
    found = store.entries(place, levels, kind, replaced, checks)
    groups = []
    for one in levels:
        group = [e for e in found if e["level"] == one]
        groups.append({"level": one, "title": TITLES[one], "hangs_on": place.project if one == "project" else place.module if one == "module" else None, "entries": group})
    live = [e for e in found if not e["replaced_by"]]
    counts = {k: sum(1 for e in live if e["kind"] == k and e["state"] != "gone") for k in store.KINDS}
    mode = store.mode(place)
    decided = waiting.counts(place)
    return {
        "kind": "memory",
        "tool": tool(),
        "project": place.project,
        "name": place.name,
        "listed": place.listed,
        "module": place.module,
        "shared_with": _shared(place),
        "mode": mode,
        "mode_title": store.MODES[mode],
        "counts": {k: n for k, n in counts.items() if n},
        "recalled": sum(1 for e in live if e["state"] != "gone") if mode != "off" else 0,
        "not_recalled": sum(1 for e in live if e["state"] == "gone"),
        "waiting": decided["waiting"],
        "rejected": decided["rejected"],
        "levels": groups,
    }


def waiting_list(place: places.Place) -> dict:
    """What waits for the person in the project at `place`, each with where it came from."""
    decided = waiting.counts(place)
    return {"kind": "memory-waiting", "tool": tool(), "project": place.project, "name": place.name, "module": place.module, "waiting": waiting.waiting(place), "confirmed": decided["confirmed"], "rejected": decided["rejected"]}


def status(place: places.Place) -> dict:
    mode = store.mode(place)
    return {
        "kind": "memory-status",
        "tool": tool(),
        "mode": mode,
        "mode_title": store.MODES[mode],
        "since": store.since(place),
        "elsewhere": {p: s for p, s in store.switches().items() if p != place.project},
        "waiting": waiting.counts(place)["waiting"],
        "learning": learn.last(place.project),
        "store": str(paths.database()),
        "totals": store.totals(),
        "project": place.project,
        "name": place.name,
        "listed": place.listed,
        "module": place.module,
        "shared_with": _shared(place),
        "projects_file": str(paths.projects()),
    }


# Text for a terminal.


def _when(at: float | None) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at)) if at else "—"


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


def _local(given: str | None) -> str:
    """A moment kept as `2026-12-02T14:03:00Z`, in this machine's own time."""
    if not given:
        return "—"
    return _when(calendar.timegm(time.strptime(given, "%Y-%m-%dT%H:%M:%SZ")))


def _who(src: dict) -> str:
    if src["agent"] == store.PERSON:
        return "you"
    return src["agent"] + (f" ({src['model']})" if src["model"] else "")


def _indent(text: str, by: str) -> str:
    return text.replace("\n", "\n" + by)


def _short(project: str | None) -> str:
    return Path(project).name if project else "—"


def _rests(e: dict) -> str:
    files = e["source"]["files"]
    return ", ".join(source.label(f) for f in files) if files else "no file"


def mode_line(mode: str) -> str:
    if mode == "off":
        return "Memory is off in this project: no agent at work here is given any of it. `keika memory use` lets them read it; `keika memory learn` also lets them write to it."
    if mode == "use":
        return "Memory is on to use in this project: agents at work here read it and write nothing to it. `keika memory learn` also lets them write; `keika memory off` stops both."
    return "Memory is on to use and learn in this project: agents at work here read it and write to it. `keika memory use` stops the writing; `keika memory off` stops both."


def origin(f: dict) -> str:
    """Where a candidate, or the entry written from one, came from: the agent's session and the span of its
    transcript."""
    who = f.get("agent") or "an agent"
    session = f.get("session") or ""
    if f.get("via") == "import":  # a file an agent keeps: where it is, and the lines
        span = f.get("span")
        return f"{f['drafted']['through']}" + (f", lines {span[0]}-{span[1]} of {Path(f['thing']).name}" if span else "")
    if f.get("thing") == "memory_write" and not f.get("span"):  # an agent's write at the person's level
        return f"{who} through memory_write" + (f" in session {session if len(session) <= 20 else session[:8] + '…'}" if session else "")
    said = f"{who}'s session" + (f" {session if len(session) <= 20 else session[:8] + '…'}" if session else "")
    span = f.get("span")
    thing = Path(f["thing"]).name if f.get("thing") else "a transcript"
    return said + (f", lines {span[0]}-{span[1]} of {thing}" if span else f", {thing}")


def listing_text(doc: dict) -> str:
    head = f"Memory of {doc['name']}"
    if doc["module"]:
        others = ", ".join(_short(p) for p in doc["shared_with"])
        head += f", in the module {doc['module']}" + (f" with {others}" if others else "")
    elif not doc["listed"]:
        head += " (not in `keika projects`: it shares nothing but yours)"
    lines = [head]
    if doc["counts"]:
        lines.append(" · ".join(f"{n} {k}{'' if n == 1 else 's'}" for k, n in doc["counts"].items()))
    for group in doc["levels"]:
        title = group["title"] if group["level"] != "module" or not doc["module"] else f"the module {doc['module']}'s"
        lines += ["", f"{title[0].upper()}{title[1:]} ({len(group['entries'])})"]
        if group["level"] == "module" and not doc["module"]:
            lines.append(f"  none: {doc['name']} is in no module (`keika projects move` puts it in one)")
            continue
        if not group["entries"]:
            lines.append("  " + EMPTY[group["level"]])
            continue
        for e in group["entries"]:
            src = e["source"]
            lines.append(f"  {e['id']}  {e['kind']:<10}  {_indent(e['text'], ' ' * 24)}")
            said = f"{_who(src)}, {_when(e['at'])}" + (f", at {src['commit'][:8]}" if src["commit"] else "") + f", rests on {_rests(e)}"
            lines.append(f"  {'':8}  {'':10}  {said}")
            if e["replaced_by"]:
                lines.append(f"  {'':8}  {'':10}  replaced by {e['replaced_by']}")
            elif e["state"] == "gone":
                lines.append(f"  {'':8}  {'':10}  not recalled: {e['why']}")
            elif e["state"] == "changed":
                lines.append(f"  {'':8}  {'':10}  recalled with a warning: {e['why']}")
    lines += ["", mode_line(doc["mode"])]
    if doc.get("waiting"):
        lines.append(f"{_n(doc['waiting'], 'candidate')} {'waits' if doc['waiting'] == 1 else 'wait'} for you: `keika memory waiting`.")
    return "\n".join(lines) + "\n"


def heard_line(one: dict) -> str:
    """One line of the log of readings through the hooks, as a sentence."""
    session = one.get("session") or ""
    whose = f"{one.get('host') or 'an agent'}'s session" + (f" {session if len(session) <= 20 else session[:8] + '…'}" if session else "")
    moment = {"stop": "at its stop", "compact": "before compaction"}.get(one.get("kind") or "", "")
    return f"{_local(one.get('at'))}, {whose} {moment}: {one.get('outcome')}".replace("  ", " ")


def waiting_text(doc: dict) -> str:
    found = doc["waiting"]
    if not found:
        head = f"Nothing waits for you in {doc['name']}."
        tail = " `keika memory distill TRANSCRIPT` has the model served here propose what a transcript holds."
        return head + tail + "\n"
    lines = [f"Waiting for you in {doc['name']}: {_n(len(found), 'candidate')}, oldest first. Nothing of it is given to an agent until you confirm it.", ""]
    for c in found:
        lines.append(f"  {c['id']}  {c['kind']:<10}  {_indent(c['text'], ' ' * 24)}")
        level = {"project": "this project's own", "module": f"the module {c['module']}'s", "person": "yours, in every project"}[c["level"]]
        drafted = c["drafted"]["model"] or "a model"
        lines.append(f"  {'':8}  {'':10}  {level}; from {origin(c['from'])}; drafted by {drafted}, {_when(c['at'])}")
        if c["files"]:
            lines.append(f"  {'':8}  {'':10}  rests on {', '.join(source.label(f) for f in c['files'])}")
    lines += ["", "`keika memory confirm ID` writes one as it is, `confirm ID TEXT --kind K --level L` as you change it; `keika memory reject ID` leaves it out, and it is not proposed again."]
    return "\n".join(lines) + "\n"


def distilled_text(doc: dict) -> str:
    if doc.get("nothing"):
        return f"Read {Path(doc['thing']).name}: {doc['nothing']}. Nothing was asked of the model.\n"
    span = doc["span"]
    who = f"{doc['agent']}'s session" + (f" {doc['session']}" if doc.get("session") else "") if doc.get("agent") else "the transcript"
    lines = [f"Read lines {span[0]}-{span[1]} of {Path(doc['thing']).name}, {who}; {doc['drafted_by'] or 'the model served here'} answered through the door."]
    if doc["left_out"]:
        lines.append(f"{_n(doc['left_out'], 'earlier line')} with something said {'was' if doc['left_out'] == 1 else 'were'} left out: longer than the model is given at once (`--chars`).")
    if doc["proposed"]:
        lines.append(f"Proposed {_n(len(doc['proposed']), 'candidate')}, waiting for you:")
        for c in doc["proposed"]:
            lines.append(f"  {c['id']}  {c['kind']:<10}  {_indent(c['text'], ' ' * 24)}")
    elif not doc.get("answered"):
        lines.append("The model proposed nothing.")
    else:
        lines.append("Proposed nothing new.")
    left = [f"{doc['known']} known already" if doc["known"] else "", f"{doc['rejected']} rejected before" if doc["rejected"] else "", f"{doc['repeated']} said again in the same answer" if doc.get("repeated") else "", f"{len(doc['refused'])} not an entry ({'; '.join(sorted({r['why'] for r in doc['refused']}))})" if doc["refused"] else ""]
    left = [x for x in left if x]
    if left:
        lines.append("Left out: " + "; ".join(left) + ".")
    if doc["proposed"]:
        lines.append("`keika memory waiting` lists what waits; `confirm ID` or `reject ID` decides each.")
    return "\n".join(lines) + "\n"


STATES = {"new": "new", "forgotten": "forgotten", "in memory": "in memory", "too long": "too long"}


def offered_text(doc: dict) -> str:
    found = doc["items"]
    if not found:
        return f"Neither Claude Code nor Codex keeps anything {doc['name']} could take: their memory of it, CLAUDE.md, AGENTS.md.\n"
    counts = doc["counts"]
    head = f"Offered to {doc['name']} from what Claude Code and Codex keep: {_n(len(found), 'item')} ({', '.join(f'{n} {k}' for k, n in counts.items())}). None is taken unless you name it."
    lines = [head]
    last = None
    for one in found:
        if one["where"].split(":")[0] != last:
            last = one["where"].split(":")[0]
            lines += ["", last]
        first = one["text"].splitlines()[0] if one["text"] else ""
        first = first if len(first) <= 90 else first[:89] + "…"
        lines.append(f"  {one['id']}  {one['state']:<10} {one['kind']:<10} {one['level']:<8} {first}")
        lines.append(f"  {'':8}  {'':10} {'':10} {'':8} lines {one['span'][0]}-{one['span'][1]} of {Path(one['thing']).name}" + (f"; in memory as {one['entry']}" if one.get("entry") else ""))
    lines += ["", "`keika memory import --take ID ID …` takes the ones you name, as new entries (`via: import`), each with the file and lines it came from. Nothing in memory is changed, and nothing of theirs is written."]
    return "\n".join(lines) + "\n"


def imported_text(doc: dict) -> str:
    lines = []
    for e in doc["taken"]:
        whose = {"person": "yours", "project": "this project's own", "module": f"the module {e['module']}'s"}[e["level"]]
        lines.append(f"Took {e['id']}: {e['kind']}, {whose}, from {origin(e['source']['from'])}.")
    for one in doc["skipped"]:
        lines.append(f"Not taken {one['id']}: {one['why']}.")
    return "\n".join(lines) + "\n"


def projection_text(docs: list[dict]) -> str:
    lines = []
    for doc in docs:
        left = doc["left_out"]
        why = [f"{left['person']} of yours (a repository is shared)" if left["person"] else "", f"{left['changed']} whose code changed since" if left["changed"] else "", f"{left['gone']} gone" if left["gone"] else ""]
        why = [w for w in why if w]
        lines.append(f"{doc['target']}, as memory would make it: {_n(doc['entries'], 'entry', 'entries')}" + (f"; left out: {'; '.join(why)}" if why else "") + ". A preview: nothing is written.")
        lines.append("  unchanged" if doc["same"] else doc["diff"].rstrip("\n"))
        lines.append("")
    return "\n".join(lines)


def entry_text(e: dict) -> str:
    src = e["source"]
    where = {"project": f"{_short(e['project'])}'s own", "module": f"the module {e['module']}'s", "person": "yours, in every project"}[e["level"]]
    lines = [f"{e['id']}  a {e['kind']}, {where}", "", "  " + _indent(e["text"], "  "), ""]
    lines.append(f"written   {_when(e['at'])} by {_who(src)}, through {VIA.get(src['via'], src['via'])}" + (f", session {src['session']}" if src["session"] else ""))
    if src.get("from"):
        f = src["from"]
        lines.append(f"from      {origin(f)}" + ("" if f.get("via") == "import" else f"; drafted by {f['drafted']['model'] or 'a model'}") + (", and edited by you" if f["edited"] else ""))
    at = f"{_short(src['project'])}" + (f" at {src['commit'][:12]}" if src["commit"] else " (no commit)")
    if src["checkout"] and src["checkout"] != src["project"]:
        at += f", in the checkout {src['checkout']}"
    lines.append(f"in        {at}")
    if src["files"]:
        for i, f in enumerate(e.get("rests") or src["files"]):
            now = f.get("now")
            moved = f" (now {now[0]}-{now[1]})" if now and f["start"] is not None and (now[0], now[1]) != (f["start"], f["end"]) else ""
            lines.append(f"{'rests on' if i == 0 else '':<10}{source.label(f)}{moved}")
    else:
        lines.append("rests on  no file")
    state = {"holds": "holds", "changed": f"changed: {e.get('why')}; recalled with that warning", "gone": f"gone: {e.get('why')}; not recalled"}[e.get("state", "holds")]
    lines.append(f"state     {state}")
    if e.get("replaced_by"):
        lines.append(f"          replaced by {e['replaced_by']}, which is what is recalled")
    versions = e.get("versions") or []
    if len(versions) > 1:
        for i, v in enumerate(versions):
            this = "  (this one)" if v["id"] == e["id"] else ""
            first = v["text"].splitlines()[0]
            first = first if len(first) <= 60 else first[:59] + "…"
            who = "you" if v["agent"] == store.PERSON else v["agent"]
            lines.append(f"{'versions' if i == 0 else '':<10}{v['id']}  {_when(v['at'])}  {who}  {first}{this}")
    return "\n".join(lines) + "\n"


def audit_text(rows: list[dict]) -> str:
    if not rows:
        return "Nothing has been written to memory yet.\n"
    lines = []
    for r in rows:
        by = "you" if r["who"] == store.PERSON else r["who"]
        if r["op"] == "switch":
            lines.append(f"{_when(r['at'])}  switch   {_short(r['place'])}: {r['note']}, by {by} through {VIA.get(r['via'], r['via'])}")
            continue
        level = {"project": f"{_short(r['place'])}'s own", "module": f"the module {r['place']}'s", "person": "yours"}.get(r["level"] or "", "")
        note = f"  ({r['note']})" if r["note"] else ""
        lines.append(f"{_when(r['at'])}  {r['op']:<8} {r['entry']}  {r['kind'] or '':<10}  {level}, by {by} through {VIA.get(r['via'], r['via'])}{note}")
    return "\n".join(lines) + "\n"


def status_text(doc: dict) -> str:
    t = doc["totals"]
    lines = [mode_line(doc["mode"]) + (f" Set at {_local(doc['since'])}." if doc["since"] else "")]
    if doc["elsewhere"]:
        lines.append("Switched on elsewhere: " + ", ".join(f"{_short(p)} ({store.MODES[s['mode']]})" for p, s in doc["elsewhere"].items()) + ". Each project has its own switch.")
    if doc["waiting"]:
        lines.append(f"{_n(doc['waiting'], 'candidate')} {'waits' if doc['waiting'] == 1 else 'wait'} for you: `keika memory waiting`.")
    if doc.get("learning"):
        lines.append("The last session heard: " + heard_line(doc["learning"]) + ".")
    elif doc["mode"] == "learn":
        lines.append("No session heard yet: an agent's stop, or its host's compaction, is read through `keika hook`.")
    if doc["module"]:
        others = ", ".join(_short(p) for p in doc["shared_with"]) or "no other project yet"
        lines.append(f"{doc['name']} is in the module {doc['module']}, with {others}: they share the module's entries, and each keeps its own.")
    elif doc["listed"]:
        lines.append(f"{doc['name']} is in no module: it keeps its own entries and has yours.")
    else:
        lines.append(f"{doc['name']} is not in `keika projects`: it keeps its own entries and has yours, and shares no module's.")
    if t["entries"] or t["writes"]:
        lv = t["levels"]
        lines.append(f"The store, {doc['store']}: {_n(t['entries'], 'entry', 'entries')} ({lv['project']} of projects, {lv['module']} of modules, {lv['person']} yours), {_n(t['replaced'], 'version')} replaced, {_n(t['writes'], 'write')} audited, the last at {_when(t['last_at'])}.")
    else:
        lines.append(f"The store, {doc['store']}, holds nothing yet.")
    return "\n".join(lines) + "\n"
