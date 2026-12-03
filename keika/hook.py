"""`keika hook`: what a coding agent's lifecycle hook runs. The host's event arrives as JSON on stdin, the answer
leaves as the host's JSON on stdout, and when there is nothing to add the command prints nothing, or the empty
object the host wants to see.

Five hosts run it, each from a hooks file of its own shape (`templates`), and each names itself on the command
line (`--host`) so that the answer comes back in its JSON; Codex sends and takes Claude Code's fields, so its file
names no host. What the hosts send differs in spelling more than in substance, and `read_event` reads them all:
the event's name (`hook_event_name`, `hookEventName`, or for Antigravity's older versions the fields themselves),
the session (`session_id`, `conversation_id`, ...), the project (`cwd`, else the first of `workspace_roots` or
`workspacePaths`), the edited file (`tool_input`, `toolArgs` as an object or as JSON text, `toolCall.args`, under
any key that ends in path or file) and whether the host already continued once at this hook's word.

It speaks at two moments:

- after an edit (`PostToolUse`, whatever the host calls its editing tools): what each edited code file can reach,
  for the agent, as the host's additional context: the files that depend on it, the tests that reach it and who
  maintains the code it reaches. Once per file and session, and only when something depends on the file.
  Antigravity's `PostToolUse` carries nothing back, so there the sentences wait in the session's memory and go
  out at the next `PreInvocation`, before the model is called, as an injected system message.
- when the agent stops (`Stop`): what the uncommitted work did to the structure, the warn and block findings of
  `check --since HEAD`, each once per session. By default they go to the person: Claude Code's and Codex's
  `systemMessage`, Copilot's warning (exit 2 with the text on stderr). With `stop_hook = "block"` in the
  configuration the agent gets them first, as the host's own "go on" (`decision: block` with the findings as the
  reason, Antigravity's `decision: continue`); the host marks its next stop as continued, and what is still open
  then goes to the person. Cursor's, Kiro's and Antigravity's stop hooks can speak only to the agent (a follow-up
  message, a decision), so there the agent hears the findings whatever `stop_hook` says.

Before the host compacts the conversation (`PreCompact`) it has nothing to say; the event is there for the packages
that listen, which hear it while the transcript is still whole.

The hook changes nothing and never stands in the host's way: an error is one line on stderr and exit 1, which the
hosts show and move past.

Another installed package can hear each event: an entry point in the `keika.hooks` group names a function, and after
the answer is settled it is handed the host, the kind of event, the session, the directory, the project's root, the
files an edit touched and the path of the session's transcript as the host gave it (`tell`). A listener cannot change
the answer, and its failure is silent.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import cache, config, modules, since
from .analyze import analyze
from .explain import TargetError

STATE_DIR = Path(tempfile.gettempdir()) / "keika-hooks"  # what each session was already told; one small file per session
STATE_DAYS = 7  # a session file older than this is dropped
HOSTS = ("claude", "codex", "copilot", "cursor", "kiro", "antigravity")  # `--host`: whose JSON the answer is; Codex reads Claude Code's
EVENTS = {"PostToolUse": "edit", "postToolUse": "edit", "Stop": "stop", "stop": "stop", "agentStop": "stop", "PreInvocation": "invocation", "PreCompact": "compact", "preCompact": "compact"}
AGENT_ONLY = ("cursor", "kiro", "antigravity")  # hosts whose stop hook has one audience, the agent
EMPTY = {"cursor": {}, "antigravity": {}}  # hosts that log a hook with no output as a failure get the empty object instead


def _configured(root: Path, now: float) -> config.Config:
    """The repository's configuration with the cache attached: a hook runs at every edit, so a run must read only
    what changed since the last one."""
    cfg = config.load(root)
    cfg.store = cache.for_repository(root, cfg.cache, now=now)
    return cfg
EDITS_SPOKEN = 5  # files spoken about after one edit (a patch can touch many)
FILES_LISTED = 6
TESTS_LISTED = 5
PENDING_KEPT = 10  # sentences waiting for Antigravity's next PreInvocation
PATCH_HEADER = re.compile(r"^\*\*\* (?:Update File|Add File|Move to): (.+?)\s*$", re.MULTILINE)  # Codex's patches
AUDIENCES = ("inform", "block")  # `stop_hook`: the findings go to the person, or to the agent first
LISTENERS = "keika.hooks"  # the entry-point group in which another installed package hears each event


class HookError(Exception):
    """Input the hook cannot work with; one line for the host to show."""


@dataclass(frozen=True)
class Warn:
    """An answer for the person through stderr and exit 2, which Copilot shows as a warning and moves past."""

    text: str


def run(stdin: str, repo: str | None = None, host: str = "claude") -> int:
    """Read one event, print one answer or nothing, exit 0; any failure is one stderr line and exit 1."""
    try:
        try:
            event = json.loads(stdin) if stdin.strip() else None
        except ValueError:
            event = None
        if not isinstance(event, dict):
            raise HookError("stdin is not a JSON object (the host's event)")
        answer = respond(event, repo, host=host)
    except Exception as exc:  # noqa: BLE001 - a hook must never stand in the host's way, whatever went wrong
        print(f"keika hook: {exc}", file=sys.stderr)
        return 1
    tell(event, repo, host)
    if isinstance(answer, Warn):
        print(answer.text, file=sys.stderr)
        return 2
    if answer is None:
        answer = EMPTY.get(host)
    if isinstance(answer, str):
        sys.stdout.write(answer + "\n")
    elif answer is not None:
        sys.stdout.write(json.dumps(answer) + "\n")
    return 0


def tell(event: dict, repo: str | None = None, host: str = "claude", now: float | None = None) -> None:
    """Hand the event to the packages that listen: each entry point of the `keika.hooks` group names a function that
    takes one object, `{host, kind, session, cwd, root, files, transcript, at}`: whose hook it was, `edit`, `stop`,
    `invocation`, `compact` or None, the host's session, its directory, the project's root, the project-relative files
    an edit touched, the path of the session's transcript exactly as the host sent it (or None; Keika never opens it),
    and the time. Nothing is read or computed unless a listener is installed, and no listener can change the hook's
    answer, delay it by failing, or be heard by the host."""
    try:
        points = list(importlib.metadata.entry_points(group=LISTENERS))
        if not points:
            return
        seen = read_event(event, "claude" if host == "codex" else host)
        root = project_root(seen, repo, host)
        heard = {
            "host": host,
            "kind": seen.kind,
            "session": seen.session,
            "cwd": seen.cwd,
            "root": str(root) if root is not None else None,
            "files": edited_files(seen, root) if root is not None and seen.kind == "edit" else [],
            "transcript": seen.transcript,
            "at": time.time() if now is None else now,
        }
    except Exception:  # noqa: BLE001 - unreadable metadata or an event no listener could use
        return
    for point in points:
        try:
            point.load()(dict(heard))
        except Exception:  # noqa: BLE001, S110 - a listener's fault is the listener's
            pass


def respond(event: dict, repo: str | None = None, now: float | None = None, host: str = "claude") -> dict | str | Warn | None:
    """The answer to one host event in the host's shape, or None when there is nothing to add."""
    now = time.time() if now is None else now
    if host not in HOSTS:
        raise HookError(f"--host must be one of {', '.join(HOSTS)}")
    host = "claude" if host == "codex" else host
    seen = read_event(event, host)
    if seen.kind == "edit":
        return after_edit(seen, repo, now, host)
    if seen.kind == "stop":
        return at_stop(seen, repo, now, host)
    if seen.kind == "invocation" and host == "antigravity":
        return at_invocation(seen, now)
    return None


