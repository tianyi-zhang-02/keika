"""The usage store: what the agents did and what it cost, on this machine, and nothing of what was said.

One SQLite file under keika-meter's own directory (named `keika-observe`, as before the package was renamed),
`usage.db`, and one file of settings, `settings.json`: the switch, and the budget (`budget.py`). Nothing is written while the switch is off, which is how it starts. A row is one event: a model call with its tokens and, where the
agent reports one, its cost; a tool that ran; a prompt (that there was one, never its text); an edit to a file (its
path in the project); a turn that ended. Only the fields named in `FIELDS` are kept, whatever else an agent sends
along: no prompt, no output, no tool arguments, no account, no address.

A session belongs to an agent and, once something has said so, to a project: the hooks say it (they run in the
project's directory), and so does Claude Code's desktop app in its telemetry. An event that arrives before its
session's project is known gets the project when it is read.

A call may also say which change it worked on (`change`, the change's id in its project's list, `branch/NAME`). A
run is the calls of one session on one change, and `summary(by="change")` is what each change cost, run by run. A
call that named no change is counted under none, and one that named no project under no project: nothing is joined
that was not said.

A cost is kept with how it is known (`cost_basis`): the agent's own estimate, a price the person declared to
whoever reported the call, or nothing because the model was served on this machine. No price is kept here and none
is applied: a call nothing said a cost for has none, and is counted as such (`unpriced`).

A call keeps two models where its reporter said both: the one that answered (`model`) and the one the caller asked
for (`asked_for`), which differ when a pin, a default or a source's own name stands between them. Where a reporter
did not say which was asked for, and in every row kept before schema 3, `asked_for` is empty: not known, never the
answered model copied over."""

from __future__ import annotations

import calendar
import json
import math
import os
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path
from typing import Iterable

from . import paths

SCHEMA = 4
KINDS = ("call", "tool", "prompt", "edit", "stop", "cost", "error", "held")  # held: a call the model door held before it was sent on, by a budget or another hold
FIELDS = ("at", "source", "agent", "session", "project", "kind", "model", "tool", "ok", "duration_ms", "tokens_in", "tokens_out", "tokens_cache_read", "tokens_cache_write", "cost_usd", "path", "change", "cost_basis", "asked_for", "report")
BY = ("project", "agent", "model", "day", "change")
BASES = ("local", "declared", "estimated", "reported")  # how a cost is known: served on this machine; a declared price; the agent's estimate; said, without saying how
ADDED = (("change", "TEXT"), ("cost_basis", "TEXT"), ("asked_for", "TEXT"), ("report", "TEXT"))  # the columns a store made before schema 2, 3 or 4 lacks; added, never filled in
TITLES = {"claude": "Claude Code", "codex": "Codex", "copilot": "Copilot", "cursor": "Cursor", "kiro": "Kiro", "antigravity": "Antigravity", "keika-models": "Keika's model door"}

_TABLES = (
    "CREATE TABLE IF NOT EXISTS event (id INTEGER PRIMARY KEY, at REAL NOT NULL, source TEXT NOT NULL, agent TEXT NOT NULL, session TEXT, project TEXT, kind TEXT NOT NULL, "
    "model TEXT, tool TEXT, ok INTEGER, duration_ms REAL, tokens_in INTEGER, tokens_out INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER, cost_usd REAL, path TEXT, change TEXT, cost_basis TEXT, asked_for TEXT, report TEXT)",
    "CREATE TABLE IF NOT EXISTS session (agent TEXT NOT NULL, session TEXT NOT NULL, project TEXT, first REAL NOT NULL, last REAL NOT NULL, PRIMARY KEY (agent, session))",
    "CREATE INDEX IF NOT EXISTS event_at ON event (at)",
    "CREATE INDEX IF NOT EXISTS event_session ON event (agent, session)",
)


REPORTS = "CREATE UNIQUE INDEX IF NOT EXISTS event_report ON event (report) WHERE report IS NOT NULL"  # a report given twice is kept once


