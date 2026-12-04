"""What an entry rests on, and whether it still holds.

An entry is written at a commit of a checkout, and may rest on files of it: a whole file, or a range of its lines.
A range is kept with a fingerprint of its text (each line without its trailing spaces), so that it is found again
after the lines above it moved, and so that a change to the lines themselves is seen. A whole file is checked for
being there.

Whether an entry holds is read from the code as it is now, never kept:

| State | When | Recalled |
|---|---|---|
| `holds` | every file it rests on is there with the text of its lines, and its commit is in the history | yes |
| `changed` | a range it rests on is no longer found as it was: the code it speaks of was edited since | yes, saying so |
| `gone` | a file it rests on is gone, its commit is no longer in the history, or the checkout it was written in and its project are both gone | no |

The commit counts only for an entry that rests on files: what the person prefers rests on no code, and stays true
when the branch it was written on is gone."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .places import Refused, git

FILES = 20  # files one entry may rest on
LINES = 400  # lines one range may cover
_RANGE = re.compile(r"^(\d+)(?:-(\d+))?$")


def _lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines()]


def _digest(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _read(file: Path) -> list[str] | None:
    try:
        return _lines(file.read_bytes().decode("utf-8", "replace"))
    except OSError:
        return None


def parse(spec: str) -> tuple[str, int | None, int | None]:
    """`path`, `path:12` or `path:10-20`: the path and the range, or no range for the whole file."""
    path, colon, lines = spec.rpartition(":")
    match = _RANGE.match(lines) if colon else None
    if not match:
        return spec, None, None
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else start
    return path, start, end


def rest(root: Path, spec: str) -> dict:
    """What `spec` names in the checkout at `root`, as an entry keeps it: `{path, start, end, digest}`, the path
    relative to the checkout. Refused when the file is not there, lies outside the checkout, or has no such lines."""
    given, start, end = parse(spec)
    if not given:
        raise Refused(f"`{spec}` names no file")
    root = root.resolve()
    file = (root / given).resolve()
    if not file.is_relative_to(root):
        raise Refused(f"{given} is outside {root}")
    if not file.is_file():
        raise Refused(f"{given} is not a file in {root}")
    relative = file.relative_to(root).as_posix()
    if start is None:
        return {"path": relative, "start": None, "end": None, "digest": None}
    lines = _read(file) or []
    if start < 1 or end < start or end > len(lines):
        raise Refused(f"{relative} has {len(lines)} lines; {start}-{end} is not a range of them")
    if end - start + 1 > LINES:
        raise Refused(f"a range covers at most {LINES} lines; {relative}:{start}-{end} covers {end - start + 1}")
    return {"path": relative, "start": start, "end": end, "digest": _digest(lines[start - 1:end])}


def rests(root: Path, specs: list[str]) -> list[dict]:
    """Every file `specs` names, each once."""
    if len(specs) > FILES:
        raise Refused(f"an entry rests on at most {FILES} files")
    found: list[dict] = []
    for spec in specs:
        one = rest(root, spec)
        if one not in found:
            found.append(one)
    return found


def head(root: Path) -> str | None:
    """The commit the checkout is at, or None outside git or before the first commit."""
    said = git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    return (said.strip() or None) if said else None


def locate(lines: list[str], one: dict) -> tuple[int, int] | None:
    """Where the range `one` is in `lines` now: where it was, else the nearest place its text is found; None when its
    text is nowhere."""
    n = one["end"] - one["start"] + 1
    at = one["start"] - 1
    if at + n <= len(lines) and _digest(lines[at:at + n]) == one["digest"]:
        return one["start"], one["end"]
    found = [i for i in range(len(lines) - n + 1) if _digest(lines[i : i + n]) == one["digest"]]
    if not found:
        return None
    i = min(found, key=lambda k: abs(k - at))
    return i + 1, i + n


def moved(root: Path, kept: list[dict]) -> list[dict]:
    """The same files and ranges, at the lines where they are now in the checkout at `root`. Refused when one is no
    longer there: what the entry rests on now must then be named again."""
    now = []
    for one in kept:
        file = root / one["path"]
        if not file.is_file():
            raise Refused(f"{one['path']}, which it rested on, is gone; name what it rests on now with --file")
        if one["start"] is None:
            now.append(dict(one))
            continue
        where = locate(_read(file) or [], one)
        if where is None:
            raise Refused(f"the lines {one['start']}-{one['end']} of {one['path']} it rested on are not there any more; name what it rests on now with --file")
        now.append({**one, "start": where[0], "end": where[1]})
    return now


def label(one: dict) -> str:
    """`path`, `path:12` or `path:10-20`."""
    if one["start"] is None:
        return one["path"]
    return f"{one['path']}:{one['start']}" + ("" if one["end"] == one["start"] else f"-{one['end']}")


class Checks:
    """Whether entries hold, read from the code as it is now. One instance per question asked: what it read of a
    file or of the history is read once."""

    def __init__(self) -> None:
        self._files: dict[str, list[str] | None] = {}
        self._commits: dict[tuple[str, str], bool] = {}

    def _file(self, file: Path) -> list[str] | None:
        key = str(file)
        if key not in self._files:
            self._files[key] = _read(file) if file.is_file() else None
        return self._files[key]

    def in_history(self, root: Path, commit: str) -> bool:
        """Whether the commit is in the history: an ancestor of what is checked out, or on some branch or tag."""
        key = (str(root), commit)
        if key not in self._commits:
            reachable = git(root, "merge-base", "--is-ancestor", commit, "HEAD") is not None
            if not reachable:
                said = git(root, "for-each-ref", "--contains", commit, "--count=1", "--format=%(refname)")
                reachable = bool(said and said.strip())
            self._commits[key] = reachable
        return self._commits[key]

    def root(self, entry: dict) -> Path | None:
        """Where the files are read: the checkout it was written in while it is there, else its project's."""
        for given in (entry["source"]["checkout"], entry["source"]["project"]):
            if given and Path(given).is_dir():
                return Path(given)
        return None

    def state(self, entry: dict) -> dict:
        """`{state, why, rests}`: `holds`, `changed` or `gone`, one sentence for why when it does not hold, and each
        file and range it rests on with where it is now (`now`: the lines, or None)."""
        files = entry["source"]["files"]
        if not files:
            return {"state": "holds", "why": None, "rests": []}
        root = self.root(entry)
        if root is None:
            where = entry["source"]["checkout"] or entry["source"]["project"]
            return {"state": "gone", "why": f"{where}, where it was written, is gone", "rests": [{**f, "now": None} for f in files]}
        report, gone, changed = [], [], []
        for one in files:
            lines = self._file(root / one["path"])
            if lines is None:
                gone.append(one["path"])
                report.append({**one, "now": None})
                continue
            if one["start"] is None:
                report.append({**one, "now": None})
                continue
            where = locate(lines, one)
            if where is None:
                changed.append(label(one))
            report.append({**one, "now": list(where) if where else None})
        commit = entry["source"]["commit"]
        if gone:
            why = f"{', '.join(gone)}, which it rests on, {'is' if len(gone) == 1 else 'are'} gone"
            return {"state": "gone", "why": why, "rests": report}
        if commit and not self.in_history(root, commit):
            return {"state": "gone", "why": f"the commit {commit[:12]} it was written at is gone from the history", "rests": report}
        if changed:
            return {"state": "changed", "why": f"{', '.join(changed)}, which it rests on, changed since", "rests": report}
        return {"state": "holds", "why": None, "rests": report}
