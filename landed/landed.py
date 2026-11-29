"""What landed on a branch, change by change: who brought each one, what it touched, what Landed would have said
about it when it landed, and what happened to those files afterwards.

A change is one commit on the first-parent line of the branch: on a branch that squashes or rebases that is every
commit, and a merge commit counts as the whole of what it merged, so on a repository that merges pull requests a
change is a pull request. Each is judged as `check` and `triage` would have judged it when it landed: the tree at the
commit against the tree at its first parent, with history read up to that parent, so the author of the change does
not count as having maintained what they changed. Afterwards is read from history as well: whether a commit whose
subject says fix or revert touched the changed files within the window, whether the change was reverted, and whether
the files that usually change with the changed files and were left alone were touched soon after. The window has to
close before an outcome is known, so the latest changes have none yet.

Per person this is how much review work each one brought and how much of it asked for attention: git records who
changed code, not who reviewed it, so nothing here says a change was looked at (a `Reviewed-by` trailer is listed
when the project writes one). Per finding kind it is how often the changes that carried it were followed by a fix,
against the changes that did not: the record of what each kind foretold on this repository, as counts, not a score.

Each change's record apart from its outcome is kept in the cache under the commit, its base, the version and the
settings that shape the analysis, so a later run reads only what landed since.
"""

from __future__ import annotations

import dataclasses
import json
import re
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, cache, companions, gitlog, inventory, meta, symbols
from . import since as since_mod
from .analyze import analyze
from .config import Config
from .ownership import LISTED_MIN
from .since import SEVERITIES

DAYS = 30  # how far back the branch is read
WINDOW_DAYS = 30  # how long after a change a fix to its files still counts as its outcome
LISTED = 30  # changes in the page's table
MIN_CHANGES = 5  # fewer changes carrying a finding kind say little about what it foretells
BULK = 50  # a change of more code files than this has its definitions left unread: nobody reads one by definition
AREAS = 2  # areas named per person
NAMESPACE = f"landed/{1}"  # the cache namespace of a change's record; bump the number when the record's shape changes
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # what the first commit is compared with
PULL = re.compile(r"^Merge pull request #(\d+) from (\S+)")  # a merge commit GitHub writes
SQUASH = re.compile(r"\(#(\d+)\)\s*$")  # a squash commit GitHub writes
REVERTS = re.compile(r"This reverts commit ([0-9a-f]{40})")  # what `git revert` writes into the body

NOTES = [
    "A change is one commit on the first-parent line of the branch: every commit where pull requests are squashed or rebased, and where they are merged "
    "the merge commit, which counts as the whole pull request. A merge is credited to the person with most commits in it; who merged it is listed apart.",
    "Each change is judged as `check` would have judged it when it landed: the tree at the commit against the tree at its first parent, with history read "
    "up to that parent, so the author does not count as having maintained what they changed. The companions and the definitions follow the same rule.",
    "Afterwards is read from history: a commit whose subject says fix, bugfix, hotfix or revert and touches a changed code file within the window, by its "
    "commit date, under the name the file had then; a revert is a commit whose message names the change. The window has to close before an outcome is "
    "known, so the latest changes have none yet.",
    "Git records who changed code, not who reviewed it: the people here are those who brought the changes, and the numbers are how much of what they "
    "brought asked for attention, not a judgement of their work. A `Reviewed-by` trailer is listed when the project writes one; reviews kept on a "
    "forge are invisible.",
    f"What a finding kind foretold is a count over the changes whose window has closed, carrying the kind against not carrying it; fewer than {MIN_CHANGES} "
    "changes carrying it say little, and no kind is weighted or scored.",
    "A change's record apart from its outcome is kept in the cache, keyed by the commit, its base, the version and the settings; a later run evaluates "
    "only what landed since.",
]


class LandedError(ValueError):
    pass


@dataclass
class Landing:
    """One commit on the first-parent line."""

    sha: str
    base: str | None  # the first parent; None for the first commit
    when: int  # committer time: when it landed
    name: str
    email: str
    subject: str
    body: str
    merge: bool