def database() -> Path:
    return paths.home() / "usage.db"


def _settings_path() -> Path:
    return paths.home() / "settings.json"


def settings() -> dict:
    try:
        doc = json.loads(_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def recording() -> bool:
    """Whether usage is being recorded: off until `keika usage on`."""
    return settings().get("usage") is True


def switch(on: bool, now: float | None = None) -> dict:
    """Turn the recording on or off; the settings as they now are. What was recorded stays until it is deleted."""
    doc = settings()
    if on and doc.get("usage") is not True:
        doc["usage_since"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if now is None else now))
    doc["usage"] = bool(on)
    keep_settings(doc)
    return doc


def keep_settings(doc: dict) -> None:
    """Write the settings whole: the switch, and the budget the model door reads on every call. A reader sees the old
    file or the new one, never half."""
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".part")
    fresh.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(fresh, path)


def connect() -> sqlite3.Connection:
    """The store, made on first use. Several processes write to it (each hook is one), so writes wait for each other."""
    path = database()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    for statement in _TABLES:
        db.execute(statement)
    if db.execute("PRAGMA user_version").fetchone()[0] < SCHEMA:
        had = {row[1] for row in db.execute("PRAGMA table_info(event)")}
        with db:
            for name, kind in ADDED:
                if name not in had:  # a store from before: what it kept stays, and says no change and no model asked for
                    db.execute(f"ALTER TABLE event ADD COLUMN {name} {kind}")
            if "cost_basis" not in had:
                db.execute("UPDATE event SET cost_basis = 'estimated' WHERE cost_usd IS NOT NULL")  # until then only an agent's own estimate was kept
            db.execute(f"PRAGMA user_version={SCHEMA}")
    db.execute(REPORTS)
    return db


def _clean(event: dict) -> dict | None:
    """The event with the store's fields only, or None when it is not one the store keeps."""
    if event.get("kind") not in KINDS or not isinstance(event.get("agent"), str) or not isinstance(event.get("at"), (int, float)):
        return None
    row = {name: event.get(name) for name in FIELDS}
    row["source"] = row["source"] if row["source"] in ("otlp", "hook") else "otlp"
    for name in ("tokens_in", "tokens_out", "tokens_cache_read", "tokens_cache_write"):
        value = row[name]
        row[name] = max(0, int(value)) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    for name in ("duration_ms", "cost_usd"):
        value = row[name]
        row[name] = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None
    row["ok"] = None if row["ok"] is None else int(bool(row["ok"]))
    for name in ("session", "project", "model", "tool", "path", "change", "asked_for", "report"):
        row[name] = row[name][:1024] if isinstance(row[name], str) and row[name] else None
    row["cost_basis"] = None if row["cost_usd"] is None else row["cost_basis"] if row["cost_basis"] in BASES else "reported"
    return row


def record(events: Iterable[dict]) -> int:
    """Keep the events, when recording is on; how many were kept. An event naming its project tells the store where
    its session works. An event whose report the store already holds (`report`, the id its reporter gave it) is
    passed over: a report sent again, or given both ways, is kept once."""
    if not recording():
        return 0
    rows = [row for row in (_clean(e) for e in events) if row is not None]
    if not rows:
        return 0
    kept = 0
    with closing(connect()) as db, db:
        for row in rows:
            if row["session"]:
                db.execute(
                    "INSERT INTO session (agent, session, project, first, last) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT (agent, session) DO UPDATE SET project = COALESCE(excluded.project, project), first = MIN(first, excluded.first), last = MAX(last, excluded.last)",
                    (row["agent"], row["session"], row["project"], row["at"], row["at"]),
                )
            kept += db.execute(f"INSERT OR IGNORE INTO event ({', '.join(FIELDS)}) VALUES ({', '.join('?' for _ in FIELDS)})", [row[name] for name in FIELDS]).rowcount
    return kept


