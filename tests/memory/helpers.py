import atexit
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

# keika itself: installed, else the checkout `KEIKA_CORE` names, else a sibling checkout of the keika repository, so
# that the suite runs on a machine where neither package is installed.
try:
    import keika  # noqa: F401
except ImportError:
    for candidate in [os.environ.get("KEIKA_CORE"), *(str(Path(__file__).resolve().parents[2] / name) for name in ("keika", "repolife"))]:
        if candidate and (Path(candidate) / "keika" / "__init__.py").is_file():
            sys.path.insert(0, candidate)
            break
    else:
        raise ImportError("keika is not installed and no checkout of it was found: `pip install keika`, or set KEIKA_CORE to its checkout")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # keika_memory itself, from this checkout

# The suite's own places, never the person's: keika's cache, Memory's home and the engine's list of projects, each
# removed when the test process ends. Each `Home` test gets homes of its own inside the test.
for _name, _prefix in (("KEIKA_CACHE_DIR", "keika-test-cache-"), ("KEIKA_MEMORY_HOME", "keika-memory-test-home-"), ("KEIKA_DESK_HOME", "keika-memory-test-desk-"), ("CLAUDE_CONFIG_DIR", "keika-memory-test-claude-"), ("CODEX_HOME", "keika-memory-test-codex-")):
    _made = tempfile.mkdtemp(prefix=_prefix)
    os.environ[_name] = _made
    atexit.register(shutil.rmtree, _made, ignore_errors=True)


def run(*argv):
    """`keika ARGV` in this process, with this package's command added as an installation adds it: the exit code,
    what was printed, what was said on standard error."""
    from keika import cli  # here, not above: keika is on the path only once this module has run
    from keika_memory import commands

    added = [("memory", commands.register_memory)]  # what this package's `keika.commands` entry point hands to keika
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "extras", return_value=added), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", *args], cwd=root, check=True, capture_output=True)
    return done.stdout.decode()


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


CODE = "".join(f"line {i}\n" for i in range(1, 31))


class Home(unittest.TestCase):
    """Memory's home and the engine's list of its own per test, and a helper to make repositories in it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "memory-home"
        self.desk = self.tmp / "desk-home"
        self.claude = self.tmp / "claude-home"  # the agents' own directories: never the person's
        self.codex = self.tmp / "codex-home"
        patcher = mock.patch.dict(os.environ, {"KEIKA_MEMORY_HOME": str(self.home), "KEIKA_DESK_HOME": str(self.desk), "CLAUDE_CONFIG_DIR": str(self.claude), "CODEX_HOME": str(self.codex)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo(self, name: str, files: dict[str, str] | None = None) -> Path:
        """A repository with one commit of `files` (one file of thirty lines by default)."""
        root = self.tmp / name
        root.mkdir(parents=True)
        git(root, "init", "-q")
        write(root, files if files is not None else {"src/app.py": CODE})
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "first")
        return root

    def commit(self, root: Path, message: str = "more") -> str:
        git(root, "add", "-A")
        git(root, "commit", "-q", "--allow-empty", "-m", message)
        return git(root, "rev-parse", "HEAD").strip()

    def projects(self, entries: list[tuple[Path, str | None]]) -> None:
        """The engine's list, as `keika projects` writes it."""
        self.desk.mkdir(parents=True, exist_ok=True)
        doc = {"version": 1, "projects": [{"path": str(p), "module": m, "added": "2026-12-02"} for p, m in entries]}
        (self.desk / "projects.json").write_text(json.dumps(doc), encoding="utf-8")


class _Nesting(HTMLParser):
    VOID = frozenset({"meta", "br", "link", "input", "img"})

    def __init__(self):
        super().__init__()
        self.stack = []
        self.wrong = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.wrong.append((tag, self.stack[-3:]))


def well_nested(text):
    parser = _Nesting()
    parser.feed(text)
    return parser.wrong == [] and parser.stack == []


class FakeDoor:
    """A stand-in for the door on a loopback port: its state at `/keika/door`, and one canned chat completion for
    every request, each request kept (`asked`: the headers and the body). No model runs."""

    def __init__(self, answer="[]", serving="fake-coder-0.5b", pin=None, kind="door"):
        import http.server
        import threading

        self.answer, self.serving, self.pin, self.kind = answer, serving, pin, kind
        self.asked = []
        door = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _json(self, status, doc):
                data = json.dumps(doc).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/keika/door":
                    return self._json(200, {"kind": door.kind, "serving": door.serving, "pin": door.pin, "endpoint": door.url + "/v1"})
                self._json(404, {})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                door.asked.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                self._json(200, {"model": "default_model", "choices": [{"index": 0, "message": {"role": "assistant", "content": door.answer}}]})  # as the runtime behind the door answers

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        if self.thread.is_alive():
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()


def claude_transcript(path: Path, turns, session="sess-claude-1", model="claude-test-model", cwd="/work/app") -> Path:
    """A transcript as Claude Code writes one, made up: `turns` is (who, text) pairs; each turn of the agent also has
    a tool call and its result, thinking, and a reminder, which are not read."""
    lines = [{"type": "queue-operation", "operation": "enqueue", "sessionId": session}]
    for who, text in turns:
        base = {"sessionId": session, "cwd": cwd, "isSidechain": False, "version": "9.9.9"}
        if who == "user":
            lines.append({**base, "type": "user", "message": {"role": "user", "content": text + "<system-reminder>Not read.</system-reminder>"}})
        else:
            lines.append({**base, "type": "assistant", "message": {"model": model, "role": "assistant", "content": [{"type": "thinking", "thinking": "Not read: thinking."}, {"type": "text", "text": text}, {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "not read"}}]}})
            lines.append({**base, "type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "Not read: a tool's output."}]}})
    lines.append({"type": "assistant", "sessionId": session, "isSidechain": True, "message": {"model": model, "role": "assistant", "content": [{"type": "text", "text": "Not read: a side chain."}]}})
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return path


def codex_transcript(path: Path, turns, session="sess-codex-1", model="codex-test-model", cwd="/work/app") -> Path:
    """A transcript as Codex writes one, made up."""
    lines = [
        {"timestamp": "2026-12-03T00:00:00Z", "type": "session_meta", "payload": {"id": session, "cwd": cwd, "originator": "codex_cli_rs"}},
        {"timestamp": "2026-12-03T00:00:01Z", "type": "turn_context", "payload": {"cwd": cwd, "model": model}},
        {"type": "response_item", "payload": {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "Not read: instructions."}]}},
    ]
    for who, text in turns:
        kind = "input_text" if who == "user" else "output_text"
        lines.append({"type": "response_item", "payload": {"type": "message", "role": who, "content": [{"type": kind, "text": text}]}})
        lines.append({"type": "response_item", "payload": {"type": "reasoning", "summary": [], "encrypted_content": "Not read."}})
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return path