def _git(root: Path, *args: str, check: bool = True) -> str:
    try:
        return since_mod._git(root, *args, check=check)
    except since_mod.CheckError as exc:
        raise LandedError(str(exc)) from exc


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def landings(root: Path, branch: str, now: float, days: int) -> list[Landing]:
    """The commits on the first-parent line of `branch` that landed in the last `days` days, oldest first."""
    if _git(root, "rev-parse", "--is-inside-work-tree", check=False).strip() != "true":
        raise LandedError("landed needs a git repository")
    if not _git(root, "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}", check=False).strip():
        raise LandedError(f"`{branch}` is not a commit, branch or tag in this repository")
    listing = _git(root, "log", "-z", "--first-parent", "--format=%H%x09%P%x09%ct%x09%aN%x09%aE%x09%s%x09%b", branch)
    cut = now - days * 86400
    found: list[Landing] = []
    for record in listing.split("\0"):
        record = record.lstrip("\n")
        if not record:
            continue
        sha, parents, stamp, name, email, subject, body = (record.split("\t", 6) + [""] * 7)[:7]
        if not stamp.isdigit() or int(stamp) < cut:
            continue
        p = parents.split()
        found.append(Landing(sha, p[0] if p else None, int(stamp), name, email, subject, body.strip(), len(p) > 1))
    found.sort(key=lambda l: (l.when, l.sha))
    return found


def _pull(landing: Landing) -> tuple[int | None, str | None, str]:
    """(pull request number, the branch it came from, a title): from the subject GitHub writes for a merge, whose
    body's first line is the pull request's title, or for a squash; else the subject alone."""
    m = PULL.match(landing.subject)
    if m:
        title = next((line.strip() for line in landing.body.splitlines() if line.strip()), landing.subject)
        return int(m.group(1)), m.group(2), title
    m = SQUASH.search(landing.subject)
    if m:
        return int(m.group(1)), None, landing.subject[: m.start()].rstrip()
    return None, None, landing.subject


def _brought_by(root: Path, landing: Landing) -> tuple[tuple[str, str], list[dict], str | None]:
    """((name, email) of the person who brought the change, the people whose commits a merge holds with their commit
    counts, most first, and who merged it): the author of a plain commit; for a merge, the person with most commits
    in what it merged, and the merge's own author as the merger."""
    if not landing.merge:
        return (landing.name, landing.email), [], None
    counts: Counter[str] = Counter()
    seen: dict[str, tuple[str, str]] = {}
    for line in _git(root, "log", "--no-merges", "--format=%aN%x09%aE", f"{landing.sha}^1..{landing.sha}").splitlines():
        name, _, email = line.partition("\t")
        key = gitlog.identity(name, email)
        counts[key] += 1
        seen.setdefault(key, (name, email))
    if not counts:
        return (landing.name, landing.email), [], None
    people = [{"name": seen[k][0], "commits": n} for k, n in counts.most_common()]
    return seen[counts.most_common(1)[0][0]], people, landing.name


def _reviewers(root: Path, landing: Landing) -> list[str]:
    """The `Reviewed-by` trailers of the change's commits, names only, in order, once each."""
    span = (f"{landing.sha}^1..{landing.sha}",) if landing.merge else ("-1", landing.sha)
    out = _git(root, "log", "--format=%(trailers:key=Reviewed-by,valueonly,separator=%x0a)", *span)
    names: list[str] = []
    for line in out.splitlines():
        name = line.partition("<")[0].strip()
        if name and "@" not in name and name not in names:
            names.append(name)
    return names


# --- one change ------------------------------------------------------------------------------------------------------


def _settings(cfg: Config) -> dict:
    return {k: getattr(cfg, k) for k in ("active_days", "dormant_days", "owner_inactive_days", "keep", "exclude", "entry", "ignore_authors")}


def record_key(landing: Landing, cfg: Config) -> str:
    return cache.digest(json.dumps([landing.sha, landing.base, __version__, _settings(cfg)], sort_keys=True))


def _skipped(reason: str, structure: str = "skipped") -> dict:
    return {"available": structure != "unavailable", "structure": structure, "reason": reason, "findings": [], "summary": {s: 0 for s in SEVERITIES}, "modules": [], "companions": [], "definitions": {"available": False, "reason": reason}}