def stamp(at: float | None) -> str | None:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at)) if at else None


def midnight(now: float | None = None) -> float:
    """The moment this machine's day began: midnight in its own time zone, as seconds since 1970."""
    at = time.localtime(time.time() if now is None else now)
    return time.mktime((at.tm_year, at.tm_mon, at.tm_mday, 0, 0, 0, 0, 0, -1))


def moment(given: str) -> float:
    """A moment as an address or a command line gives one: seconds since 1970, or `2026-12-02T20:15:00Z`."""
    try:
        found = float(given)
        if math.isfinite(found) and found >= 0:
            return found
    except ValueError:
        pass
    try:
        return float(calendar.timegm(time.strptime(given, "%Y-%m-%dT%H:%M:%SZ")))
    except ValueError:
        raise ValueError("a moment is seconds since 1970, or a time like 2026-12-02T20:15:00Z") from None


def places(project: str) -> list[str]:
    """The directories that are one project: the one given, and every checkout git lists for its repository, the
    main one first. A call through the model door names the main checkout, and a session heard by the hooks names
    the worktree it ran in; both are this project's. Where git has nothing to say, the directory alone."""
    found = {os.path.normcase(project): project}
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=false", "-C", project, "worktree", "list", "--porcelain"], capture_output=True, timeout=30, check=False)  # noqa: S603, S607
    except (OSError, subprocess.SubprocessError):
        return [project]
    if done.returncode == 0:
        for line in done.stdout.decode("utf-8", "replace").splitlines():
            if line.startswith("worktree "):
                checkout = str(Path(line[len("worktree "):]))
                found.setdefault(os.path.normcase(checkout), checkout)
    return list(found.values())


COUNTS = ("calls", "errors", "tokens_in", "tokens_out", "tokens_cache_read", "tokens_cache_write", "tools", "edits", "prompts", "held")
NOTES = [
    "Tokens and costs are what each agent reported about its own calls over OpenTelemetry. A cost is what was said with the call: the agent's own estimate, the model door's arithmetic on a price you declared for a source's model, or nothing for a model served on this machine. No price list is kept or applied here, and a call nothing said a cost for is counted as unpriced.",
    "Tokens in are those not read from the cache; Codex reports its cached tokens inside its input count, so they are taken out here to match.",
    "Edits and ended turns are what the hooks heard; they also say which project a session works in. Prompts, outputs and tool arguments are never kept.",
    "A held call is one the model door held before it was sent on, by a budget or another hold: no model answered it, it cost nothing, and it is counted apart from the calls that failed.",
    "A call is joined to a project and a change only by what it said of itself. One that named no change is under no change, one that named no project is under no project, and neither is guessed.",
]
_DAY = "strftime('%Y-%m-%d', e.at, 'unixepoch')"
_CELL = ("project", "change", "agent", "session", "model", "asked_for", "modelled", "day", *COUNTS[:6], "duration_ms", "cost_usd", "unsaid", "turn_costs", "bases", *COUNTS[6:], "first", "last")


