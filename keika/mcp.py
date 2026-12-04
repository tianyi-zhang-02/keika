"""`keika mcp`: the questions as Model Context Protocol tools, over standard input and output.

An agent that speaks MCP starts this as a subprocess and asks Keika's questions as tool calls. Each tool is one
command: its result carries the command's `--format json` object as `structuredContent` and the command's text or
Markdown as `content`, both from one analysis, so the agent sees what the terminal shows. Analysis tools read
only. Bundled memory tools may write their local store when enabled, as their annotations declare. Every call sees
the checkout as it is: an analysis is reused for a later call only while the
checkout's fingerprint (HEAD, the paths git reports as changed or untracked with their sizes and modification
times, the configuration files) is unchanged, and for at most an hour; a change query (`triage`, `check`, `brief`)
always reads afresh.

Two revisions of the protocol are spoken, because clients are on both: the 2026-07-28 revision has no handshake
(every request carries its version in `_meta`, and `server/discover` says what the server is), the earlier ones
open with `initialize`. Standard output carries protocol messages only; notices go to standard error. A mistake in
a call's arguments is a tool result with `isError`, in the sentence the command line prints; a malformed request,
an unknown method or an unknown tool is a JSON-RPC error.

Which checkout the tools read: the ones `--root` names. Without `--root`, the host's: a client whose `initialize`
offers `roots` is asked for them (`roots/list`, once it says it is ready, and again when it announces a change) and
a `file:` root that is a directory becomes a checkout; Codex offers none but names the workspaces of the turn in
each call's `_meta`, which are taken the same way; until either arrives, the directory the server was started in.
A plugin's server is started in the plugin's own directory, which is no checkout, so the plugins start it with
`--plugin`: it then serves nothing until the host has spoken, and a call may name any checkout by its absolute path.

Another installed package can add tools: an entry point in the `keika.tools` group names a function that returns its
tools, each a dict with `name`, `description`, `properties` (JSON Schema of the arguments), `required`, `run` and
optionally `title` and `annotations` (none are assumed: a package's tool is not declared read-only unless it says so).
`run(arguments, call)` returns the text and the JSON object, as Keika's own tools do; `call` holds the checkout (`root`,
resolved as for Keika's own tools when the tool takes a `root` argument, else None), the client as it named itself in
`initialize` (`client`) and the call's `_meta` (`meta`), so that the package records where a call came from without
taking the agent's word for it. A `ValueError` is a mistake in the call, returned with `isError`. Keika's own tools keep
their names; a tool whose name is taken, or that does not fit, is left out with one line on standard error, and so is a
package that cannot be loaded. The list is read once, when the server starts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence, TextIO
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from .extensions import entry_points

from . import __version__, brief, cache, config, gitlog, graphview, landed, modules, runs, since, sinceview
from .analyze import Analysis, analyze
from .explain import TargetError, explain, why_json
from .gitlog import _git_line as git_line  # one-line probes, as the history reader runs them
from .model import SCHEMA_VERSION
from .render import markdown as scan_markdown
from .report import build_report
from .triage import TriageError, compute as triage_compute, markdown as triage_markdown

CURRENT = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")  # the revisions that open with `initialize`
SUPPORTED = (CURRENT, *LEGACY)
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
SERVER_KEY = "io.modelcontextprotocol/serverInfo"
TTL_MS = 3_600_000  # how long a client may cache `server/discover`; the tool list never changes while running
REUSE_SECONDS = 3600  # how long an analysis of an unchanged checkout is reused: ages are day-granular, so an hour costs nothing
CONFIG_FILES = (".keika.toml", "pyproject.toml")  # what `config.load` reads; usually tracked, but stat'd regardless
ROOTS_ID = "keika-roots-"  # the ids of this server's own requests, `roots/list`, numbered from 1
TOOLS_GROUP = "keika.tools"  # the entry-point group in which another installed package adds tools to this server
TOOL_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")  # what the protocol allows in a tool's name
CODEX_META = "x-codex-turn-metadata"  # Codex: each call's `_meta` names the turn's `workspaces`, keyed by path (read 2026-11-24)

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = -32700, -32600, -32601, -32602, -32603
UNSUPPORTED_VERSION = -32022

INSTRUCTIONS = (
    "Keika reads a repository and its git history and answers a maintainer's questions with the evidence for every "
    "claim; it never edits code. Pick the tool by the question: keika_impact before changing a file or directory "
    "(dependents, candidate tests, maintainers); keika_triage to review a change (which files deserve a person "
    "first, who can look); keika_check when a change is done (what it did to the structure); keika_brief to hand a "
    "change over for review (triage and check in one page, with the checks the host ran passed in `ran`); keika_why to verify "
    "a claim about one file before acting on it; keika_scan and keika_graph to get to know a repository or plan a "
    "cleanup. Paths are repository-relative with `/`; `root` names the checkout (keika_repos lists them) and is "
    "optional when the server serves one; a plugin's server the host has not pointed at a checkout takes `root` as the "
    "absolute path of the repository. Each result holds the command's JSON as structuredContent and its text as "
    "content. Reachability is static: a file nothing reaches is a candidate, not a verdict; read keika_why first. "
    "Bundled tools add project memory (off until enabled), an advisory guard_check that does not intercept other "
    "tools, and usage_summary of reported activity. memory_write is a write, not a read-only analysis."
)

ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
ROOT = {"type": "string", "description": "the checkout: an absolute path the server was started with, or the name keika_repos lists for it; optional when the server serves one checkout. A plugin's server that the host has not pointed at a checkout (keika_repos lists none) takes the absolute path of the repository"}


class Mistake(Exception):
    """A call that cannot be answered as asked: the sentence the command line prints, returned as a tool result."""


class _Invalid(Exception):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code, self.data = code, data


@dataclass(frozen=True)
class Checkout:
    name: str
    root: Path


@dataclass
class Kept:
    """One analysis held for reuse, with the fingerprint of the checkout it was made from."""

    fingerprint: tuple
    analysis: Analysis


def fingerprint(root: Path) -> tuple | None:
    """What the analysis depends on, read cheaply: HEAD, every path git reports as changed or untracked (ignored
    files are never analysed) with its size and modification time, and the configuration files' stats. None without
    a repository or when git cannot answer, so that nothing is reused there."""
    head = gitlog.commit_id(root, "HEAD")
    if head is None:
        return None
    try:
        status = subprocess.run(["git", "-C", str(root), "status", "--porcelain=v1", "-z", "--untracked-files=all"], capture_output=True, check=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return None

    def stat(rel: str) -> tuple:
        try:
            st = os.stat(root / rel)
        except OSError:
            return (rel, None, None)
        return (rel, st.st_mtime_ns, st.st_size)

    changed = tuple(stat(entry[3:].decode("utf-8", "surrogateescape")) for entry in status.split(b"\0") if len(entry) > 3)
    return (head, hashlib.sha256(status).hexdigest(), changed, tuple(stat(name) for name in CONFIG_FILES))


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    properties: dict[str, dict]
    required: tuple[str, ...]
    run: Callable[["Server", dict], tuple[str, dict]]  # (text as the command prints it, the command's JSON object)
    annotations: dict | None = None  # None: Keika's own, read-only; a package's tool says its own or none

    def schema(self) -> dict:
        return {"type": "object", "properties": self.properties, "required": list(self.required), "additionalProperties": False}

    def listing(self) -> dict:
        listed = {"name": self.name, "title": self.title, "description": self.description, "inputSchema": self.schema()}
        annotations = ANNOTATIONS if self.annotations is None else self.annotations
        if annotations:
            listed["annotations"] = dict(annotations)
        return listed


def _git_block(root: Path) -> dict:
    """What `meta.git` says, from probes alone: no history is read for a listing."""
    head = gitlog.commit_id(root, "HEAD")
    if head is None:
        return {"available": False, "reason": gitlog.unavailable_reason(root), "head": None, "shallow": None, "commits": None}
    count = git_line(root, "rev-list", "--count", "HEAD")
    return {"available": True, "reason": None, "head": head, "shallow": git_line(root, "rev-parse", "--is-shallow-repository") == "true", "commits": int(count) if count and count.isdigit() else None}


def _repos(server: Server, args: dict) -> tuple[str, dict]:
    rows = [{"name": c.name, "root": str(c.root), "git": _git_block(c.root)} for c in server.checkouts]
    lines = []
    for r in rows:
        git = r["git"]
        state = f"{git['commits']} commits, head {git['head'][:7]}" + (", shallow" if git["shallow"] else "") if git["available"] else f"no git history ({git['reason']})"
        lines.append(f"- {r['name']}: {r['root']} ({state})")
    if not rows:
        lines.append("No checkout yet: this server runs as a plugin and the host has not named one; a call's `root` may be the absolute path of a repository.")
    return "\n".join(lines) + "\n", {"schema_version": SCHEMA_VERSION, "kind": "repos", "repos": rows}


def _scan(server: Server, args: dict) -> tuple[str, dict]:
    _, a = server.analysis(args)
    report = build_report(a, full=bool(args.get("full", False)))
    return scan_markdown(report, 40), report


def _why(server: Server, args: dict) -> tuple[str, dict]:
    _, a = server.analysis(args)
    try:
        return explain(a, args["path"]) + "\n", why_json(a, args["path"])
    except TargetError as exc:
        raise Mistake(str(exc)) from exc


def _impact(server: Server, args: dict) -> tuple[str, dict]:
    root, a = server.analysis(args)
    try:
        report = runs.load(args["report"], set(a.records), root) if args.get("report") else None
        found = modules.impact(a, args["target"], None, hops=args.get("hops"), edges=args.get("edges", "all"), report=report)
    except (TargetError, runs.RunsError) as exc:
        raise Mistake(str(exc)) from exc
    return graphview.impact_text(found), found


def _graph(server: Server, args: dict) -> tuple[str, dict]:
    _, a = server.analysis(args)
    level = args.get("level", "module")
    graph = modules.build_graph(a, args.get("module_depth"), bool(args.get("include_tests", False)), level)
    text = graphview.markdown(graph, 40) if level == "module" else json.dumps(graph, indent=2) + "\n"  # a file-level picture has no Markdown form
    return text, graph


def _triage(server: Server, args: dict) -> tuple[str, dict]:
    root, cfg = server.configured(args)
    try:
        result = triage_compute(root, cfg, args.get("since"))
    except TriageError as exc:
        raise Mistake(str(exc)) from exc
    return triage_markdown(result, 20, cfg.active_days), result


def _check(server: Server, args: dict) -> tuple[str, dict]:
    root, cfg = server.configured(args)
    try:
        result = since.check(root, cfg, args.get("since"))
    except since.CheckError as exc:
        raise Mistake(str(exc)) from exc
    return sinceview.markdown(result, 20), result


def _brief(server: Server, args: dict) -> tuple[str, dict]:
    root, cfg = server.configured(args)
    try:
        result = brief.compute(root, cfg, args.get("since"), ran=args.get("ran") or [], reports=args.get("report") or [], report_base=root, coverage_reports=args.get("coverage") or [])
    except brief.BriefError as exc:
        raise Mistake(str(exc)) from exc
    return brief.markdown(result), result


def _landed(server: Server, args: dict) -> tuple[str, dict]:
    root, cfg = server.configured(args)
    try:
        result = landed.compute(root, cfg, branch=args.get("branch") or "HEAD", days=args.get("days") or landed.DAYS, window=args.get("window") or landed.WINDOW_DAYS)
    except landed.LandedError as exc:
        raise Mistake(str(exc)) from exc
    return landed.markdown(result), result


_REPORT = {"type": "array", "items": {"type": "string"}, "default": [], "description": "test reports the host wrote, as JUnit XML (pytest --junitxml, jest-junit and the like), paths relative to the root: the candidate tests are held against what ran"}
_COVERAGE = {"type": "array", "items": {"type": "string"}, "default": [], "description": "coverage reports the host wrote (Cobertura or Clover XML, lcov, or coverage.py's JSON), paths relative to the root: the lines the change adds or changes are held against the statements that ran"}
_SINCE = {"type": "string", "description": "a commit, branch or tag; the change is where it and HEAD part, plus uncommitted work. Absent: the default branch (origin/HEAD, else origin/main, origin/master, main or master; HEAD when none exists). HEAD: only uncommitted work"}

TOOLS: tuple[Tool, ...] = (
    Tool("keika_repos", "Repositories", "Which checkouts this server reads: each one's name, root and git state.", {}, (), _repos),
    Tool(
        "keika_scan",
        "Scan",
        "How the codebase fits together and what nobody maintains: every file's status, volume, hotspots, ownership, review load, cleanup candidates and the caveats of the analysis.",
        {"root": ROOT, "full": {"type": "boolean", "default": False, "description": "include the per-file table (large on a big repository)"}},
        (),
        _scan,
    ),
    Tool(
        "keika_why",
        "Why",
        "The evidence behind one file's verdict: reachability and entry points, history, owners, dependents and dependencies with the kind of evidence behind each edge.",
        {"root": ROOT, "path": {"type": "string", "description": "the file: a repository-relative path, a unique path suffix, or a module name"}},
        ("path",),
        _why,
    ),
    Tool(
        "keika_impact",
        "Impact",
        "What a change to one file or directory can reach: dependents by distance, the tests that reach it, the owners of the affected code, and the kinds of evidence followed.",
        {
            "root": ROOT,
            "target": {"type": "string", "description": "a file or directory, repository-relative, or a dotted package name"},
            "edges": {"type": "string", "enum": ["all", "imports"], "default": "all", "description": "all: recognized dependency syntax, package files and references found in strings or dynamic loading; imports: syntax and package files only"},
            "hops": {"type": ["integer", "null"], "minimum": 1, "default": None, "description": "follow edges at most this many steps away (null: any number)"},
            "report": _REPORT,
        },
        ("target",),
        _impact,
    ),
    Tool(
        "keika_graph",
        "Graph",
        "Who imports whom: the modules, the dependencies between them, the cycles and the few dependencies to cut, with owners; or every import as a pair at the file level.",
        {
            "root": ROOT,
            "level": {"type": "string", "enum": ["module", "file"], "default": "module", "description": "file: every import as a pair (large on a big repository)"},
            "module_depth": {"type": ["integer", "null"], "minimum": 1, "default": None, "description": "a module is the first N directories of a path (null: split by size)"},
            "include_tests": {"type": "boolean", "default": False, "description": "draw test files too"},
        },
        (),
        _graph,
    ),
    Tool("keika_triage", "Triage", "Which files of a change deserve a person first, what the change can ripple into, what usually changes with them but did not, and who can look.", {"root": ROOT, "since": _SINCE}, (), _triage),
    Tool(
        "keika_check",
        "Check",
        "What a change did to the structure: new orphans and cycles, imports of deleted files, changed code nobody maintains, with a finding for each.",
        {"root": ROOT, "since": _SINCE},
        (),
        _check,
    ),
    Tool(
        "keika_brief",
        "Brief",
        "One page to hand a change over for review: triage and check from one analysis, the commits and uncommitted files the evidence covers, the files to look at first, the findings, candidate tests apart from the checks the host ran, who can look and what needs a person.",
        {
            "root": ROOT,
            "since": _SINCE,
            "ran": {"type": "array", "items": {"type": "string"}, "default": [], "description": "the checks the host actually ran, one string each with the command, its result and exit code, recorded verbatim; without it the brief says that none was recorded"},
            "report": _REPORT,
            "coverage": _COVERAGE,
        },
        (),
        _brief,
    ),
    Tool(
        "keika_landed",
        "Landed",
        "What landed on the branch in the last N days, change by change: who brought each one, what it touched, what check would have found when it landed, the companions it left untouched, and whether a fix or revert followed; summed per person and per finding kind.",
        {
            "root": ROOT,
            "branch": {"type": "string", "default": "HEAD", "description": "the branch whose first-parent line is read"},
            "days": {"type": "integer", "minimum": 1, "default": landed.DAYS, "description": "how far back"},
            "window": {"type": "integer", "minimum": 1, "default": landed.WINDOW_DAYS, "description": "days after a change in which a fix to its files counts as its outcome"},
        },
        (),
        _landed,
    ),
)
BY_NAME = {t.name: t for t in TOOLS}


def _added_run(run: Callable[[dict, dict], Any], takes_root: bool) -> Callable[["Server", dict], tuple[str, dict]]:
    """A package's `run(arguments, call)` as one of this server's tools: the checkout resolved as for Keika's own
    tools, a `ValueError` turned into the sentence of a mistake, anything but `(text, object)` a fault of the tool."""

    def tool_run(server: "Server", args: dict) -> tuple[str, dict]:
        root = server.checkout(args) if takes_root else None
        call = {"root": str(root) if root is not None else None, "client": server.client, "meta": server.call_meta}
        try:
            result = run(dict(args), call)
        except ValueError as exc:
            raise Mistake(str(exc)) from exc
        if not (isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], str) and isinstance(result[1], dict)):
            raise TypeError("the tool returned something other than (text, object)")
        return result

    return tool_run


def _added_tool(spec: Any) -> Tool:
    """One tool a package describes, checked; a ValueError says why it cannot be served."""
    if not isinstance(spec, dict):
        raise ValueError("a tool is a dict")
    name, description, run = spec.get("name"), spec.get("description"), spec.get("run")
    if not isinstance(name, str) or not TOOL_NAME.fullmatch(name):
        raise ValueError(f"name {name!r} is not a tool name")
    if not isinstance(description, str) or not description or not callable(run):
        raise ValueError(f"{name}: a description and a callable `run` are required")
    properties = spec.get("properties", {})
    required = spec.get("required", [])
    annotations = spec.get("annotations", {})
    title = spec.get("title", name)
    if not isinstance(properties, dict) or not all(isinstance(k, str) and isinstance(v, dict) for k, v in properties.items()):
        raise ValueError(f"{name}: `properties` maps names to schemas")
    if not isinstance(required, (list, tuple)) or not all(isinstance(r, str) and r in properties for r in required):
        raise ValueError(f"{name}: `required` lists names among the properties")
    if not isinstance(annotations, dict) or not isinstance(title, str):
        raise ValueError(f"{name}: `annotations` is a dict and `title` a string")
    properties = dict(properties)
    if "root" in properties:
        properties["root"] = ROOT  # a checkout means what it means for Keika's own tools
    return Tool(name, title, description, properties, tuple(required), _added_run(run, "root" in properties), dict(annotations))


def added_tools(taken: Sequence[str]) -> list[Tool]:
    """The tools other installed packages add through the `keika.tools` entry points, in the order of the entry points'
    names; what cannot be served is left out with one line on standard error, and never stops the server."""
    try:
        points = sorted(entry_points(group=TOOLS_GROUP), key=lambda p: p.name)
    except Exception:  # noqa: BLE001 - unreadable metadata adds nothing
        return []
    names, found = set(taken), []
    for point in points:
        try:
            specs = list(point.load()())
        except Exception as exc:  # noqa: BLE001 - a package's fault is the package's
            print(f"keika mcp: the tools of {point.name} were left out: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        for spec in specs:
            try:
                tool = _added_tool(spec)
            except ValueError as exc:
                print(f"keika mcp: a tool of {point.name} was left out: {exc}", file=sys.stderr)
                continue
            if tool.name in names:
                print(f"keika mcp: a tool of {point.name} was left out: the name {tool.name} is taken", file=sys.stderr)
                continue
            names.add(tool.name)
            found.append(tool)
    return found


def _type_ok(value: Any, kind: str) -> bool:
    if kind == "null":
        return value is None
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "string":
        return isinstance(value, str)
    if kind == "array":
        return isinstance(value, list)
    return True


def validate(tool: Tool, args: Any) -> str | None:
    """Why `args` does not fit the tool's schema, or None when it does."""
    if not isinstance(args, dict):
        return "arguments must be an object"
    for name in tool.required:
        if name not in args:
            return f"`{name}` is required"
    for name, value in args.items():
        spec = tool.properties.get(name)
        if spec is None:
            return f"unknown argument `{name}`; the tool takes {', '.join(tool.properties) or 'none'}"
        kind = spec.get("type")  # a package's schema may leave a type out
        kinds = kind if isinstance(kind, list) else [kind] if isinstance(kind, str) else []
        if kinds and not any(_type_ok(value, k) for k in kinds):
            return f"`{name}` must be {' or '.join(kinds)}"
        items = spec.get("items")
        item_kind = items.get("type") if isinstance(items, dict) else None
        if isinstance(item_kind, str) and isinstance(value, list) and not all(_type_ok(item, item_kind) for item in value):
            return f"`{name}` must be an array of {item_kind}s"
        if "enum" in spec and value not in spec["enum"]:
            return f"`{name}` must be one of {', '.join(spec['enum'])}"
        if "minimum" in spec and value is not None and value < spec["minimum"]:
            return f"`{name}` must be at least {spec['minimum']}"
    return None