def evaluate(root: Path, prefix: str, cfg: Config, skip: list[str], landing: Landing, author: str) -> dict:
    """A change's record apart from its outcome: the files, what `check` would have found, the companions it left
    untouched, the definitions it touched, and which of its code lies outside the areas `author` (an identity)
    maintained before it. Nothing here reads anything after the change."""
    base = landing.base or EMPTY_TREE
    changed = gitlog.diff(root, base, landing.sha)
    if changed is None:
        raise LandedError(f"git could not read what {landing.sha[:9]} changed")
    changed = {p: c for p, c in sorted(changed.items()) if not inventory.matches(p, skip)}
    code = {p: c for p, c in changed.items() if (lang := inventory.language_of(p)) is not None and lang.kind == "code"}
    rows = []
    for path, c in changed.items():
        row = {"path": path, "change": c.state, "added": c.added, "deleted": c.deleted, "lines": c.lines, "code": path in code}
        if c.origin:
            row["from"] = c.origin
        rows.append(row)
    files = {
        "total": len(rows),
        "code": len(code),
        "other": len(rows) - len(code),
        "added": sum(c.state == "added" for c in code.values()),
        "modified": sum(c.state == "modified" for c in code.values()),
        "moved": sum(c.state == "moved" for c in code.values()),
        "deleted": sum(c.state == "deleted" for c in code.values()),
        "lines": sum(c.lines for c in code.values()),
        "other_lines": sum(c.lines for p, c in changed.items() if p not in code),
        "tests": 0,
    }
    out = {"files": files, "changed_files": rows, "outside": {"available": False, "reason": "no code changed"}}
    if landing.base is None:
        out["eval"] = _skipped("the first commit of the repository has no base to compare with", "unavailable")
        out["outside"] = {"available": False, "reason": "the first commit has no history before it"}
        return out
    if not code:
        out["eval"] = _skipped("no-code-changes")
        return out
    quiet = dataclasses.replace(cfg, review_days=0)
    when = float(landing.when)
    try:
        with tempfile.TemporaryDirectory(prefix="landed-landed-") as scratch:
            base_dir, head_dir = Path(scratch, "base"), Path(scratch, "head")
            base_dir.mkdir()
            head_dir.mkdir()
            since_mod.extract_tree(root, base, prefix, base_dir, skip)
            since_mod.extract_tree(root, landing.sha, prefix, head_dir, skip)
            base_a = analyze(base_dir, quiet, now=when)
            head_a = analyze(head_dir, quiet, now=when, rev=base, history=root)
        compared = since_mod.compare(base_a, head_a, changed)
    except since_mod.CheckError as exc:
        out["eval"] = _skipped(f"git could not read this change: {exc}", "unavailable")
        out["outside"] = {"available": False, "reason": "the change could not be read"}
        return out
    for row in rows:
        rec = head_a.records.get(row["path"]) or base_a.records.get(row["path"])
        row["test"] = bool(rec is not None and rec.is_test)
    files["tests"] = sum(r["test"] for r in rows if r["code"])
    grouped = companions.compute(root, base, when, [{"path": p} for p in code], set(changed), head_a.records)
    out["eval"] = {
        "available": True,
        "structure": "complete",
        "reason": None,
        "findings": compared["findings"],
        "summary": {s: sum(f["severity"] == s for f in compared["findings"]) for s in SEVERITIES},
        "modules": compared["modules_touched"],
        "companions": grouped,
        "definitions": _definitions(root, base, landing.sha, code),
    }
    own = head_a.ownership
    if own is None:
        out["outside"] = {"available": False, "reason": "no usable history before this change"}
    else:
        outside: list[str] = []
        for path, c in code.items():
            fo = own.files.get(path)
            if c.state == "deleted" or fo is None or not fo.shares:
                continue  # new code, or code nobody had maintained yet, is nobody's area
            holders = {w for w, s in fo.shares.items() if s >= LISTED_MIN} or {max(fo.shares, key=lambda w: (fo.shares[w], w))}
            if author not in holders:
                outside.append(path)
        out["outside"] = {"available": True, "files": outside, "lines": sum(code[p].lines for p in outside)}
    return out