def _cells(db: sqlite3.Connection, since: float, until: float | None, by_day: bool) -> list[dict]:
    """What was recorded in a stretch of time, summed at the finest grain every figure is folded from: one cell per
    project, change, agent, session, model, model asked for, whether the events name a model at all, and (only when
    asked) day."""
    where, args = "e.at >= ?", [since]
    if until is not None:
        where += " AND e.at < ?"
        args.append(until)
    held = db.execute(
        f"SELECT COALESCE(e.project, s.project), e.change, e.agent, e.session, e.model, e.asked_for, e.kind IN ('call', 'error', 'cost', 'held'), {_DAY if by_day else 'NULL'}, "
        "SUM(e.kind = 'call'), SUM(e.kind = 'error'), SUM(CASE WHEN e.kind = 'call' THEN e.tokens_in END), SUM(CASE WHEN e.kind = 'call' THEN e.tokens_out END), "
        "SUM(CASE WHEN e.kind = 'call' THEN e.tokens_cache_read END), SUM(CASE WHEN e.kind = 'call' THEN e.tokens_cache_write END), "
        "SUM(CASE WHEN e.kind IN ('call', 'error') THEN e.duration_ms END), SUM(e.cost_usd), SUM(e.kind = 'call' AND e.cost_usd IS NULL), SUM(e.kind = 'cost'), GROUP_CONCAT(DISTINCT e.cost_basis), "
        "SUM(e.kind = 'tool'), SUM(e.kind = 'edit'), SUM(e.kind = 'prompt'), SUM(e.kind = 'held'), MIN(e.at), MAX(e.at) "
        f"FROM event e LEFT JOIN session s ON s.agent = e.agent AND s.session = e.session WHERE {where} GROUP BY 1, 2, 3, 4, 5, 6, 7, 8",
        args,
    ).fetchall()
    cells = [dict(zip(_CELL, row)) for row in held]
    by_turn = {(c["agent"], c["session"]) for c in cells if c["turn_costs"]}  # an agent that says its cost once a turn, not on each call
    for cell in cells:
        cell["unpriced"] = 0 if (cell["agent"], cell["session"]) in by_turn else cell["unsaid"] or 0
    return cells


def _figures(cells: list[dict]) -> dict:
    """The figures of some cells, summed: every row of every grouping is this, so one number is the same wherever it
    is shown. `updated` is when the last event counted in it happened."""
    costs = [c["cost_usd"] for c in cells if c["cost_usd"] is not None]
    times = [c["duration_ms"] for c in cells if c["duration_ms"] is not None]
    last = max((c["last"] for c in cells), default=None)
    return {
        **{name: sum(c[name] or 0 for c in cells) for name in COUNTS[:6]},
        "duration_ms": round(math.fsum(times), 3) if times else None,
        "cost_usd": round(math.fsum(costs), 9) if costs else None,
        "cost_basis": sorted({basis for c in cells for basis in (c["bases"] or "").split(",") if basis}),
        "unpriced": sum(c["unpriced"] for c in cells),
        **{name: sum(c[name] or 0 for c in cells) for name in COUNTS[6:]},
        "sessions": len({(c["agent"], c["session"]) for c in cells if c["session"] is not None}),
        "first": min((c["first"] for c in cells), default=0),
        "last": last or 0,
        "updated": stamp(last),
    }


def asked_for(cells: list[dict]) -> list[dict]:
    """The models the calls of some cells asked for, each with its calls and errors, the most first: `model` None for
    the calls that did not say. Beside the model that answered, this is what was asked of it."""
    found = [
        {"model": model, "calls": sum(c["calls"] or 0 for c in held), "errors": sum(c["errors"] or 0 for c in held)}
        for (model,), held in _grouped([c for c in cells if c["modelled"]], "asked_for").items()
    ]
    found = [f for f in found if f["calls"] or f["errors"]]  # a cost said once a turn is no call, and asked for nothing
    found.sort(key=lambda f: (-(f["calls"] + f["errors"]), f["model"] is None, f["model"] or ""))
    return found


def _grouped(cells: list[dict], *names: str) -> dict:
    found: dict = {}
    for cell in cells:
        found.setdefault(tuple(cell[name] for name in names), []).append(cell)
    return found


