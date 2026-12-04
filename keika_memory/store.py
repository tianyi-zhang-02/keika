"""The memory store: what was learned, by project, module and person, every entry with its source, and an audit of
every write.

One SQLite file under Memory's own directory (`memory.db`) and the switches (`settings.json`). Three levels:

| Level | Whose | Who has it |
|---|---|---|
| `project` | one project's own | that project, in every checkout of it |
| `module` | a module's, as the engine names it (`keika projects`) | every project the engine puts in that module, while it is there |
| `person` | the person's | every project |

An entry is one or a few sentences of one kind (`KINDS`) and carries its source: who wrote this version (the person,
or an agent with its model and session), how it came (`via`), the project and checkout it was written in, the
commit that checkout was at, and the files and lines it rests on. A correction is a new entry that replaces the old
one: the old one stays, marked as replaced, so that what a newer entry replaced can be read. Forgetting an entry
removes it and every version of it; the audit keeps that it was forgotten and nothing of what it said.

Each project has its own switch, and the projects are independent of each other. It says what agents at work in
that project may do: `off` (the start: nothing is recalled and nothing learned), `use` (agents read it) and `learn`
(*use and learn*: they also write to it). The module's entries and the person's follow the switch of the project they
are read from or written in. The person reads, adds, corrects and forgets whatever it says. Every write is a row of
the audit, a switch included, with the project it was for.

Who writes is never said by the writer. The person writes through the command line and the page; an agent writes only
through the two ways the system records it (a hook, the memory tools), never by naming itself; and what is distilled
from an agent's transcript waits for the person (`waiting.py`) and is written only when they confirm it."""

from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Iterable

from . import paths, source
from .places import Place, Refused

SCHEMA = 2
LEVELS = ("project", "module", "person")
KINDS = {
    "convention": "how things are done here",
    "decision": "a choice that was made, and why",
    "fact": "how the code is",
    "lesson": "what went wrong once, and how to avoid it",
    "preference": "how the person wants the work done",
    "reference": "where something is found outside the code",
}
MODES = {"off": "off", "use": "use", "learn": "use and learn"}
VIA = ("command", "panel", "hook", "tools", "transcript", "import")
BY_PERSON = ("command", "panel")  # the person's own ways in
BY_AGENT = ("hook", "tools")  # the ways an agent writes, each recording who it is: never what it says of itself
OPS = ("add", "correct", "forget", "switch", "propose", "confirm", "reject", "import")
PERSON = "person"  # the source of what the person wrote
TEXT = 2000  # characters an entry says, at most
NAME = 200  # characters of an agent's name, a model or a session, at most
_AGENT = re.compile(r"^[a-z0-9][a-z0-9._-]{0,59}$")

_TABLES = (
    "CREATE TABLE IF NOT EXISTS entry (id TEXT PRIMARY KEY, level TEXT NOT NULL, project TEXT, module TEXT, kind TEXT NOT NULL, text TEXT NOT NULL, "
    "agent TEXT NOT NULL, model TEXT, session TEXT, via TEXT NOT NULL, origin TEXT, checkout TEXT, at_commit TEXT, files TEXT NOT NULL, "
    "written REAL NOT NULL, replaces TEXT, replaced_by TEXT, candidate TEXT)",
    "CREATE TABLE IF NOT EXISTS audit (n INTEGER PRIMARY KEY, at REAL NOT NULL, op TEXT NOT NULL, entry TEXT, level TEXT, place TEXT, kind TEXT, "
    "who TEXT NOT NULL, via TEXT NOT NULL, note TEXT)",
    "CREATE INDEX IF NOT EXISTS entry_project ON entry (level, project)",
    "CREATE INDEX IF NOT EXISTS entry_module ON entry (level, module)",
    "CREATE INDEX IF NOT EXISTS audit_at ON audit (at)",
)
# What waits for the person: what a model drew from an agent's transcript, until it is confirmed or rejected
# (`waiting.py`). Where it came from is kept the way any source is: a span of a thing at a version (here, lines of a
# transcript file whose text up to them has that fingerprint), so that the record carries to things other than code.
_WAITING = (
    "CREATE TABLE IF NOT EXISTS candidate (id TEXT PRIMARY KEY, project TEXT NOT NULL, module TEXT, checkout TEXT, at_commit TEXT, level TEXT NOT NULL, "
    "kind TEXT NOT NULL, text TEXT, digest TEXT NOT NULL, files TEXT NOT NULL, agent TEXT NOT NULL, model TEXT, session TEXT, thing TEXT NOT NULL, "
    "span_first INTEGER, span_last INTEGER, version TEXT, drafted_by TEXT, through TEXT, via TEXT NOT NULL, proposed REAL NOT NULL, "
    "state TEXT NOT NULL, decided REAL, entry TEXT, edited INTEGER NOT NULL DEFAULT 0)",
    "CREATE INDEX IF NOT EXISTS candidate_project ON candidate (project, state)",
    "CREATE INDEX IF NOT EXISTS candidate_digest ON candidate (digest)",
    "CREATE TABLE IF NOT EXISTS reading (thing TEXT PRIMARY KEY, project TEXT, upto INTEGER NOT NULL, digest TEXT NOT NULL, at REAL NOT NULL)",
)
_COLUMNS = ("id", "level", "project", "module", "kind", "text", "agent", "model", "session", "via", "origin", "checkout", "at_commit", "files", "written", "replaces", "replaced_by", "candidate")