def _definitions(root: Path, base: str, sha: str, code: dict[str, gitlog.FileChange]) -> dict:
    if len(code) > BULK:
        return {"available": False, "reason": f"a change of more than {BULK} code files; its definitions were not read"}
    files = [(p, c.state, c.origin, lang.name if (lang := inventory.language_of(p)) else None) for p, c in code.items()]
    try:
        found = symbols.compute(root, base, files, head=sha)
    except since_mod.CheckError as exc:
        return {"available": False, "reason": f"git could not read the definitions: {exc}"}
    per_file = {p: {k: s[k] for k in ("changed", "added", "removed")} for p, s in found.items() if s.get("available")}
    unread = sorted(p for p, s in found.items() if not s.get("available"))
    return {
        "available": True,
        "files": per_file,
        "unread": unread,
        "changed": sum(len(s["changed"]) for s in per_file.values()),
        "added": sum(len(s["added"]) for s in per_file.values()),
        "removed": sum(len(s["removed"]) for s in per_file.values()),
    }


# --- afterwards -----------------------------------------------------------------------------------------------------


def afterwards(root: Path, start: int) -> tuple[dict[str, list[tuple[int, str, str, bool]]], dict[str, dict]]:
    """Per path, the commits (merges apart) that touched it after `start`, as (when, sha, subject, fix) oldest first;
    and per reverted commit id, the commit that reverted it. Paths are the names at the time of each commit."""
    listing = _git(root, "log", "--no-merges", "--format=%H%x09%ct")
    inside = [sha for sha, _, stamp in (line.partition("\t") for line in listing.splitlines()) if stamp.isdigit() and int(stamp) > start]
    touches: dict[str, list[tuple[int, str, str, bool]]] = defaultdict(list)
    reverts: dict[str, dict] = {}
    if not inside:
        return touches, reverts
    body = gitlog._git_text(
        root, "log", "-z", "--no-walk=unsorted", "--stdin", "--relative", "--name-only", "-M", "--format=%x1e%H%x09%ct%x09%s%x09%b",
        stdin="\n".join(inside) + "\n",
    )  # fmt: skip
    if body is None:
        raise LandedError("git could not read what happened after the changes")
    current: tuple[int, str, str, bool] | None = None
    for record in body.split("\0"):
        record = record.lstrip("\n")
        if record.startswith("\x1e"):
            sha, stamp, subject, text = (record[1:].split("\t", 3) + [""] * 4)[:4]
            when = int(stamp) if stamp.isdigit() else 0
            current = (when, sha, subject, bool(gitlog.FIX_SUBJECT.match(subject)))
            for m in REVERTS.finditer(text):
                reverts.setdefault(m.group(1), {"sha": sha[:9], "when": _day(when), "subject": subject})
        elif record and current is not None:
            touches[record].append(current)
    for found in touches.values():
        found.sort()
    return touches, reverts


def outcome(landing: Landing, paths: Sequence[str], untouched: Sequence[str], touches, reverts: dict, now: float, window: int) -> dict:
    """What happened to the change's code files (`paths`) and to the companions it left `untouched` within `window`
    days of its landing."""
    end = landing.when + window * 86400
    fixes: dict[str, dict] = {}
    touched: set[str] = set()
    for path in paths:
        for when, sha, subject, fix in touches.get(path, ()):
            if landing.when < when <= end:
                touched.add(path)
                if fix:
                    f = fixes.setdefault(sha, {"sha": sha[:9], "when": _day(when), "stamp": when, "subject": subject, "files": []})
                    if path not in f["files"]:
                        f["files"].append(path)
    ordered = sorted(fixes.values(), key=lambda f: (f["stamp"], f["sha"]))
    for f in ordered:
        del f["stamp"]
    return {
        "known": now >= end,
        "window_days": window,
        "fixed": bool(fixes),
        "fixed_files": sorted({p for f in fixes.values() for p in f["files"]}),
        "fix_commits": len(fixes),
        "fixes": ordered[:3],
        "touched_files": len(touched),
        "reverted_by": reverts.get(landing.sha),
        "companions_untouched": len(untouched),
        "companions_touched": [c for c in untouched if any(landing.when < t <= end for t, *_ in touches.get(c, ()))],
    }