def _by_change(cells: list[dict], one_project: str | None) -> list[dict]:
    """Each change with what it cost, and under it its runs: a run is the calls of one session on that change, with
    each model that answered in it. Changes that were named come first, the one last worked on first; the calls that
    named none are one row at the end, its key None. Across projects a change is its project's; within one project
    the project is the one asked for, whichever of its checkouts a call named."""
    rows = []
    modelled = [c for c in cells if c["modelled"]]  # a tool run or an edit is no model's call
    for key, mine in (_grouped(modelled, "project", "change") if one_project is None else _grouped(modelled, "change")).items():
        project, change = key if one_project is None else (one_project, key[0])
        made = []
        for (agent, session), its in _grouped(mine, "agent", "session").items():
            models = [{"model": model, **_figures(held), "asked_for": asked_for(held)} for (model,), held in _grouped(its, "model").items()]
            models = [m for m in models if m["model"] is not None or m["calls"] or m["errors"]]  # a held call was answered by no model: it counts on its run, not as one
            models.sort(key=lambda m: (-m["calls"], m["model"] or ""))
            made.append({"agent": agent, "session": session, **_figures(its), "models": models})
        made.sort(key=lambda r: (r["first"], r["agent"], r["session"] or ""))
        rows.append({"key": change, "project": project, **_figures(mine), "runs": made})
    rows.sort(key=lambda r: (r["key"] is None, -r["last"], r["project"] or "", r["key"] or ""))
    return rows


def summary(days: int | None = 7, by: str = "project", project: str | None = None, now: float | None = None, *, among: list[str] | None = None, change: str | None = None, session: str | None = None, since: float | None = None, until: float | None = None) -> dict:
    """What was recorded in the last `days` (None: everything recorded), grouped `by` project, agent, model, day or
    change, for one project or for all: the `keika usage --format json` object, and what the panel answers. A sum is
    over what was reported; a cost is None where none was said.

    `among` is the directories that are the project (`places()`), the project's own alone without it. `change` and
    `session` keep the calls of one change or of one session; `since` and `until` are moments that take the place of
    `days`, for the cost of one stretch of a session: a turn. Every row, `total` and `unattributed` carry the same
    figures, each with `updated`, the moment of the last event counted in it; `asked` is when this answer was made.
    `unattributed` is what named no project at all, in the same stretch: it is in no project's figures."""
    if by not in BY:
        raise ValueError(f"`by` is one of {', '.join(BY)}")
    now = time.time() if now is None else now
    doc = {
        "kind": "usage", "recording": recording(), "since": settings().get("usage_since"), "days": days, "by": by, "project": project,
        "rows": [], "total": None, "sessions": 0, "projects": 0, "agents": [], "notes": list(NOTES),
        "asked": stamp(now), "among": (among or [project]) if project is not None else None, "change": change, "session": session,
        "from": stamp(since), "until": stamp(until), "unattributed": None,
    }
    if not database().is_file():
        return doc
    with closing(connect()) as db:
        cells = _cells(db, since if since is not None else 0.0 if days is None else now - days * 86400, until, by == "day")
    cells = [c for c in cells if (change is None or c["change"] == change) and (session is None or c["session"] == session)]
    doc["unattributed"] = _figures([c for c in cells if c["project"] is None])
    if project is not None:
        places_in_scope = {os.path.normcase(place) for place in doc["among"]}
        cells = [c for c in cells if c["project"] is not None and os.path.normcase(c["project"]) in places_in_scope]
    if by == "change":
        doc["rows"] = _by_change(cells, project)
    else:
        named = [c for c in cells if by != "model" or (c["modelled"] and (c["model"] is not None or c["calls"] or c["errors"]))]  # a tool, an edit or a held call belongs to no model, and counts in the total
        doc["rows"] = [{"key": key, **_figures(mine), **({"asked_for": asked_for(mine)} if by == "model" else {})} for (key,), mine in _grouped(named, by).items()]
        if by == "day":
            doc["rows"].sort(key=lambda r: r["key"], reverse=True)  # the latest day first
        else:
            doc["rows"].sort(key=lambda r: (-r["calls"], r["key"] is not None, r["key"] or ""))  # the most calls first, then by name
    doc["total"] = _figures(cells)
    doc["sessions"] = doc["total"]["sessions"]
    doc["projects"] = len({c["project"] for c in cells if c["project"] is not None})
    doc["agents"] = sorted({c["agent"] for c in cells})
    return doc