def _error(rid: Any, code: int, message: str, data: Any = None) -> dict:
    err: dict = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": rid, "error": err}


def name_checkouts(roots: Sequence[Path]) -> list[Checkout]:
    """Each root by its directory's name; a second root with the same name gets `-2`, a third `-3`."""
    out: list[Checkout] = []
    seen: dict[str, int] = {}
    for root in roots:
        base = root.name or str(root)
        seen[base] = seen.get(base, 0) + 1
        out.append(Checkout(base if seen[base] == 1 else f"{base}-{seen[base]}", root))
    return out


def host_roots(result: Any) -> list[Path]:
    """The directories among a `roots/list` result's `file:` roots, in the host's order; anything else is passed over."""
    found: list[Path] = []
    roots = result.get("roots") if isinstance(result, dict) else None
    for root in roots if isinstance(roots, list) else []:
        uri = root.get("uri") if isinstance(root, dict) else None
        if not isinstance(uri, str) or not uri.startswith("file:"):
            continue
        parsed = urlparse(uri)
        if parsed.netloc not in ("", "localhost"):
            continue
        try:
            path = Path(url2pathname(unquote(parsed.path))).resolve()
        except (OSError, ValueError):
            continue
        if path.is_dir() and path not in found:
            found.append(path)
    return found


