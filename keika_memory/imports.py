"""What the agents already keep, offered to memory, and memory projected into the files the agents read.

**Import, read only.** The files Claude Code and Codex keep are read and never written:

| Agent | File | Offered as |
|---|---|---|
| Claude Code | its memory of the project and of each directory above it (`~/.claude/projects/<the directory>/memory/*.md`, each file one memory with its `type`; one longer than an entry is offered as its own description) | `user`, `feedback`: a preference, the person's; `project`: a fact, the project's; `reference`: a reference, the project's |
| Claude Code | `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md` in the checkout; `~/.claude/CLAUDE.md` | each list item or paragraph: a convention, the project's; from the person's own file, a preference, the person's |
| Codex | `AGENTS.md`, `AGENTS.override.md` in the checkout; `~/.codex/AGENTS.md`; the markdown of its memories (`~/.codex/memories`, `memories_v2`) when there is any | the same |

`CLAUDE_CONFIG_DIR` and `CODEX_HOME` move the agents' directories, as they do for the agents. Each item keeps its
source, the way any source is kept: a span of a thing at a version (the lines of the file, and the fingerprint of the
file as it was read). Nothing is ticked: an item is taken only when the person names it, and taking is merge only. An
item that says what memory already has is shown as such and not taken again; an item imported and then forgotten can
be taken again; nothing that is already in memory is changed. What memory's own projection put into a file (between
its two markers) is not offered back.

**Projection, a preview.** What the project remembers, as a section of `CLAUDE.md` or `AGENTS.md` between two markers:
the project's own entries and its module's that hold, never the person's (a repository is shared; what the person
prefers is theirs). The preview is the section and the change it would make to the file. Nothing is written into a
repository here."""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import secrets
import time
from contextlib import closing
from pathlib import Path

from . import distill, paths, source, store, waiting
from .places import Place, Refused

BEGIN = "<!-- keika-memory: begin. Made by `keika memory projection` from what this project remembers; change it through `keika memory`, not here. -->"
END = "<!-- keika-memory: end -->"
SHORTEST = 15  # characters an item says at least
BIGGEST = 2 * 1024 * 1024  # bytes of a file read at most
CLAUDE_TYPES = {"user": ("preference", "person"), "feedback": ("preference", "person"), "project": ("fact", "project"), "reference": ("reference", "project")}
TARGETS = {"claude": "CLAUDE.md", "agents": "AGENTS.md"}
_ITEM = re.compile(r"^\s{0,3}(?:[-*+]|\d{1,3}[.)])\s+")


def claude_home() -> Path:
    given = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(given).expanduser() if given else Path.home() / ".claude"


def codex_home() -> Path:
    given = os.environ.get("CODEX_HOME")
    return Path(given).expanduser() if given else Path.home() / ".codex"


def _slug(path: str) -> str:
    """The name Claude Code gives a directory's folder of projects: every character but a letter or a digit a hyphen."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def _read(file: Path) -> bytes | None:
    try:
        if not file.is_file() or file.stat().st_size > BIGGEST:
            return None
        return file.read_bytes()
    except OSError:
        return None


def _version(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def blocks(text: str) -> list[tuple[int, int, str]]:
    """The list items and paragraphs of a markdown text, each with its first and last line: no heading, no code, no
    table, nothing between memory's own markers."""
    found: list[tuple[int, int, str]] = []
    lines = text.splitlines()
    fenced = projected = False
    current: list[str] = []
    start = 0

    def close(end: int) -> None:
        nonlocal current
        if current:
            said = re.sub(r"\s+", " ", " ".join(current)).strip()
            if said:
                found.append((start, end, said))
        current = []

    for n, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith(BEGIN[:22]):
            close(n - 1)
            projected = True
            continue
        if stripped.startswith(END):
            projected = False
            continue
        if projected:
            continue
        if stripped.startswith(("```", "~~~")):
            close(n - 1)
            fenced = not fenced
            continue
        if fenced:
            continue
        if not stripped or stripped.startswith(("#", "|", "<!--", "---", "===")):
            close(n - 1)
            continue
        if _ITEM.match(line):
            close(n - 1)
            start = n
            current = [_ITEM.sub("", line, count=1)]
            continue
        if not current:
            start = n
        current.append(stripped)
    close(len(lines))
    return found