# --- the whole ------------------------------------------------------------------------------------------------------


def compute(root: Path, cfg: Config, branch: str = "HEAD", days: int = DAYS, window: int = WINDOW_DAYS, now: float | None = None, log: Callable[[str], None] | None = None) -> dict:
    """The JSON-ready record of what landed on `branch` in the last `days` days, as the commands print it."""
    root = Path(root).resolve()
    now = time.time() if now is None else now
    found = landings(root, branch, now, days)
    prefix = _git(root, "rev-parse", "--show-prefix").strip()
    skip = [*inventory.DEFAULT_EXCLUDES, *cfg.exclude]
    store = cfg.store
    changes: list[dict] = []
    from_cache = 0
    if store is not None:
        store.held = True
    try:
        pending = [(l, record_key(l, cfg)) for l in found]
        kept = {key: store.get(NAMESPACE, key) for _, key in pending} if store is not None else {}
        todo = sum(1 for _, key in pending if kept.get(key) is None)
        if log and found:
            log(f"{len(found)} change{'s' if len(found) != 1 else ''} landed on {branch} in the last {days} days; {len(found) - todo} evaluated by an earlier run, {todo} to evaluate")
        done = 0
        for landing, key in pending:
            who, people, merged_by = _brought_by(root, landing)
            identity = gitlog.identity(*who)
            record = kept.get(key)
            if record is not None:
                from_cache += 1
            else:
                record = evaluate(root, prefix, cfg, skip, landing, identity)
                if store is not None:
                    store.put(NAMESPACE, key, record)
                done += 1
                if log and (done % 10 == 0 or done == todo):
                    log(f"{done} of {todo} evaluated")
            pull, from_branch, title = _pull(landing)
            changes.append({
                "sha": landing.sha[:9],
                "when": _day(landing.when),
                "landed": landing.when,
                "merge": landing.merge,
                "pull": pull,
                "from": from_branch,
                "title": title,
                "subject": landing.subject,
                "by": {"name": who[0], "bot": gitlog.is_ignored(who[0], who[1], cfg.ignore_authors), "_key": identity},
                "people": people,
                "merged_by": merged_by,
                "reviewers": _reviewers(root, landing),
                **record,
            })
    finally:
        if store is not None:
            store.held = False
            store.save()
    touches, reverts = afterwards(root, found[0].when) if found else ({}, {})
    by_sha = {l.sha[:9]: l for l in found}
    for c in changes:
        paths = [r["path"] for r in c["changed_files"] if r["code"] and r["change"] != "deleted"]
        untouched = [g["path"] for g in c["eval"]["companions"]]
        c["outcome"] = outcome(by_sha[c["sha"]], paths, untouched, touches, reverts, now, window)
    people = _people(changes)
    for c in changes:
        del c["by"]["_key"]
    changes.reverse()  # newest first, as a page reads
    head = gitlog.commit_id(root, "HEAD")
    tip = gitlog.commit_id(root, branch)
    known = [c for c in changes if c["outcome"]["known"]]
    result = {
        "schema_version": meta.SCHEMA_VERSION,
        "tool": {"name": "landed", "version": __version__},
        "generated_at": meta.stamp(now),
        "repo": {"name": root.name},
        "kind": "landed",
        "meta": meta.block(now, root, gitlog.GitState(True, None, head, tip), analysis={"changes": len(changes), "evaluated": len(changes) - from_cache, "from_cache": from_cache}),
        "settings": {"branch": branch, "days": days, "window_days": window, "fix_subject": gitlog.FIX_SUBJECT.pattern},
        "range": {"first": changes[-1]["when"] if changes else None, "last": changes[0]["when"] if changes else None},
        "summary": {
            "changes": len(changes),
            "pulls": sum(c["pull"] is not None for c in changes),
            "merges": sum(c["merge"] for c in changes),
            "code_lines": sum(c["files"]["lines"] for c in changes),
            "other_lines": sum(c["files"]["other_lines"] for c in changes),
            "code_files": sum(c["files"]["code"] for c in changes),
            "people": sum(not p["bot"] for p in people),
            "bots": sum(p["bot"] for p in people),
            "with_findings": sum(_asks(c) for c in changes),
            "findings": {s: sum(c["eval"]["summary"][s] for c in changes) for s in SEVERITIES},
            "no_tests": sum(_untested(c) for c in changes),
            "outside_lines": sum(c["outside"]["lines"] for c in changes if c["outside"]["available"]),
            "known": len(known),
            "fixed_after": sum(c["outcome"]["fixed"] for c in known),
            "reverted": sum(c["outcome"]["reverted_by"] is not None for c in changes),
            "from_cache": from_cache,
        },
        "people": people,
        "foretold": _foretold(changes),
        "changes": changes,
        "notes": NOTES,
    }
    return result