def codex_workspaces(meta: Any) -> list[Path]:
    """The directories a Codex call names as the turn's workspaces, or none."""
    turn = meta.get(CODEX_META) if isinstance(meta, dict) else None
    spaces = turn.get("workspaces") if isinstance(turn, dict) else None
    found: list[Path] = []
    for key in spaces if isinstance(spaces, dict) else []:
        if isinstance(key, str) and key:
            try:
                path = Path(key).resolve()
            except (OSError, ValueError):
                continue
            if path.is_dir() and path not in found:
                found.append(path)
    return found


class Server:
    def __init__(self, roots: Sequence[Path] | None, use_cache: bool = True, plugin: bool = False):
        """`roots` is what `--root` named. None is no `--root`: the checkouts are then the host's (its `roots/list`,
        or the workspaces a Codex call names), and the current directory until the host has spoken; under `--plugin`
        the current directory is the plugin's own and never a checkout, so none until then, and a call may name one."""
        self.given = roots is not None
        self.plugin = plugin and roots is None
        self.checkouts = name_checkouts([Path(r) for r in roots] if roots is not None else [] if self.plugin else [Path.cwd()])
        self.use_cache = use_cache  # whether an analysis may use what earlier runs kept of each file (cache.py); a checkout's configuration can still say no
        self.version: str | None = None  # the revision an `initialize` settled on; None until then or under 2026-07-28
        self.kept: dict[Path, Kept] = {}  # the last analysis per root, reused while the checkout's fingerprint holds
        self.clock: Callable[[], float] = time.time
        self.client_roots = False  # the client's `initialize` offered `roots`
        self.outbox: list[dict] = []  # this server's own requests to the client, written after the response in hand
        self.asked = 0  # how many times `roots/list` was asked; the pending request is the last
        self.client: dict | None = None  # the client as it named itself in `initialize` (`clientInfo`), for a package's tools
        self.call_meta: dict | None = None  # the `_meta` of the call in hand, for a package's tools
        self.tools = (*TOOLS, *added_tools([t.name for t in TOOLS]))  # Keika's own, then what installed packages add
        self.by_name = {t.name: t for t in self.tools}

    # --- the checkout a call is about ---------------------------------------------------------------------------

    def checkout(self, args: dict) -> Path:
        given = args.get("root")
        if given is None:
            if len(self.checkouts) == 1:
                root = self.checkouts[0].root
            elif not self.checkouts:
                raise Mistake("`root` is required: this server runs as a plugin and the host has not named a checkout; give the absolute path of the repository")
            else:
                raise Mistake(f"`root` is required: this server serves {len(self.checkouts)} checkouts; `keika_repos` lists them")
        else:
            try:
                resolved = Path(given).expanduser().resolve()
            except OSError:
                resolved = None
            match = next((c for c in self.checkouts if c.name == given or c.root == resolved), None)
            if match is None and self.plugin and resolved is not None and Path(given).expanduser().is_absolute() and resolved.is_dir():
                self.checkouts = name_checkouts([*(c.root for c in self.checkouts), resolved])  # a plugin's server takes the checkout the call names, and keeps it
                match = self.checkouts[-1]
            if match is None:
                raise Mistake(f"`{given}` is not a root this server was started with; `keika_repos` lists them" + ("; a plugin's server takes the absolute path of a repository" if self.plugin else ""))
            root = match.root
        if not root.is_dir():
            raise Mistake(f"{root}: not a directory")
        return root

    def configured(self, args: dict) -> tuple[Path, config.Config]:
        root = self.checkout(args)
        try:
            cfg = config.load(root)
        except config.ConfigError as exc:
            raise Mistake(str(exc)) from exc
        cfg.store = cache.for_repository(root, self.use_cache and cfg.cache, now=self.clock())
        return root, cfg

    def analysis(self, args: dict) -> tuple[Path, Analysis]:
        """The analysis of the checkout as it is now: the one kept from an earlier call when the fingerprint still
        matches and it is less than REUSE_SECONDS old, otherwise a fresh one, kept for the next call."""
        root, cfg = self.configured(args)
        key = fingerprint(root)
        kept = self.kept.get(root)
        if key is not None and kept is not None and kept.fingerprint == key and self.clock() - kept.analysis.now < REUSE_SECONDS:
            return root, kept.analysis
        found = analyze(root, cfg, now=self.clock())
        if key is not None:
            self.kept[root] = Kept(key, found)
        else:
            self.kept.pop(root, None)
        return root, found

    # --- the protocol --------------------------------------------------------------------------------------------

    def handle(self, message: Any) -> dict | None:
        """The response to one message, or None when none is due (a notification, or a response to nothing)."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            rid = message.get("id") if isinstance(message, dict) else None
            return _error(rid, INVALID_REQUEST, "not a JSON-RPC 2.0 request") if rid is not None else None
        rid, method, params = message.get("id"), message.get("method"), message.get("params")
        if not isinstance(method, str):
            self._answered(rid, message.get("result"))  # the client's response to a request of this server, or to nothing
            return None
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return _error(rid, INVALID_PARAMS, "params must be an object") if rid is not None else None
        meta = params.get("_meta")
        requested = meta.get(VERSION_KEY) if isinstance(meta, dict) else None
        modern = requested is not None
        if rid is None:
            if method in ("notifications/initialized", "notifications/roots/list_changed"):
                self._ask_roots()
            return None  # cancelled, progress and the rest: nothing to answer
        if modern and requested not in SUPPORTED:
            return _error(rid, UNSUPPORTED_VERSION, "Unsupported protocol version", {"supported": list(SUPPORTED), "requested": requested})
        try:
            result = self._dispatch(method, params)
        except _Invalid as exc:
            return _error(rid, exc.code, str(exc), exc.data)
        except Exception as exc:  # a bug, not the client's mistake: the server stays up and says so
            return _error(rid, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
        if modern:
            result = {"resultType": "complete", **result}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    # --- the checkouts the host names --------------------------------------------------------------------------

    def _ask_roots(self) -> None:
        """Ask the client for its roots, when it offered them and `--root` did not settle the matter."""
        if self.client_roots and not self.given:
            self.asked += 1
            self.outbox.append({"jsonrpc": "2.0", "id": f"{ROOTS_ID}{self.asked}", "method": "roots/list"})

    def _answered(self, rid: Any, result: Any) -> None:
        """The client's answer to the pending `roots/list`: the directories among its roots become the checkouts."""
        if self.given or self.asked == 0 or rid != f"{ROOTS_ID}{self.asked}":
            return
        found = host_roots(result)
        if found:
            self._adopt(found)

    def _adopt(self, roots: list[Path]) -> None:
        if roots != [c.root for c in self.checkouts]:
            self.checkouts = name_checkouts(roots)

    def _dispatch(self, method: str, params: dict) -> dict:
        if method == "initialize":
            asked = params.get("protocolVersion")
            self.version = asked if asked in LEGACY else LEGACY[0]
            capabilities = params.get("capabilities")
            self.client_roots = isinstance(capabilities, dict) and isinstance(capabilities.get("roots"), dict)
            info = params.get("clientInfo")
            self.client = dict(info) if isinstance(info, dict) else None
            return {"protocolVersion": self.version, "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": "keika", "version": __version__}, "instructions": INSTRUCTIONS}
        if method == "server/discover":
            return {"supportedVersions": list(SUPPORTED), "capabilities": {"tools": {}}, "_meta": {SERVER_KEY: {"name": "keika", "version": __version__}}, "instructions": INSTRUCTIONS, "ttlMs": TTL_MS, "cacheScope": "public"}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [t.listing() for t in self.tools]}
        if method == "tools/call":
            if not self.given:
                spaces = codex_workspaces(params.get("_meta"))
                if spaces:
                    self._adopt(spaces)
            meta = params.get("_meta")
            return self.call(params.get("name"), params.get("arguments"), meta if isinstance(meta, dict) else None)
        raise _Invalid(METHOD_NOT_FOUND, f"unknown method {method!r}")

    def call(self, name: Any, args: Any, meta: dict | None = None) -> dict:
        """One tool call as a result object: the text and the JSON, or `isError` with the sentence."""
        tool = self.by_name.get(name) if isinstance(name, str) else None
        if tool is None:
            raise _Invalid(INVALID_PARAMS, f"unknown tool {name!r}; the tools are {', '.join(self.by_name)}")
        self.call_meta = meta
        args = {} if args is None else args
        problem = validate(tool, args)
        if problem:
            raise _Invalid(INVALID_PARAMS, f"{tool.name}: {problem}")
        try:
            text, data = tool.run(self, args)
        except Mistake as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        return {"content": [{"type": "text", "text": text}], "structuredContent": data, "isError": False}

    def serve(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
        """Read newline-delimited messages until the input closes; write each response as one line."""
        stdin = sys.stdin if stdin is None else stdin
        out = sys.stdout if stdout is None else stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                response: dict | None = _error(None, PARSE_ERROR, "not JSON")
            else:
                saved = sys.stdout
                sys.stdout = sys.stderr  # nothing a command prints may reach the protocol stream
                try:
                    response = self.handle(message)
                finally:
                    sys.stdout = saved
            if response is not None:
                out.write(json.dumps(response) + "\n")
            for request in self.outbox:  # what this message made the server ask the client, after the answer in hand
                out.write(json.dumps(request) + "\n")
            if response is not None or self.outbox:
                out.flush()
            self.outbox.clear()
        return 0