# --- the event, whatever the host calls its fields -------------------------------------------------------------------


@dataclass(frozen=True)
class Event:
    kind: str | None  # "edit", "stop", "invocation", "compact", or None for an event no one has a use for
    session: str | None
    cwd: str | None  # the host's working directory, or its first workspace
    tool_input: object  # the editing tool's arguments, as an object when the host sent one
    continued: bool  # the host already continued once at this hook's word
    transcript: str | None = None  # the session's transcript file, as the host named it; for the listeners only


def _first_str(raw: dict, *keys: str) -> str | None:
    for key in keys:
        value = raw.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def read_event(raw: dict, host: str) -> Event:
    """One reading of the five hosts' events: Claude Code's and Codex's snake_case fields, Copilot's PascalCase
    alias (the same fields) or camelCase payload, Cursor's `conversation_id` and `workspace_roots`, Kiro's Claude
    Code-like fields, Antigravity's camelCase `conversationId`, `workspacePaths` and `toolCall`. The transcript is
    `transcript_path` (Claude Code's spelling, which Codex and Copilot's PascalCase events share) or `transcriptPath`."""
    name = _first_str(raw, "hook_event_name", "hookEventName")
    if name is None and host == "antigravity":  # before its CLI named the event (1.5.4), the fields say which it is
        name = "PostToolUse" if "toolCall" in raw else "Stop" if "fullyIdle" in raw or "terminationReason" in raw else "PreInvocation" if "invocationNum" in raw else None
    if name is None and host == "copilot":  # its camelCase payload (a hooks file of your own) names no event either
        name = "PostToolUse" if "toolArgs" in raw else "Stop" if "stopReason" in raw else None
    session = _first_str(raw, "session_id", "sessionId", "conversation_id", "conversationId")
    cwd = _first_str(raw, "cwd")
    for key in ("workspace_roots", "workspacePaths"):
        roots = raw.get(key)
        if cwd is None and isinstance(roots, list) and roots and isinstance(roots[0], str) and roots[0]:
            cwd = roots[0]
    cwd = cwd or _first_str(raw, "workspaceRoot")
    tool_input = raw.get("tool_input", raw.get("toolArgs", raw.get("toolInput")))
    if tool_input is None and isinstance(raw.get("toolCall"), dict):
        tool_input = raw["toolCall"].get("args")
    if isinstance(tool_input, str):  # Copilot's camelCase payload may carry the arguments as JSON text
        try:
            tool_input = json.loads(tool_input)
        except ValueError:
            tool_input = None
    loops = raw.get("loop_count")
    continued = bool(raw.get("stop_hook_active") or raw.get("continuation_active")) or (isinstance(loops, int) and loops > 0)
    transcript = _first_str(raw, "transcript_path", "transcriptPath")
    return Event(EVENTS.get(name or ""), session, cwd, tool_input, continued, transcript)