def _asks(c: dict) -> bool:
    return c["eval"]["summary"]["warn"] + c["eval"]["summary"]["block"] > 0


def _untested(c: dict) -> bool:
    return c["files"]["code"] > 0 and c["files"]["tests"] == 0 and c["eval"]["structure"] == "complete"


def _area(path: str, modules: Sequence[str]) -> str:
    """The module a changed file falls in: the longest module name that is a directory prefix of it, else its directory."""
    best = max((m for m in modules if path == m or path.startswith(m.rstrip("/") + "/")), key=len, default=None)
    return best if best is not None else (path.rpartition("/")[0] or ".")


def _people(changes: Sequence[dict]) -> list[dict]:
    rows: dict[str, dict] = {}
    areas: dict[str, Counter[str]] = defaultdict(Counter)
    for c in changes:
        key = c["by"]["_key"]
        row = rows.setdefault(key, {"name": c["by"]["name"], "bot": c["by"]["bot"], "changes": 0, "pulls": 0, "lines": 0, "files": 0, "with_findings": 0, "findings": {s: 0 for s in SEVERITIES}, "no_tests": 0, "outside": {"available": False, "lines": 0, "files": 0}, "areas": []})
        row["changes"] += 1
        row["pulls"] += c["pull"] is not None
        row["lines"] += c["files"]["lines"]
        row["files"] += c["files"]["code"]
        row["with_findings"] += _asks(c)
        for s in SEVERITIES:
            row["findings"][s] += c["eval"]["summary"][s]
        row["no_tests"] += _untested(c)
        if c["outside"]["available"]:
            row["outside"] = {"available": True, "lines": row["outside"]["lines"] + c["outside"]["lines"], "files": row["outside"]["files"] + len(c["outside"]["files"])}
        for r in c["changed_files"]:
            if r["code"]:
                areas[key][_area(r["path"], c["eval"]["modules"])] += r["lines"]
    for key, row in rows.items():
        row["areas"] = [{"name": a, "lines": n} for a, n in sorted(areas[key].items(), key=lambda kv: (-kv[1], kv[0]))[:AREAS]]
    return sorted(rows.values(), key=lambda r: (r["bot"], -r["changes"], -r["lines"], r["name"]))


def _foretold(changes: Sequence[dict]) -> dict:
    """Over the changes whose window has closed and that changed code: per finding kind, how many carried it and how
    many of those were followed by a fix, against the changes that did not carry it."""
    known = [c for c in changes if c["outcome"]["known"] and c["eval"]["structure"] == "complete"]

    def split(carrying: Callable[[dict], bool]) -> dict:
        yes = [c for c in known if carrying(c)]
        no = [c for c in known if not carrying(c)]
        return {"changes": len(yes), "fixed": sum(c["outcome"]["fixed"] for c in yes), "others": len(no), "others_fixed": sum(c["outcome"]["fixed"] for c in no), "enough": len(yes) >= MIN_CHANGES}

    severity = {f["kind"]: f["severity"] for c in changes for f in c["eval"]["findings"]}
    order = {s: i for i, s in enumerate(reversed(SEVERITIES))}
    kinds = [
        {"kind": kind, "severity": severity[kind], **split(lambda c, k=kind: any(f["kind"] == k for f in c["eval"]["findings"]))}
        for kind in sorted(severity, key=lambda k: (order[severity[k]], k))
    ]
    untouched = [(c, path) for c in known for path in (g["path"] for g in c["eval"]["companions"])]
    return {
        "known_changes": len(known),
        "kinds": kinds,
        "any_finding": split(_asks),
        "companions": {"changes": sum(1 for c in known if c["eval"]["companions"]), "untouched": len(untouched), "touched_after": sum(1 for c, path in untouched if path in c["outcome"]["companions_touched"])},
    }


