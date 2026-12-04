"""What waits for the person: entries a model drew from an agent's transcript, each with where it came from, kept
apart from memory until the person confirms it (as it is, or edited) or rejects it. Nothing here is given to an agent.

| A candidate | |
|---|---|
| `waiting` | proposed, and in the list the panel shows first |
| `confirmed` | written as an entry (`entry` says which); the candidate keeps where it came from and nothing of what it said |
| `rejected` | not written; kept as a fingerprint of what it said, so that the same is not proposed again |

Where a candidate came from is a span of a thing at a version: lines `span` of a transcript file (`thing`) whose
text up to the last of them has the fingerprint `version`, written in the agent's session (`agent`, `model`,
`session`); and who drafted it, the model that answered at the door (`drafted_by`, `through`). The same is not
proposed twice: a candidate is left out when what it says, read without case, spacing or a final stop, is what an
entry of the project says, what a candidate of the project said (waiting, confirmed, or rejected), or what a candidate
someone rejected said for every project.

Every proposal, confirmation and rejection is a row of the audit. A rejection overwrites what the candidate said;
a confirmation moves it into the entry, which `keika memory forget` can then remove like any other."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from contextlib import closing
from pathlib import Path

from . import paths, source, store
from .places import Place, Refused

MOST = 8  # candidates one reading may propose
STATES = ("waiting", "confirmed", "rejected")
_COLUMNS = ("id", "project", "module", "checkout", "at_commit", "level", "kind", "text", "digest", "files", "agent", "model", "session", "thing", "span_first", "span_last", "version", "drafted_by", "through", "via", "proposed", "state", "decided", "entry", "edited")


def digest(text: str) -> str:
    """The fingerprint of what a candidate says, read without case, spacing or a final stop."""
    said = re.sub(r"\s+", " ", text).strip().lower().rstrip(".!;:, ")
    return hashlib.sha256(said.encode("utf-8")).hexdigest()


def _candidate(row) -> dict:
    return {
        "id": row["id"],
        "state": row["state"],
        "project": row["project"],
        "module": row["module"],
        "level": row["level"],
        "kind": row["kind"],
        "text": row["text"],
        "files": json.loads(row["files"]),
        "from": {
            "agent": row["agent"],
            "model": row["model"],
            "session": row["session"],
            "thing": row["thing"],
            "span": [row["span_first"], row["span_last"]] if row["span_first"] is not None else None,
            "version": row["version"],
            "checkout": row["checkout"],
            "commit": row["at_commit"],
        },
        "drafted": {"model": row["drafted_by"], "through": row["through"]},
        "via": row["via"],
        "proposed": store.stamp(row["proposed"]),
        "at": row["proposed"],
        "decided": store.stamp(row["decided"]),
        "entry": row["entry"],
        "edited": bool(row["edited"]),
    }


def _row(db, ident: str):
    ident = (ident or "").strip().lower()
    row = db.execute("SELECT * FROM candidate WHERE id = ?", (ident,)).fetchone()
    if row is not None:
        return row
    if len(ident) >= 4 and re.fullmatch(r"[0-9a-f]+", ident):
        rows = db.execute("SELECT * FROM candidate WHERE id LIKE ? LIMIT 2", (ident + "%",)).fetchall()
        if len(rows) == 1:
            return rows[0]
        if rows:
            raise Refused(f"{ident} starts more than one candidate's id; give more of it")
    raise Refused(f"no candidate is {ident}: `keika memory waiting` has their ids")


def _new_id(db) -> str:
    while True:
        ident = secrets.token_hex(4)
        if db.execute("SELECT 1 FROM candidate WHERE id = ? UNION SELECT 1 FROM entry WHERE id = ?", (ident, ident)).fetchone() is None:
            return ident


def _known(db, place: Place) -> tuple[set[str], set[str]]:
    """(fingerprints of what the project has, or had proposed and not rejected; fingerprints of what was rejected: in
    the project, and what was rejected as the person's own in any project)."""
    known = set()
    for row in db.execute("SELECT text FROM entry WHERE replaced_by IS NULL AND (level = 'person' OR (level = 'project' AND project = ?) OR (level = 'module' AND module = ?))", (place.project, place.module or "")):
        known.add(digest(row["text"]))
    for row in db.execute("SELECT digest FROM candidate WHERE project = ? AND state != 'rejected'", (place.project,)):
        known.add(row["digest"])
    rejected = {row["digest"] for row in db.execute("SELECT digest FROM candidate WHERE state = 'rejected' AND (project = ? OR level = 'person')", (place.project,))}
    return known, rejected


def reading(thing: str) -> dict | None:
    """Where the last reading of a transcript stopped: `{upto, digest}`, the line and the fingerprint of the text up
    to it."""
    if not paths.database().exists():
        return None
    with closing(store.connect()) as db:
        row = db.execute("SELECT * FROM reading WHERE thing = ?", (thing,)).fetchone()
    return {"upto": row["upto"], "digest": row["digest"], "at": row["at"]} if row else None


def read(thing: str, project: str, upto: int, fingerprint: str, now: float | None = None) -> None:
    """Keep where a reading of `thing` stopped."""
    now = time.time() if now is None else now
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO reading (thing, project, upto, digest, at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(thing) DO UPDATE SET project = excluded.project, upto = excluded.upto, digest = excluded.digest, at = excluded.at", (thing, project, upto, fingerprint, now))


def propose(place: Place, found: list[dict], origin: dict, drafted: dict, via: str = "command", now: float | None = None) -> dict:
    """Put what a model drew from a transcript in the list that waits for the person. `found` is what it drew, each
    `{kind, text, level, files}`; `origin` is the span it came from (`agent`, `model`, `session`, `thing`, `span`,
    `version`); `drafted` the model that drew it (`model`, `through`). What is proposed, and how many were left out:
    already known, rejected before, or not an entry at all (`refused`, each with why)."""
    if via in store.BY_AGENT and store.mode(place) != "learn":
        raise Refused(f"memory learns from agents' sessions in {place.name} only while it is set to use and learn there")
    agent = origin.get("agent") or "agent"
    model, session = origin.get("model"), origin.get("session")
    root = Path(place.checkout)
    at_commit = source.head(root)
    now = time.time() if now is None else now
    proposed, known_n, rejected_n, refused = [], 0, 0, []
    with closing(store.connect()) as db, db:
        known, rejected = _known(db, place)
        for one in found:
            if len(proposed) >= MOST:
                refused.append({"text": one.get("text"), "why": f"one reading proposes at most {MOST}"})
                continue
            try:
                kind = store._kind(str(one.get("kind") or ""))
                text = store._text(str(one.get("text") or ""))
            except Refused as why:
                refused.append({"text": one.get("text"), "why": str(why)})
                continue
            level = one.get("level") if one.get("level") in store.LEVELS else "project"
            if level == "module" and not place.module:
                level = "project"
            fingerprint = digest(text)
            if fingerprint in rejected:
                rejected_n += 1
                continue
            if fingerprint in known:
                known_n += 1
                continue
            files = []
            for spec in (one.get("files") or [])[: source.FILES]:
                try:
                    kept = source.rest(root, str(spec))
                except Refused:
                    continue  # a file the model named that is not there, or lines it does not have: left out
                if kept not in files:
                    files.append(kept)
            row = {
                "id": _new_id(db),
                "project": place.project,
                "module": place.module,
                "checkout": place.checkout,
                "at_commit": at_commit,
                "level": level,
                "kind": kind,
                "text": text,
                "digest": fingerprint,
                "files": json.dumps(files),
                "agent": agent,
                "model": model,
                "session": session,
                "thing": origin["thing"],
                "span_first": (origin.get("span") or [None, None])[0],
                "span_last": (origin.get("span") or [None, None])[1],
                "version": origin.get("version"),
                "drafted_by": drafted.get("model"),
                "through": drafted.get("through"),
                "via": via,
                "proposed": now,
                "state": "waiting",
                "decided": None,
                "entry": None,
                "edited": 0,
            }
            db.execute(f"INSERT INTO candidate ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' for _ in _COLUMNS)})", [row[c] for c in _COLUMNS])
            if via == "tools":
                note = f"written through {row['thing']}" + (f" in session {session}" if session else "") + ", for the person to confirm"
            else:
                note = f"drafted by {row['drafted_by'] or 'a model'} from {agent}'s session" + (f" {session}" if session else "") + (f", lines {row['span_first']}-{row['span_last']} of {Path(row['thing']).name}" if row["span_first"] is not None else f", {Path(row['thing']).name}")
            store._audit(db, now, "propose", row["id"], level, store._where(level, place.project, place.module), kind, store.PERSON if via == "command" else agent, via, note)
            known.add(fingerprint)
            proposed.append(row["id"])
    return {"proposed": [candidate(i) for i in proposed], "known": known_n, "rejected": rejected_n, "refused": refused}


def candidate(ident: str) -> dict:
    if not paths.database().exists():
        raise Refused("nothing waits for you: `keika memory distill TRANSCRIPT` proposes what a transcript holds")
    with closing(store.connect()) as db:
        return _candidate(_row(db, ident))


def waiting(place: Place) -> list[dict]:
    """What waits for the person in the project at `place`, oldest first: the order it was proposed in."""
    if not paths.database().exists():
        return []
    with closing(store.connect()) as db:
        rows = db.execute("SELECT * FROM candidate WHERE project = ? AND state = 'waiting' ORDER BY proposed, rowid", (place.project,)).fetchall()
    return [_candidate(r) for r in rows]


def counts(place: Place) -> dict:
    """How many candidates of the project wait, were confirmed, and were rejected."""
    found = {state: 0 for state in STATES}
    if not paths.database().exists():
        return found
    with closing(store.connect()) as db:
        for row in db.execute("SELECT state, COUNT(*) AS n FROM candidate WHERE project = ? GROUP BY state", (place.project,)):
            found[row["state"]] = row["n"]
    return found


def _waiting_one(db, ident: str):
    row = _row(db, ident)
    if row["state"] != "waiting":
        raise Refused(f"{row['id']} was {row['state']} already" + (f": it is the entry {row['entry']}" if row["entry"] else ""))
    return row


def confirm(ident: str, text: str | None = None, kind: str | None = None, level: str | None = None, via: str = "command", now: float | None = None) -> dict:
    """Write the candidate as an entry: as it is, or with what the person changed (`text`, `kind`, `level`). The entry
    carries where it came from: the agent, its model and session as the transcript says them, through `transcript`;
    the files the candidate rests on where they are now. The new entry."""
    if not paths.database().exists():
        raise Refused("nothing waits for you: `keika memory distill TRANSCRIPT` proposes what a transcript holds")
    with closing(store.connect()) as db:
        row = _waiting_one(db, ident)
    one = _candidate(row)
    level = level or one["level"]
    if level not in store.LEVELS:
        raise Refused(f"a level is one of {', '.join(store.LEVELS)}; not {level}")
    if level == "module" and not one["module"]:
        raise Refused(f"{Path(one['project']).name} was in no module when this was proposed; confirm it as the project's own or yours")
    kind = store._kind(kind) if kind else one["kind"]
    said = store._text(text) if text is not None and text.strip() else one["text"]
    edited = said != one["text"] or kind != one["kind"] or level != one["level"]
    root = next((Path(p) for p in (one["from"]["checkout"], one["project"]) if p and Path(p).is_dir()), None)
    files, dropped = [], []
    for kept in one["files"]:
        try:
            files += source.moved(root, [kept]) if root else []
        except Refused:
            dropped.append(source.label(kept))
    if root is None:
        dropped += [source.label(f) for f in one["files"]]
    now = time.time() if now is None else now
    entry = {
        "level": level,
        "project": one["project"] if level == "project" else None,
        "module": one["module"] if level == "module" else None,
        "kind": kind,
        "text": said,
        "agent": one["from"]["agent"],
        "model": one["from"]["model"],
        "session": one["from"]["session"],
        "via": "transcript",
        "origin": one["project"],
        "checkout": str(root) if root else one["from"]["checkout"],
        "at_commit": source.head(root) if root and files else one["from"]["commit"],
        "files": json.dumps(files),
        "written": now,
        "candidate": one["id"],
    }
    with closing(store.connect()) as db, db:
        if db.execute("SELECT state FROM candidate WHERE id = ?", (one["id"],)).fetchone()["state"] != "waiting":
            raise Refused(f"{one['id']} was decided while this was being written")
        entry["id"] = store._new_id(db)
        store._insert(db, entry)
        db.execute("UPDATE candidate SET state = 'confirmed', decided = ?, entry = ?, edited = ?, text = NULL WHERE id = ?", (now, entry["id"], int(edited), one["id"]))
        note = f"candidate {one['id']}" + (", edited" if edited else "") + (f"; no longer rests on {', '.join(dropped)}" if dropped else "")
        store._audit(db, now, "confirm", entry["id"], level, store._where(level, entry["project"], entry["module"]), kind, store.PERSON, via, note)
    return store.entry(entry["id"])


def reject(ident: str, via: str = "command", now: float | None = None) -> dict:
    """Leave the candidate out of memory: what it said is overwritten, and its fingerprint is kept so that the same is
    not proposed again (for every project, when it was proposed as the person's own). The candidate as it now is."""
    if not paths.database().exists():
        raise Refused("nothing waits for you: `keika memory distill TRANSCRIPT` proposes what a transcript holds")
    now = time.time() if now is None else now
    with closing(store.connect()) as db, db:
        row = _waiting_one(db, ident)
        db.execute("UPDATE candidate SET state = 'rejected', decided = ?, text = NULL WHERE id = ?", (now, row["id"]))
        store._audit(db, now, "reject", row["id"], row["level"], store._where(row["level"], row["project"], row["module"]), row["kind"], store.PERSON, via, None)
    with closing(store.connect()) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # what it said is not left in the log of writes either
    return candidate(row["id"])


def came_from(ids: list[str]) -> dict[str, dict]:
    """For entries written from a candidate: where each candidate came from and who drafted it, by candidate id."""
    ids = [i for i in ids if i]
    if not ids or not paths.database().exists():
        return {}
    with closing(store.connect()) as db:
        rows = db.execute(f"SELECT * FROM candidate WHERE id IN ({', '.join('?' for _ in ids)})", ids).fetchall()
    found = {}
    for row in rows:
        one = _candidate(row)
        found[row["id"]] = {**one["from"], "drafted": one["drafted"], "proposed": one["proposed"], "edited": one["edited"], "candidate": row["id"], "via": one["via"]}
    return found