# --- the repository and the session ---------------------------------------------------------------------------------


def project_root(seen: Event, repo: str | None, host: str) -> Path | None:
    """`--repo` when given; else the git top level above the host's directory, else that directory itself. Without
    a directory from the host, the process's own, except for Antigravity, whose plugin hooks run in the plugin's
    directory, which is no project."""
    if repo:
        root = Path(repo).expanduser()
        if not root.is_dir():
            raise HookError(f"{repo}: not a directory")
        return root.resolve()
    if seen.cwd is None and host == "antigravity":
        return None
    start = Path(seen.cwd) if seen.cwd else Path.cwd()
    if not start.is_dir():
        return None
    try:
        res = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        res = None
    top = res.stdout.strip() if res is not None and res.returncode == 0 else ""
    return (Path(top) if top else start).resolve()


class Memory:
    """What this session has been told already, so that nothing is said twice, and what waits to be told. One JSON
    file per host session in STATE_DIR, named by a hash of the session id; without a session id nothing is
    remembered."""

    def __init__(self, session: object, now: float):
        self.now = now
        self.path = STATE_DIR / (hashlib.sha256(session.encode("utf-8")).hexdigest()[:16] + ".json") if isinstance(session, str) and session else None
        self.told: dict[str, list[str]] = {}
        if self.path is not None:
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                loaded = None
            if isinstance(loaded, dict):
                self.told = {k: [x for x in v if isinstance(x, str)] for k, v in loaded.items() if isinstance(k, str) and isinstance(v, list)}

    def seen(self, audience: str, key: str) -> bool:
        return key in self.told.get(audience, [])

    def note(self, audience: str, key: str) -> None:
        self.told.setdefault(audience, []).append(key)

    def queue(self, texts: list[str]) -> None:
        """Sentences for the agent that the host cannot take now (Antigravity's PostToolUse); the last few are kept."""
        pending = self.told.setdefault("pending", [])
        pending.extend(texts)
        del pending[:-PENDING_KEPT]

    def flush(self) -> list[str]:
        return self.told.pop("pending", [])

    def save(self) -> None:
        if self.path is None:
            return
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.told, sort_keys=True), encoding="utf-8")
        for stale in STATE_DIR.glob("*.json"):
            try:
                if stale != self.path and self.now - stale.stat().st_mtime > STATE_DAYS * 86400:
                    stale.unlink()
            except OSError:
                pass