# --- the page --------------------------------------------------------------------------------------------------------


def _n(value: int) -> str:
    return f"{value:,}"


def _share(part: int, whole: int) -> str:
    return f"{part} ({round(100 * part / whole)}%)" if whole else "-"


def _clip(text: str, size: int = 64) -> str:
    text = " ".join(text.split())
    return text if len(text) <= size else text[: size - 1].rstrip() + "…"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{_n(n)} {one if n == 1 else (many or one + 's')}"


def _what(c: dict) -> str:
    f = c["files"]
    if not f["code"]:
        return f"{_plural(f['other'], 'file')}, no code" if f["other"] else "nothing"
    parts = [f"{_plural(f['code'], 'code file')} +{_n(sum(r['added'] for r in c['changed_files'] if r['code']))} −{_n(sum(r['deleted'] for r in c['changed_files'] if r['code']))}"]
    d = c["eval"]["definitions"]
    if d.get("available"):
        n = d["changed"] + d["added"] + d["removed"]
        if n:
            parts.append(_plural(n, "definition"))
    if f["code"] and not f["tests"] and c["eval"]["structure"] == "complete":
        parts.append("no test")
    return ", ".join(parts)


def _findings(c: dict) -> str:
    e = c["eval"]
    if e["structure"] == "unavailable":
        return "unavailable"
    if e["structure"] == "skipped":
        return "-"
    parts = [f"{f['severity']}: {f['kind']}" for f in e["findings"] if f["severity"] != "info"]
    if e["companions"]:
        parts.append(f"{_plural(len(e['companions']), 'companion')} untouched")
    return "; ".join(parts) if parts else "none"


def _after(c: dict) -> str:
    o = c["outcome"]
    parts = []
    if o["reverted_by"]:
        parts.append(f"reverted {o['reverted_by']['when']}")
    if o["fixed"]:
        first = o["fixes"][0]
        parts.append(f"fixed {first['when']}: " + ", ".join(f"`{p}`" for p in first["files"][:2]) + (f" and {len(o['fixed_files']) - 2} more" if len(o["fixed_files"]) > 2 else ""))
    if o["companions_touched"]:
        parts.append(f"{_plural(len(o['companions_touched']), 'companion')} touched after")
    if not parts:
        return "nothing in the window" if o["known"] else "too recent"
    return "; ".join(parts) + ("" if o["known"] else " (window open)")