def stamp(at: float | None) -> str | None:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at)) if at else None


# The switches, one per project.


def settings() -> dict:
    """`{"projects": {project: {"mode", "since"}}}`. A switch for the whole machine, as kept before, is not read:
    every project starts off."""
    try:
        doc = json.loads(paths.settings().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"projects": {}}
    found = doc.get("projects") if isinstance(doc, dict) else None
    if not isinstance(found, dict):
        return {"projects": {}}
    return {"projects": {str(k): v for k, v in found.items() if isinstance(v, dict) and v.get("mode") in MODES}}


def _project(where: Place | str) -> str:
    return where.project if isinstance(where, Place) else str(where)


def mode(where: Place | str) -> str:
    """What agents at work in the project may do with memory: `off` until it is switched on there, `use`, or
    `learn`."""
    return settings()["projects"].get(_project(where), {}).get("mode", "off")


def since(where: Place | str) -> str | None:
    return settings()["projects"].get(_project(where), {}).get("since")


def switches() -> dict[str, dict]:
    """Every project that is switched on, with what it is set to and since when."""
    return {k: v for k, v in settings()["projects"].items() if v.get("mode") != "off"}


def switch(where: Place | str, to: str, who: str = PERSON, via: str = "command", now: float | None = None) -> dict:
    """Set what agents at work in one project may do; that project's switch as it now is. Every other project keeps
    its own. A switch is a write, and the audit has it with the project."""
    if to not in MODES:
        raise Refused(f"memory is {', '.join(MODES)}; not {to}")
    project = _project(where)
    now = time.time() if now is None else now
    doc = settings()
    was = doc["projects"].get(project, {}).get("mode", "off")
    one = {"mode": to, "since": stamp(now) if was != to else doc["projects"].get(project, {}).get("since") or stamp(now)}
    if to == "off":
        doc["projects"].pop(project, None)
    else:
        doc["projects"][project] = one
    file = paths.settings()
    file.parent.mkdir(parents=True, exist_ok=True)
    scratch = file.with_name(file.name + ".tmp")
    scratch.write_text(json.dumps({"version": 2, **doc}, indent=2) + "\n", encoding="utf-8")
    os.replace(scratch, file)
    with closing(connect()) as db, db:
        _audit(db, now, "switch", None, "project", project, None, who, via, f"{MODES[was]} to {MODES[to]}")
    return {"project": project, **one}


# The store.