# --- after an edit ----------------------------------------------------------------------------------------------------


def _path_key(key: str) -> bool:
    """Whether a tool argument names a file: Claude Code's `file_path` and `notebook_path`, Copilot's and Kiro's
    `path`, Cursor's `file_path`, Antigravity's `TargetFile`, and any other spelling that ends the same way."""
    flat = key.lower().replace("_", "")
    return flat.endswith("path") or flat.endswith("file")


def edited_files(seen: Event, root: Path) -> list[str]:
    """Project-relative paths of the files the tool touched and that are still there: the path arguments of the
    hosts' editing tools, and the `*** Update File:` headers of a Codex patch wherever they sit in the arguments."""
    if not isinstance(seen.tool_input, dict):
        return []
    base = Path(seen.cwd) if seen.cwd else root
    found: list[str] = []
    for key, value in seen.tool_input.items():
        if not isinstance(value, str) or not value:
            continue
        for raw in [value] if _path_key(key) else PATCH_HEADER.findall(value):
            path = Path(raw)
            if not path.is_absolute():
                path = base / path
            try:
                rel = path.resolve().relative_to(root).as_posix()
            except ValueError:  # outside the project
                continue
            if rel not in found and (root / rel).is_file():
                found.append(rel)
    return found


def after_edit(seen: Event, repo: str | None, now: float, host: str) -> dict | str | None:
    root = project_root(seen, repo, host)
    if root is None:
        return None
    paths = edited_files(seen, root)
    if not paths:
        return None
    memory = Memory(seen.session, now)
    fresh = [p for p in paths if not memory.seen("edits", p)]
    if not fresh:
        return None
    analysis = analyze(root, _configured(root, now), now=now)
    said = []
    for rel in fresh[:EDITS_SPOKEN]:
        memory.note("edits", rel)
        if rel not in analysis.records:
            continue
        try:
            found = modules.impact(analysis, rel)
        except TargetError:
            continue
        direct = sorted(p for p in analysis.graph.inbound.get(rel, ()) if p in analysis.records and not analysis.records[p].is_test)
        text = impact_text(rel, found, direct)
        if text:
            said.append(text)
    if host == "antigravity":  # its PostToolUse carries nothing back; the next PreInvocation does
        memory.queue(said)
    memory.save()
    if not said or host == "antigravity":
        return None
    return edit_answer(host, "\n\n".join(said))


def edit_answer(host: str, text: str) -> dict | str:
    """The host's shape for context next to a tool's result."""
    if host == "copilot":
        return {"additionalContext": text}
    if host == "cursor":
        return {"additional_context": text}
    if host == "kiro":  # what a command hook prints is added to the agent's context as it is
        return text
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}