def markdown(result: dict, limit: int = LISTED) -> str:
    s, st, fore = result["summary"], result["settings"], result["foretold"]
    changes = result["changes"]
    out = [f"# What landed on {st['branch']} in the last {st['days']} days", ""]
    if not changes:
        out += [f"Nothing landed on `{st['branch']}` in the last {st['days']} days.", ""]
    else:
        r = result["range"]
        who = _plural(s["people"], "person", "people") + (f" and {_plural(s['bots'], 'bot')}" if s["bots"] else "")
        out.append(f"- **{_n(s['changes'])}** change{'s' if s['changes'] != 1 else ''} landed between {r['first']} and {r['last']}: {_plural(s['pulls'], 'pull request')} and {_plural(s['changes'] - s['pulls'], 'other commit')}, {_n(s['code_lines'])} lines in {_plural(s['code_files'], 'code file')}, by {who}")
        asks = f"- **{s['with_findings']}** carried a finding when they landed ({s['findings']['block']} block, {s['findings']['warn']} warn); **{s['no_tests']}** changed code and touched no test file"
        if any(c["outside"]["available"] for c in changes):
            asks += f"; **{_n(s['outside_lines'])}** lines changed code outside the areas their author had maintained"
        out.append(asks)
        if s["known"]:
            rest = f"; the other {_plural(s['changes'] - s['known'], 'is', 'are')} too recent" if s["changes"] > s["known"] else ""
            out.append(f"- **{s['known']}** {'is' if s['known'] == 1 else 'are'} old enough for {'its' if s['known'] == 1 else 'their'} outcome to be known: {_plural(s['fixed_after'], 'was', 'were')} followed by a fix touching {'its' if s['known'] == 1 else 'their'} files within {st['window_days']} days, {s['reverted']} reverted{rest}")
        else:
            out.append(f"- none is old enough for its outcome to be known: the {st['window_days']}-day window after the oldest is still open")
        out.append("")
        out += ["## Who brought them", "", "| Person | Changes | Lines | Mostly in | With findings | No test touched | Outside own areas |", "|---|---:|---:|---|---:|---:|---:|"]
        for p in result["people"]:
            name = p["name"] + (" (bot)" if p["bot"] else "")
            areas = ", ".join(f"`{a['name']}` {_n(a['lines'])}" for a in p["areas"]) or "-"
            outside = _share(p["outside"]["lines"], p["lines"]) if p["outside"]["available"] else "unknown"
            out.append(f"| {name} | {p['changes']} | {_n(p['lines'])} | {areas} | {p['with_findings']} | {p['no_tests']} | {outside} |")
        out.append("")
        out += ["## What each finding kind foretold", ""]
        if not fore["known_changes"]:
            out.append(f"No change that touched code is old enough: its outcome is known once {st['window_days']} days have passed.")
        elif not fore["kinds"]:
            a = fore["any_finding"]
            out.append(f"None of the {_plural(fore['known_changes'], 'change')} that touched code and whose {st['window_days']}-day window has closed carried a finding when it landed, so there is nothing to compare; {_share(a['others_fixed'], a['others'])} of them were followed by a fix or revert touching their files.")
            out.append("")
            co = fore["companions"]
            if co["untouched"]:
                out.append(f"- Of the {_plural(co['untouched'], 'companion')} that {_plural(co['changes'], 'change')} left untouched, {_plural(co['touched_after'], 'was', 'were')} touched within {st['window_days']} days after.")
        else:
            out.append(f"Over the {_plural(fore['known_changes'], 'change')} that touched code and whose {st['window_days']}-day window has closed, counting a fix or revert commit touching the changed files as the outcome:")
            out.append("")
            out += ["| Finding | Changes carrying it | Followed by a fix | Changes without it | Followed by a fix |", "|---|---:|---:|---:|---:|"]
            for k in fore["kinds"]:
                few = "" if k["enough"] else " (few)"
                out.append(f"| `{k['kind']}` ({k['severity']}) | {k['changes']}{few} | {_share(k['fixed'], k['changes'])} | {k['others']} | {_share(k['others_fixed'], k['others'])} |")
            a = fore["any_finding"]
            out.append(f"| any block or warn | {a['changes']}{'' if a['enough'] else ' (few)'} | {_share(a['fixed'], a['changes'])} | {a['others']} | {_share(a['others_fixed'], a['others'])} |")
            out.append("")
            co = fore["companions"]
            if co["untouched"]:
                out.append(f"- Of the {_plural(co['untouched'], 'companion')} that {_plural(co['changes'], 'change')} left untouched, {_plural(co['touched_after'], 'was', 'were')} touched within {st['window_days']} days after.")
            else:
                out.append("- No companion was left untouched by those changes.")
            if not any(k["enough"] for k in fore["kinds"]):
                out.append(f"- Fewer than {MIN_CHANGES} changes carry any one kind: the counts say little yet.")
        out.append("")
        out += ["## The changes", "", "| Landed | Change | By | What | Findings | Afterwards |", "|---|---|---|---|---|---|"]
        for c in changes[:limit]:
            label = (f"#{c['pull']} " if c["pull"] is not None else f"`{c['sha']}` ") + _clip(c["title"])
            by = c["by"]["name"] + (" (bot)" if c["by"]["bot"] else "")
            out.append(f"| {c['when']} | {label} | {by} | {_what(c)} | {_findings(c)} | {_after(c)} |")
        if len(changes) > limit:
            out.append(f"| | … and {len(changes) - limit} more (`--limit`, or `--format json` for all) | | | | |")
        out.append("")
    out += ["## Read this with care", ""]
    out += [f"- {n}" for n in result["notes"]]
    out.append("")
    return "\n".join(out)