def connect() -> sqlite3.Connection:
    """The store, made on first use. Several processes may write to it (each hook is one), so writes wait for each
    other."""
    file = paths.database()
    file.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(file, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA secure_delete=ON")  # what is forgotten is overwritten, not left in a free page of the file
    for statement in (*_TABLES, *_WAITING):
        db.execute(statement)
    if db.execute("PRAGMA user_version").fetchone()[0] < SCHEMA:
        if "candidate" not in {r[1] for r in db.execute("PRAGMA table_info(entry)")}:  # a store of the first version
            db.execute("ALTER TABLE entry ADD COLUMN candidate TEXT")
        db.execute(f"PRAGMA user_version={SCHEMA}")
    return db


def _audit(db: sqlite3.Connection, at: float, op: str, entry: str | None, level: str | None, place: str | None, kind: str | None, who: str, via: str, note: str | None) -> None:
    db.execute("INSERT INTO audit (at, op, entry, level, place, kind, who, via, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (at, op, entry, level, place, kind, who, via, note))


def _where(level: str, project: str | None, module: str | None) -> str | None:
    """What a level's entry hangs on: the project's directory, the module's name, or nothing for the person's."""
    return project if level == "project" else module if level == "module" else None


def _entry(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "level": row["level"],
        "project": row["project"],
        "module": row["module"],
        "kind": row["kind"],
        "text": row["text"],
        "source": {
            "agent": row["agent"],
            "model": row["model"],
            "session": row["session"],
            "via": row["via"],
            "project": row["origin"],
            "checkout": row["checkout"],
            "commit": row["at_commit"],
            "files": json.loads(row["files"]),
        },
        "written": stamp(row["written"]),
        "at": row["written"],
        "replaces": row["replaces"],
        "replaced_by": row["replaced_by"],
        "candidate": row["candidate"],
    }


def _text(text: str | None) -> str:
    said = (text or "").strip()
    if not said:
        raise Refused("an entry says something: its text is empty")
    if len(said) > TEXT:
        raise Refused(f"an entry says at most {TEXT} characters; this one has {len(said)}")
    if any(ord(c) < 32 and c not in "\n\t" for c in said):
        raise Refused("an entry's text has a control character in it")
    return said


def _kind(kind: str) -> str:
    if kind not in KINDS:
        raise Refused(f"an entry's kind is one of {', '.join(KINDS)}; not {kind}")
    return kind


def _who(agent: str, model: str | None, session: str | None) -> tuple[str, str | None, str | None]:
    if not isinstance(agent, str) or not _AGENT.match(agent):
        raise Refused("an agent is named in lowercase letters, digits, dots, hyphens and underscores, at most 60")
    found = []
    for name, value in (("model", model), ("session", session)):
        if value is not None and (not isinstance(value, str) or not value.strip() or len(value) > NAME or any(ord(c) < 32 for c in value)):
            raise Refused(f"a {name} is one line of at most {NAME} characters")
        found.append(value.strip() if value else None)
    if agent == PERSON and any(found):
        raise Refused("what the person writes has no model and no session")
    return agent, found[0], found[1]


def _may_write(agent: str, via: str, project: str) -> str:
    """How the write came, when it may be taken. The person writes through the command line and the page; an agent
    only through a hook or the memory tools, which record who it is, and only in a project set to use and learn."""
    if via in BY_PERSON:
        if agent != PERSON:
            raise Refused("an agent writes to memory only through a hook or the memory tools, which record who it is; the command line and the page are the person's")
        return via
    if via in BY_AGENT:
        if agent == PERSON:
            raise Refused(f"what comes through {via} is an agent's: it names the agent")
        if mode(project) != "learn":
            raise Refused(f"memory learns from agents in {Path(project).name} only while it is set to use and learn there (`keika memory learn`); it is {MODES[mode(project)]}")
        return via
    raise Refused(f"an entry is written through {', '.join((*BY_PERSON, *BY_AGENT))}; not {via}")


def _new_id(db: sqlite3.Connection) -> str:
    while True:
        ident = secrets.token_hex(4)
        if db.execute("SELECT 1 FROM entry WHERE id = ?", (ident,)).fetchone() is None:
            return ident


def _insert(db: sqlite3.Connection, row: dict) -> None:
    db.execute(f"INSERT INTO entry ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' for _ in _COLUMNS)})", [row.get(c) for c in _COLUMNS])


def add(place: Place, level: str, kind: str, text: str, files: Iterable[str] = (), agent: str = PERSON, model: str | None = None, session: str | None = None, via: str = "command", now: float | None = None) -> dict:
    """Write an entry at `level` for the project at `place`, resting on `files` of its checkout (`path`,
    `path:12`, `path:10-20`). The entry as it is kept."""
    if level not in LEVELS:
        raise Refused(f"a level is one of {', '.join(LEVELS)}; not {level}")
    kind, text = _kind(kind), _text(text)
    agent, model, session = _who(agent, model, session)
    via = _may_write(agent, via, place.project)
    if level == "module" and not place.module:
        raise Refused(f"{place.name} is in no module; `keika projects move {place.project} NAME` puts it in one")
    root = Path(place.checkout)
    kept = source.rests(root, list(files))
    now = time.time() if now is None else now
    row = {
        "level": level,
        "project": place.project if level == "project" else None,
        "module": place.module if level == "module" else None,
        "kind": kind,
        "text": text,
        "agent": agent,
        "model": model,
        "session": session,
        "via": via,
        "origin": place.project,
        "checkout": place.checkout,
        "at_commit": source.head(root),
        "files": json.dumps(kept),
        "written": now,
    }
    with closing(connect()) as db, db:
        row["id"] = _new_id(db)
        _insert(db, row)
        _audit(db, now, "add", row["id"], level, _where(level, row["project"], row["module"]), kind, agent, row["via"], None)
    return entry(row["id"])


def _row(db: sqlite3.Connection, ident: str) -> sqlite3.Row:
    """The entry `ident` names: its id, or the start of one that is no other's (at least 4 characters)."""
    ident = (ident or "").strip().lower()
    row = db.execute("SELECT * FROM entry WHERE id = ?", (ident,)).fetchone()
    if row is not None:
        return row
    if len(ident) >= 4 and re.fullmatch(r"[0-9a-f]+", ident):
        rows = db.execute("SELECT * FROM entry WHERE id LIKE ? LIMIT 2", (ident + "%",)).fetchall()
        if len(rows) == 1:
            return rows[0]
        if rows:
            raise Refused(f"{ident} starts more than one entry's id; give more of it")
    raise Refused(f"no entry is {ident}: `keika memory list` has their ids")


def _chain(db: sqlite3.Connection, row: sqlite3.Row) -> list[sqlite3.Row]:
    """Every version of the entry `row` is one of, oldest first."""
    older, at = [], row
    while at["replaces"]:
        at = db.execute("SELECT * FROM entry WHERE id = ?", (at["replaces"],)).fetchone()
        if at is None:
            break
        older.append(at)
    newer, at = [], row
    while at["replaced_by"]:
        at = db.execute("SELECT * FROM entry WHERE id = ?", (at["replaced_by"],)).fetchone()
        if at is None:
            break
        newer.append(at)
    return [*reversed(older), row, *newer]


def correct(ident: str, text: str | None = None, kind: str | None = None, files: list[str] | None = None, agent: str = PERSON, model: str | None = None, session: str | None = None, via: str = "command", now: float | None = None) -> dict:
    """Replace the entry with a new version: its text, its kind, what it rests on, each as given or as it was. What
    it rested on is found again in the code as it is now, and the new version is at the commit checked out now: a
    correction with nothing else given anchors the entry to the present code. The new entry."""
    agent, model, session = _who(agent, model, session)
    if not paths.database().exists():
        raise Refused("memory holds no entry yet: `keika memory add` writes one")
    with closing(connect()) as db:
        old = _entry(_row(db, ident))
    via = _may_write(agent, via, old["source"]["project"] or "")
    if old["replaced_by"]:
        raise Refused(f"{old['id']} was replaced by {old['replaced_by']}; correct that one")
    checks = source.Checks()
    root = checks.root(old)
    if root is None:
        raise Refused(f"{old['source']['checkout'] or old['source']['project']}, where {old['id']} was written, is gone; write it again with `keika memory add`")
    kept = source.rests(root, files) if files is not None else source.moved(root, old["source"]["files"])
    now = time.time() if now is None else now
    row = {
        "level": old["level"],
        "project": old["project"],
        "module": old["module"],
        "kind": _kind(kind) if kind is not None else old["kind"],
        "text": _text(text) if text is not None else old["text"],
        "agent": agent,
        "model": model,
        "session": session,
        "via": via,
        "origin": old["source"]["project"],
        "checkout": str(root),
        "at_commit": source.head(root),
        "files": json.dumps(kept),
        "written": now,
        "replaces": old["id"],
    }
    with closing(connect()) as db, db:
        if db.execute("SELECT replaced_by FROM entry WHERE id = ?", (old["id"],)).fetchone()["replaced_by"]:
            raise Refused(f"{old['id']} was replaced while this was being written; correct the newer one")
        row["id"] = _new_id(db)
        _insert(db, row)
        db.execute("UPDATE entry SET replaced_by = ? WHERE id = ?", (row["id"], old["id"]))
        _audit(db, now, "correct", row["id"], row["level"], _where(row["level"], row["project"], row["module"]), row["kind"], agent, row["via"], f"replaces {old['id']}")
    return entry(row["id"])


def forget(ident: str, via: str = "command", now: float | None = None) -> list[str]:
    """Remove the entry and every version of it: the ids removed, oldest first. Only the person forgets. The audit
    keeps that they were forgotten, and nothing of what they said."""
    now = time.time() if now is None else now
    if not paths.database().exists():
        raise Refused("memory holds no entry yet: `keika memory add` writes one")
    with closing(connect()) as db, db:
        chain = _chain(db, _row(db, ident))
        ids = [r["id"] for r in chain]
        db.execute(f"DELETE FROM entry WHERE id IN ({', '.join('?' for _ in ids)})", ids)
        last = chain[-1]
        note = None if len(ids) == 1 else f"with {len(ids) - 1} earlier version{'s' if len(ids) > 2 else ''}: {', '.join(ids[:-1])}"
        _audit(db, now, "forget", last["id"], last["level"], _where(last["level"], last["project"], last["module"]), last["kind"], PERSON, via if via in VIA else "command", note)
    with closing(connect()) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # nor in the log of writes beside it
    return ids


def entry(ident: str, checks: source.Checks | None = None) -> dict:
    """One entry with whether it holds, and its versions (`versions`, oldest first, this one among them)."""
    checks = checks or source.Checks()
    if not paths.database().exists():
        raise Refused("memory holds no entry yet: `keika memory add` writes one")
    with closing(connect()) as db:
        row = _row(db, ident)
        versions = [_entry(r) for r in _chain(db, row)]
    found = _entry(row)
    found.update(checks.state(found))
    _came_from([found])
    found["versions"] = [{"id": v["id"], "written": v["written"], "at": v["at"], "agent": v["source"]["agent"], "model": v["source"]["model"], "kind": v["kind"], "text": v["text"]} for v in versions]
    return found


def entries(place: Place, levels: Iterable[str] = LEVELS, kind: str | None = None, replaced: bool = False, checks: source.Checks | None = None) -> list[dict]:
    """The entries the project at `place` has at `levels`, newest first, each with whether it holds. With `replaced`,
    also the versions newer ones replaced."""
    checks = checks or source.Checks()
    wanted = [level for level in LEVELS if level in set(levels)]
    clauses, args = [], []
    if "project" in wanted:
        clauses.append("(level = 'project' AND project = ?)")
        args.append(place.project)
    if "module" in wanted and place.module:
        clauses.append("(level = 'module' AND module = ?)")
        args.append(place.module)
    if "person" in wanted:
        clauses.append("level = 'person'")
    if not clauses or not paths.database().exists():  # reading makes no store
        return []
    where = "(" + " OR ".join(clauses) + ")"
    if kind is not None:
        where += " AND kind = ?"
        args.append(_kind(kind))
    if not replaced:
        where += " AND replaced_by IS NULL"
    with closing(connect()) as db:
        rows = db.execute(f"SELECT * FROM entry WHERE {where} ORDER BY written DESC, id", args).fetchall()
    found = []
    for row in rows:
        one = _entry(row)
        one.update(checks.state(one))
        found.append(one)
    return _came_from(found)


def _came_from(found: list[dict]) -> list[dict]:
    """Add to each entry written from a candidate where that came from (`source["from"]`): the span of the transcript,
    the model that drafted it, whether the person edited it."""
    from . import waiting  # it builds on the store

    origins = waiting.came_from([e["candidate"] for e in found if e.get("candidate")])
    for e in found:
        e["source"]["from"] = origins.get(e.get("candidate") or "")
    return found


def recall(place: Place, checks: source.Checks | None = None) -> list[dict]:
    """What an agent at work in the project at `place` is given: nothing while memory is off; else every entry of its
    three levels that holds or changed, never one that is gone, each with its source."""
    if mode(place) == "off":
        return []
    return [one for one in entries(place, checks=checks) if one["state"] != "gone"]


def audit(place: Place | None = None, limit: int = 50) -> list[dict]:
    """The writes, newest first: every one, or those that touched what the project at `place` has, its own switch
    among them."""
    if not paths.database().exists():
        return []
    where, args = "", []
    if place is not None:
        where = "WHERE level = 'person' OR (level = 'project' AND place = ?) OR (level = 'module' AND place = ?)"
        args = [place.project, place.module or ""]
    with closing(connect()) as db:
        rows = db.execute(f"SELECT * FROM audit {where} ORDER BY at DESC, n DESC LIMIT ?", [*args, limit]).fetchall()
    return [{"at": r["at"], "when": stamp(r["at"]), "op": r["op"], "entry": r["entry"], "level": r["level"], "place": r["place"], "kind": r["kind"], "who": r["who"], "via": r["via"], "note": r["note"]} for r in rows]


def totals() -> dict:
    """How much the store holds: entries now (`entries`), by level, versions replaced, writes audited, and the moment
    of the last write."""
    if not paths.database().exists():
        return {"entries": 0, "levels": {level: 0 for level in LEVELS}, "replaced": 0, "writes": 0, "last": None, "last_at": None}
    with closing(connect()) as db:
        levels = {r["level"]: r["n"] for r in db.execute("SELECT level, COUNT(*) AS n FROM entry WHERE replaced_by IS NULL GROUP BY level")}
        replaced = db.execute("SELECT COUNT(*) FROM entry WHERE replaced_by IS NOT NULL").fetchone()[0]
        writes, last = db.execute("SELECT COUNT(*), MAX(at) FROM audit").fetchone()
    return {"entries": sum(levels.values()), "levels": {level: levels.get(level, 0) for level in LEVELS}, "replaced": replaced, "writes": writes, "last": stamp(last), "last_at": last}