def at_invocation(seen: Event, now: float) -> dict | None:
    """Antigravity, before the model is called: the sentences its PostToolUse hooks left waiting, as one injected
    system message."""
    memory = Memory(seen.session, now)
    pending = memory.flush()
    if not pending:
        return None
    memory.save()
    return {"injectSteps": [{"systemMessage": {"systemMessage": "\n\n".join(pending)}}]}


def _listed(paths: list[str], limit: int) -> str:
    shown = ", ".join(f"`{p}`" for p in paths[:limit])
    return shown + (f" and {len(paths) - limit} more" if len(paths) > limit else "")


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def impact_text(rel: str, found: dict, direct: list[str]) -> str | None:
    """A few factual sentences for the agent, or None when nothing in the repository depends on the file."""
    d, t = found["dependents"], found["tests"]
    if not d["files"] and not t["files"]:
        return None
    if d["files"]:
        where = f" in {_count(len(d['modules']), 'module')}" if len(d["modules"]) > 1 else ""
        depend = f"{_count(d['files'], 'code file')}{where} depend{'s' if d['files'] == 1 else ''} on it, {d['direct']} directly" + (f" ({_listed(direct, FILES_LISTED)})" if direct else "")
    else:
        depend = "no code file depends on it"
    if t["files"]:
        tests = f"{_count(t['files'], 'test file')} reach{'es' if t['files'] == 1 else ''} it ({_listed(t['paths'], TESTS_LISTED)}), candidates to run, not runs"
    else:
        tests = "no test file reaches it"
    sentences = [f"Keika, on `{rel}`: {depend}; {tests}."]
    owners = found.get("owners") or []
    if owners:
        people = ", ".join(f"{o['name']} {o['share']}%" for o in owners)
        others = found.get("contributors", 0) - len(owners)
        if sum(o["share"] for o in owners) < 50 and others > 0:
            people += f" and {_count(others, 'other')}"
        sentences.append(f"The code it reaches is maintained by {people}.")
    sentences.append(f"The evidence and the full lists: `keika impact {rel}`.")
    return " ".join(sentences)


# --- when the agent stops --------------------------------------------------------------------------------------------


def at_stop(seen: Event, repo: str | None, now: float, host: str) -> dict | Warn | None:
    root = project_root(seen, repo, host)
    if root is None:
        return None
    cfg = _configured(root, now)
    try:
        result = since.check(root, cfg, since="HEAD", now=now)
    except since.CheckError:  # not a git repository, or no commit yet: nothing to compare the work with
        return None
    findings = [f for f in result["findings"] if f["severity"] != "info"]
    if not findings:
        return None
    audience = "agent" if host in AGENT_ONLY or (cfg.stop_hook == "block" and not seen.continued) else "person"
    memory = Memory(seen.session, now)
    fresh = [f for f in findings if not memory.seen(audience, f["id"])]
    if not fresh:
        return None
    for f in fresh:
        memory.note(audience, f["id"])
    memory.save()
    return stop_answer(host, stop_text(fresh), audience)


def stop_answer(host: str, text: str, audience: str) -> dict | Warn:
    """The host's shape for the findings: to the person as its message or warning, to the agent as its "go on"."""
    if audience == "person":
        return Warn(text) if host == "copilot" else {"systemMessage": text}
    if host == "cursor":
        return {"followup_message": text}
    if host == "antigravity":
        return {"decision": "continue", "reason": text}
    return {"decision": "block", "reason": text}


def stop_text(findings: list[dict]) -> str:
    """One paragraph: each finding's own title, the files it names, and where the evidence is."""
    bits = []
    for f in findings[:4]:
        files = _listed(f["files"], 3)
        bits.append(f["title"] + (f" ({files})" if files else ""))
    more = f"; and {_count(len(findings) - 4, 'more finding')}" if len(findings) > 4 else ""
    return "Keika, on the uncommitted work: " + "; ".join(bits) + more + ". The evidence: `keika check --since HEAD`; the page to hand over: `keika brief --since HEAD`."