def _front(text: str) -> tuple[dict, str, int]:
    """A memory file's frontmatter (`name`, `description`, `type`, at its top or under `metadata`), its body, and the
    line its body starts at."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, 1
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            head = {}
            for line in lines[1:i]:
                key, colon, value = line.strip().partition(":")
                if colon and key in ("name", "description", "type") and value.strip():
                    head[key] = value.strip().strip('"').strip("'")
            return head, "\n".join(lines[i + 1:]), i + 2
    return {}, text, 1


def _item(agent: str, file: Path, data: bytes, where: str, first: int, last: int, text: str, kind: str, level: str) -> dict:
    thing = str(file)
    return {
        "id": hashlib.sha256(f"{thing}\n{text}".encode()).hexdigest()[:8],
        "agent": agent,
        "thing": thing,
        "where": where,
        "span": [first, last],
        "version": _version(data),
        "kind": kind,
        "level": level,
        "text": text,
    }


def _markdown(agent: str, file: Path, where: str, kind: str, level: str) -> list[dict]:
    data = _read(file)
    if data is None:
        return []
    text = data.decode("utf-8", "replace")
    return [_item(agent, file, data, where, a, b, said, kind, level) for a, b, said in blocks(text)]


def _claude_memory(directory: Path, where: str) -> list[dict]:
    found = []
    try:
        files = sorted(p for p in directory.glob("*.md") if p.name != "MEMORY.md")
    except OSError:
        return []
    for file in files:
        data = _read(file)
        if data is None:
            continue
        head, body, at = _front(data.decode("utf-8", "replace"))
        kind, level = CLAUDE_TYPES.get(head.get("type", ""), ("fact", "project"))
        said = body.strip() or head.get("description", "")
        if not said:
            continue
        at += len(body) - len(body.lstrip("\n"))  # the body's first line with something on it
        last = at + len(body.strip("\n").rstrip().splitlines()) - 1 if body.strip() else at
        label = f"{where}: {head.get('name') or file.stem}"
        if len(said) > store.TEXT and len(head.get("description", "")) >= SHORTEST:  # too long to be one entry: its own summary
            said, label = head["description"], f"{label} (its description; the whole is {len(body.strip())} characters)"
        found.append(_item("claude", file, data, label, at, max(at, last), said, kind, level))
    return found


def offered(place: Place) -> list[dict]:
    """Every item the agents keep that this project could take, each with its source and whether it is new."""
    checkout, project = Path(place.checkout), Path(place.project)
    claude, codex = claude_home(), codex_home()
    found: list[dict] = []
    seen_dirs = set()
    home = Path.home()
    above = [d for d in project.parents if d != d.parent and (not project.is_relative_to(home) or (d.is_relative_to(home) and d != home))]
    for directory in [checkout, project, *above]:  # the project, and each directory above it under the person's home
        if str(directory) in seen_dirs:
            continue
        seen_dirs.add(str(directory))
        whose = "this project" if directory in (checkout, project) else directory.name or str(directory)
        found += _claude_memory(claude / "projects" / _slug(str(directory)) / "memory", f"Claude Code's memory of {whose}")
    for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"):
        found += _markdown("claude", checkout / name, f"{name} of this project", "convention", "project")
    found += _markdown("claude", claude / "CLAUDE.md", "Claude Code's CLAUDE.md for every project", "preference", "person")
    for name in ("AGENTS.md", "AGENTS.override.md"):
        found += _markdown("codex", checkout / name, f"{name} of this project", "convention", "project")
    found += _markdown("codex", codex / "AGENTS.md", "Codex's AGENTS.md for every project", "preference", "person")
    for folder in ("memories", "memories_v2"):
        try:
            files = sorted((codex / folder).rglob("*.md"))
        except OSError:
            files = []
        for file in files[:200]:
            found += _markdown("codex", file, f"Codex's memory, {file.name}", "fact", "person")
    return _states(place, found)


def _states(place: Place, found: list[dict]) -> list[dict]:
    """Whether each item can be taken: `new`, `in memory` (memory says it already), `forgotten` (imported once, then
    forgotten: it can be taken again), `too long`. One shorter than `SHORTEST`, or that looks like it holds a key, is
    not offered at all."""
    now = {waiting.digest(e["text"]): e["id"] for e in store.entries(place)}
    before = set()
    if paths.database().exists():
        with closing(store.connect()) as db:
            before = {r["digest"] for r in db.execute("SELECT digest FROM candidate WHERE via = 'import'")}
    kept, ids = [], set()
    for one in found:
        if one["id"] in ids:
            continue
        ids.add(one["id"])
        said = waiting.digest(one["text"])
        if distill.secret(one["text"]):
            continue  # never shown, never taken
        if len(one["text"]) > store.TEXT:
            one["state"] = "too long"
        elif len(one["text"]) < SHORTEST:
            continue
        elif said in now:
            one["state"], one["entry"] = "in memory", now[said]
        elif said in before:
            one["state"] = "forgotten"
        else:
            one["state"] = "new"
        kept.append(one)
    return kept


def take(place: Place, ids: list[str], via: str = "command", now: float | None = None) -> dict:
    """Take the items named, as they are offered now: each written as an entry through `import`, with the agent whose
    file it was and the span of the file it came from. Merge only: nothing in memory is changed. What was taken, and
    what was not, with why."""
    wanted = [i.strip().lower() for i in ids if i and i.strip()]
    if not wanted:
        raise Refused("name the items to take: nothing is taken unless named (`keika memory import` lists them)")
    by_id = {one["id"]: one for one in offered(place)}
    root = Path(place.checkout)
    at_commit = source.head(root)
    now = time.time() if now is None else now
    taken, skipped = [], []
    for ident in dict.fromkeys(wanted):
        one = by_id.get(ident)
        if one is None:
            skipped.append({"id": ident, "why": "no item is offered by that id now"})
            continue
        if one["state"] not in ("new", "forgotten"):
            skipped.append({"id": ident, "why": one["state"] if one["state"] != "in memory" else f"in memory already, as {one['entry']}"})
            continue
        level = one["level"] if one["level"] != "module" or place.module else "project"
        with closing(store.connect()) as db, db:
            cid = _free(db)
            db.execute(
                "INSERT INTO candidate (id, project, module, checkout, at_commit, level, kind, text, digest, files, agent, model, session, thing, span_first, span_last, version, drafted_by, through, via, proposed, state, decided, entry, edited) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, '[]', ?, NULL, NULL, ?, ?, ?, ?, NULL, ?, 'import', ?, 'confirmed', ?, NULL, 0)",
                (cid, place.project, place.module, place.checkout, at_commit, level, one["kind"], waiting.digest(one["text"]), one["agent"], one["thing"], one["span"][0], one["span"][1], one["version"], one["where"], now, now),
            )
            entry = {
                "id": _free(db),
                "level": level,
                "project": place.project if level == "project" else None,
                "module": place.module if level == "module" else None,
                "kind": one["kind"],
                "text": one["text"],
                "agent": one["agent"],
                "model": None,
                "session": None,
                "via": "import",
                "origin": place.project,
                "checkout": place.checkout,
                "at_commit": at_commit,
                "files": "[]",
                "written": now,
                "candidate": cid,
            }
            store._insert(db, entry)
            db.execute("UPDATE candidate SET entry = ? WHERE id = ?", (entry["id"], cid))
            store._audit(db, now, "import", entry["id"], level, store._where(level, entry["project"], entry["module"]), one["kind"], store.PERSON, via, f"from {one['where']}, lines {one['span'][0]}-{one['span'][1]}")
        taken.append(store.entry(entry["id"]))
    return {"kind": "memory-imported", "taken": taken, "skipped": skipped}


def _free(db) -> str:
    while True:
        ident = secrets.token_hex(4)
        if db.execute("SELECT 1 FROM candidate WHERE id = ? UNION SELECT 1 FROM entry WHERE id = ?", (ident, ident)).fetchone() is None:
            return ident


# The projection.


def section(place: Place) -> tuple[str, dict]:
    """The section memory would put in the file: the project's own entries and its module's that hold, oldest first.
    The section, and how many it left out and why."""
    every = store.entries(place)
    kept = [e for e in reversed(every) if e["level"] in ("project", "module") and e["state"] == "holds"]
    left = {"person": sum(1 for e in every if e["level"] == "person"), "changed": sum(1 for e in every if e["level"] != "person" and e["state"] == "changed"), "gone": sum(1 for e in every if e["level"] != "person" and e["state"] == "gone")}
    lines = [BEGIN, "## What this project remembers", ""]
    if not kept:
        lines.append("Nothing yet.")
    for e in kept:
        rests = ", ".join(source.label(f) for f in e["source"]["files"])
        lines.append(f"- {e['text'].replace(chr(10), ' ')} ({e['kind']}" + (f"; the module {e['module']}'s" if e["level"] == "module" else "") + (f"; rests on {rests}" if rests else "") + ")")
    lines.append(END)
    return "\n".join(lines) + "\n", {"entries": len(kept), "left_out": left}


def projection(place: Place, target: str) -> dict:
    """The preview of the section in `CLAUDE.md` or `AGENTS.md` at the top of the checkout: the file as it is, as it
    would be, and the change between them. Nothing is written."""
    if target not in TARGETS:
        raise Refused(f"memory is projected into {', '.join(TARGETS.values())}; not {target}")
    file = Path(place.checkout) / TARGETS[target]
    data = _read(file)
    before = data.decode("utf-8", "replace") if data is not None else ""
    block, counts = section(place)
    lines = before.splitlines(keepends=True)
    begin = next((i for i, line in enumerate(lines) if line.strip().startswith(BEGIN[:22])), None)
    end = next((i for i in range(begin, len(lines)) if lines[i].strip().startswith(END)), None) if begin is not None else None
    if begin is not None and end is not None:  # memory's own section, replaced where it is
        after = "".join(lines[:begin]) + block + "".join(lines[end + 1:])
    else:  # added at the end
        after = before + ("\n" if before and not before.endswith("\n") else "") + ("\n" if before else "") + block
    diff = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile=f"a/{file.name}", tofile=f"b/{file.name}"))
    return {"kind": "memory-projection", "target": file.name, "file": str(file), "exists": data is not None, "section": block, "diff": diff, "same": before == after, **counts, "written": False}


def summary(found: list[dict]) -> dict:
    """How many items each state has."""
    counts: dict[str, int] = {}
    for one in found:
        counts[one["state"]] = counts.get(one["state"], 0) + 1
    return counts

