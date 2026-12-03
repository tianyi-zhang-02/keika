"""`keika hook`: what a host's lifecycle hook gets back after an edit and when the agent stops, in each host's shape."""

import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempRepo, git, write_tree
from keika import cli, hook

PROJECT = {
    "pkg/__init__.py": "",
    "pkg/core.py": "def f():\n    return 1\n",
    "pkg/app.py": "from pkg import core\n\nprint(core.f())\n",
    "pkg/cli.py": "from pkg.core import f\n\nprint(f())\n",
    "pkg/alone.py": "X = 1\n",
    "tests/test_core.py": "from pkg.core import f\n\n\ndef test_f():\n    assert f() == 1\n",
}
ALICE = ("Alice", "alice@example.com")


class HookRepo(TempRepo):
    def setUp(self):
        super().setUp()
        write_tree(self.root, PROJECT)
        git(self.root, "init", "-q")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "start", author=ALICE)  # today, so that Alice is an active owner
        state = Path(self._tmp.name) / "state"
        patcher = mock.patch.object(hook, "STATE_DIR", state)
        patcher.start()
        self.addCleanup(patcher.stop)

    def edit(self, rel: str, session: str = "s1", tool: str = "Edit", **extra) -> dict:
        return {"hook_event_name": "PostToolUse", "session_id": session, "cwd": str(self.root), "tool_name": tool, "tool_input": {"file_path": str(self.root / rel), **extra}}

    def stop(self, session: str = "s1", active: bool = False) -> dict:
        return {"hook_event_name": "Stop", "session_id": session, "cwd": str(self.root), "stop_hook_active": active}


class AfterEditTest(HookRepo):
    def test_an_edit_tells_the_agent_what_the_file_reaches(self):
        answer = hook.respond(self.edit("pkg/core.py"))
        self.assertEqual(answer["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        text = answer["hookSpecificOutput"]["additionalContext"]
        self.assertTrue(text.startswith("Keika, on `pkg/core.py`: 2 code files depend on it, 2 directly (`pkg/app.py`, `pkg/cli.py`); 1 test file reaches it (`tests/test_core.py`), candidates to run, not runs."), text)
        self.assertIn("maintained by Alice 100%.", text)
        self.assertTrue(text.endswith("`keika impact pkg/core.py`."), text)
        self.assertNotIn("alice@", text)
        self.assertEqual(set(answer), {"hookSpecificOutput"})  # no decision, nothing blocks

    def test_each_file_is_spoken_about_once_per_session(self):
        self.assertIsNotNone(hook.respond(self.edit("pkg/core.py")))
        self.assertIsNone(hook.respond(self.edit("pkg/core.py")))
        self.assertIsNone(hook.respond(self.edit("pkg/core.py", tool="Write", content="x")))
        self.assertIsNotNone(hook.respond(self.edit("pkg/core.py", session="another session")))
        self.assertEqual(len(list(hook.STATE_DIR.glob("*.json"))), 2)

    def test_without_a_session_id_nothing_is_remembered(self):
        event = self.edit("pkg/core.py")
        del event["session_id"]
        self.assertIsNotNone(hook.respond(event))
        self.assertIsNotNone(hook.respond(event))
        self.assertFalse(hook.STATE_DIR.exists())

    def test_a_file_nothing_depends_on_is_passed_over_in_silence(self):
        self.assertIsNone(hook.respond(self.edit("pkg/alone.py")))
        write_tree(self.root, {"pkg/new.py": "Y = 2\n"})
        self.assertIsNone(hook.respond(self.edit("pkg/new.py", tool="Write", content="Y = 2\n")))

    def test_a_codex_patch_names_its_files_in_the_command(self):
        patch = "*** Begin Patch\n*** Update File: pkg/core.py\n@@\n-    return 1\n+    return 2\n*** Add File: pkg/alone.py\n+X = 1\n*** End Patch\n"
        event = {"hook_event_name": "PostToolUse", "session_id": "codex", "cwd": str(self.root), "tool_name": "apply_patch", "tool_input": {"command": patch}}
        text = hook.respond(event)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Keika, on `pkg/core.py`:", text)
        self.assertNotIn("pkg/alone.py", text)  # touched too, but nothing depends on it

    def test_a_file_outside_the_project_or_gone_or_unknown_is_ignored(self):
        self.assertIsNone(hook.respond(self.edit("pkg/core.py", **{"file_path": "/etc/hosts"})))
        self.assertIsNone(hook.respond(self.edit("pkg/missing.py")))
        event = self.edit("pkg/core.py")
        event["tool_input"] = {"command": "ls"}
        self.assertIsNone(hook.respond(event))
        event["tool_input"] = "not an object"
        self.assertIsNone(hook.respond(event))

    def test_the_project_is_the_git_top_level_above_the_cwd(self):
        event = self.edit("pkg/core.py")
        event["cwd"] = str(self.root / "pkg")
        self.assertIn("`pkg/core.py`", hook.respond(event)["hookSpecificOutput"]["additionalContext"])

    def test_other_events_say_nothing(self):
        self.assertIsNone(hook.respond({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(self.root)}))
        self.assertIsNone(hook.respond({"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(self.root), "tool_input": {"file_path": str(self.root / "pkg/core.py")}}))
        self.assertIsNone(hook.respond({"session_id": "s1", "cwd": str(self.root)}))


class AtStopTest(HookRepo):
    def test_a_clean_tree_and_a_harmless_change_say_nothing(self):
        self.assertIsNone(hook.respond(self.stop()))
        write_tree(self.root, {"pkg/core.py": "def f():\n    return 2\n"})
        self.assertIsNone(hook.respond(self.stop()))

    def test_the_person_hears_what_the_uncommitted_work_did_once(self):
        (self.root / "pkg/core.py").unlink()
        answer = hook.respond(self.stop())
        self.assertEqual(set(answer), {"systemMessage"})
        text = answer["systemMessage"]
        self.assertTrue(text.startswith("Keika, on the uncommitted work: `pkg/core.py` was deleted but is still imported (`pkg/app.py`, `pkg/cli.py`, `tests/test_core.py`)"), text)
        self.assertTrue(text.endswith("The evidence: `keika check --since HEAD`; the page to hand over: `keika brief --since HEAD`."), text)
        self.assertIsNone(hook.respond(self.stop()))
        self.assertIsNotNone(hook.respond(self.stop(session="s2")))

    def test_stop_hook_block_hands_the_findings_to_the_agent_first(self):
        write_tree(self.root, {".keika.toml": 'stop_hook = "block"\n'})
        (self.root / "pkg/core.py").unlink()
        first = hook.respond(self.stop())
        self.assertEqual(first["decision"], "block")
        self.assertIn("`pkg/core.py` was deleted but is still imported", first["reason"])
        self.assertNotIn("systemMessage", first)
        second = hook.respond(self.stop(active=True))  # the host continued once; what is still open goes to the person
        self.assertEqual(set(second), {"systemMessage"})
        self.assertIsNone(hook.respond(self.stop(active=True)))
        self.assertIsNone(hook.respond(self.stop()))

    def test_a_directory_without_git_says_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:  # not inside the test repository, whose top level the hook would find
            plain = Path(tmp) / "plain"
            write_tree(plain, {"a.py": "import b\n", "b.py": ""})
            self.assertIsNone(hook.respond({"hook_event_name": "Stop", "session_id": "s", "cwd": str(plain)}))
            spoken = hook.respond({"hook_event_name": "PostToolUse", "session_id": "s", "cwd": str(plain), "tool_input": {"file_path": str(plain / "b.py")}})
            text = spoken["hookSpecificOutput"]["additionalContext"]  # impact needs no history, so an edit still speaks
            self.assertTrue(text.startswith("Keika, on `b.py`: 1 code file depends on it, 1 directly (`a.py`); no test file reaches it."), text)
            self.assertNotIn("maintained by", text)


class RunTest(HookRepo):
    def run_hook(self, stdin: str, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(stdin)), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["hook", *argv])
        return code, out.getvalue(), err.getvalue()

    def test_the_command_prints_the_answer_or_nothing(self):
        code, out, err = self.run_hook(json.dumps(self.edit("pkg/core.py")), "--repo", str(self.root))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        code, out, err = self.run_hook(json.dumps(self.edit("pkg/alone.py")), "--repo", str(self.root))
        self.assertEqual((code, out, err), (0, "", ""))

    def test_bad_input_or_a_bad_configuration_is_one_line_and_exit_1(self):
        code, out, err = self.run_hook("not json\n")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "keika hook: stdin is not a JSON object (the host's event)\n")
        write_tree(self.root, {".keika.toml": 'stop_hook = "maybe"\n'})
        code, out, err = self.run_hook(json.dumps(self.stop()), "--repo", str(self.root))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("`stop_hook` must be one of 'inform', 'block'", err)
        code, _, err = self.run_hook(json.dumps(self.stop()), "--repo", str(self.root / "nope"))
        self.assertEqual(code, 1)
        self.assertIn("not a directory", err)

    def test_the_command_takes_the_root_as_repo_only(self):
        self.assertEqual(cli.build_parser().parse_args(["hook", "--repo", "x"]).repo, "x")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["hook", "x"])


class HostsTest(HookRepo):
    """`--host`: the same two moments, read from each host's fields and answered in each host's JSON."""

    def run_hook(self, event: dict, host: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(event))), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["hook", "--host", host])
        return code, out.getvalue(), err.getvalue()

    def test_the_event_is_read_whatever_the_host_calls_its_fields(self):
        seen = hook.read_event({"hook_event_name": "agentStop", "sessionId": "s", "cwd": "/w", "stop_hook_active": True}, "copilot")
        self.assertEqual((seen.kind, seen.session, seen.cwd, seen.continued), ("stop", "s", "/w", True))
        seen = hook.read_event({"hook_event_name": "postToolUse", "conversation_id": "c", "workspace_roots": ["/a", "/b"], "tool_input": {"file_path": "x.py"}}, "cursor")
        self.assertEqual((seen.kind, seen.session, seen.cwd, seen.tool_input), ("edit", "c", "/a", {"file_path": "x.py"}))
        seen = hook.read_event({"toolName": "edit", "toolArgs": json.dumps({"path": "x.py"}), "cwd": "/w"}, "copilot")  # its camelCase payload names no event; the fields do
        self.assertEqual((seen.kind, seen.tool_input, seen.session), ("edit", {"path": "x.py"}, None))
        seen = hook.read_event({"hookEventName": "PreInvocation", "conversationId": "a", "workspacePaths": [], "cwd": "/agent"}, "antigravity")
        self.assertEqual((seen.kind, seen.session, seen.cwd), ("invocation", "a", "/agent"))
        self.assertEqual(hook.read_event({"hook_event_name": "stop", "conversation_id": "c", "loop_count": 2}, "cursor").continued, True)
        self.assertIsNone(hook.read_event({"session_id": "s"}, "claude").kind)
        self.assertIsNone(hook.read_event({"toolArgs": "not json", "cwd": "/w"}, "copilot").tool_input)
        self.assertTrue(all(hook._path_key(k) for k in ("file_path", "notebook_path", "path", "TargetFile", "filePath", "AbsolutePath", "relative_workspace_path")))
        self.assertFalse(any(hook._path_key(k) for k in ("command", "content", "CodeContent", "old_string", "Description")))

    def test_codex_is_claude_codes_shape_and_an_unknown_host_is_refused(self):
        self.assertEqual(hook.respond(self.edit("pkg/core.py"), host="codex")["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertEqual(cli.build_parser().parse_args(["hook"]).host, "claude")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["hook", "--host", "emacs"])
        with self.assertRaises(hook.HookError):
            hook.respond(self.edit("pkg/core.py"), host="emacs")

    def test_copilot_reads_claude_codes_fields_and_takes_its_own_key(self):
        # the PascalCase event names of `.github/hooks/keika.json` bring Claude Code's fields; the answer is Copilot's top-level key
        event = {**self.edit("pkg/core.py"), "timestamp": "2026-11-30T10:00:00Z", "tool_result": {"result_type": "success", "text_result_for_llm": "ok"}}
        answer = hook.respond(event, host="copilot")
        self.assertEqual(set(answer), {"additionalContext"})
        self.assertTrue(answer["additionalContext"].startswith("Keika, on `pkg/core.py`: 2 code files depend on it"), answer)
        camel = {"sessionId": "c2", "cwd": str(self.root), "toolName": "edit", "toolArgs": json.dumps({"path": "pkg/core.py", "old_str": "1", "new_str": "2"})}
        self.assertIn("`pkg/core.py`", hook.respond(camel, host="copilot")["additionalContext"])
        self.assertEqual(self.run_hook(self.edit("pkg/alone.py", session="c3"), "copilot"), (0, "", ""))

    def test_copilot_warns_the_person_at_a_stop_and_tells_the_agent_on_request(self):
        (self.root / "pkg/core.py").unlink()
        code, out, err = self.run_hook(self.stop(), "copilot")  # exit 2: Copilot shows stderr as a warning and goes on
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("Keika, on the uncommitted work: `pkg/core.py` was deleted but is still imported"), err)
        self.assertEqual(self.run_hook(self.stop(), "copilot"), (0, "", ""))  # said once
        write_tree(self.root, {".keika.toml": 'stop_hook = "block"\n'})
        first = hook.respond(self.stop(session="s2"), host="copilot")
        self.assertEqual((first["decision"], set(first)), ("block", {"decision", "reason"}))
        self.assertIsInstance(hook.respond(self.stop(session="s2", active=True), host="copilot"), hook.Warn)

    def test_cursor_speaks_its_own_fields_and_keys_and_its_stop_hook_reaches_the_agent(self):
        common = {"conversation_id": "c1", "generation_id": "g1", "workspace_roots": [str(self.root)], "cursor_version": "2.0"}
        edit = {**common, "hook_event_name": "postToolUse", "tool_name": "Write", "tool_input": {"file_path": str(self.root / "pkg/core.py")}, "tool_output": "{}", "cwd": str(self.root)}
        answer = hook.respond(edit, host="cursor")
        self.assertEqual(set(answer), {"additional_context"})
        self.assertIn("`pkg/core.py`", answer["additional_context"])
        self.assertIsNone(hook.respond(edit, host="cursor"))  # the conversation is the session
        self.assertEqual(self.run_hook(edit, "cursor"), (0, "{}\n", ""))  # nothing to add is the empty object, which Cursor does not log as a failure
        (self.root / "pkg/core.py").unlink()
        stop = {**common, "hook_event_name": "stop", "status": "completed", "loop_count": 0}
        answer = hook.respond(stop, host="cursor")
        self.assertEqual(set(answer), {"followup_message"})  # the one thing Cursor's stop hook carries, so the agent hears it
        self.assertTrue(answer["followup_message"].startswith("Keika, on the uncommitted work:"), answer)
        self.assertIsNone(hook.respond({**stop, "loop_count": 1}, host="cursor"))
        write_tree(self.root, {".keika.toml": 'stop_hook = "inform"\n'})  # no person to inform at Cursor's stop: the agent still hears it
        self.assertEqual(set(hook.respond({**stop, "conversation_id": "c2"}, host="cursor")), {"followup_message"})

    def test_kiro_hears_the_text_as_it_is_and_keeps_working_on_a_decision(self):
        edit = {"hook_event_name": "PostToolUse", "cwd": str(self.root), "session_id": "k1", "tool_name": "fs_write", "tool_input": {"command": "create", "path": str(self.root / "pkg/core.py")}, "tool_response": {"success": True}}
        answer = hook.respond(edit, host="kiro")
        self.assertIsInstance(answer, str)  # what the command prints is added to the agent's context as it is
        self.assertTrue(answer.startswith("Keika, on `pkg/core.py`:"), answer)
        code, out, err = self.run_hook({**edit, "session_id": "k2"}, "kiro")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("Keika, on"), out)
        self.assertEqual(self.run_hook({**edit, "session_id": "k2"}, "kiro"), (0, "", ""))
        (self.root / "pkg/core.py").unlink()
        stop = {"hook_event_name": "Stop", "cwd": str(self.root), "session_id": "k1"}
        answer = hook.respond(stop, host="kiro")
        self.assertEqual(answer["decision"], "block")  # Kiro's word for "keep working"; the agent is its stop hook's one audience
        self.assertIn("`pkg/core.py` was deleted but is still imported", answer["reason"])
        self.assertIsNone(hook.respond(stop, host="kiro"))

    def test_antigravity_queues_an_edit_for_the_next_invocation_and_never_takes_its_own_directory_for_the_project(self):
        common = {"conversationId": "a1", "workspacePaths": [str(self.root)], "modelName": "m"}  # an older CLI: no event name, no cwd
        edit = {**common, "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(self.root / "pkg/core.py"), "CodeContent": "x"}}, "stepIdx": 3}
        self.assertIsNone(hook.respond(edit, host="antigravity"))  # PostToolUse carries nothing back
        self.assertEqual(self.run_hook(edit, "antigravity"), (0, "{}\n", ""))
        before = {**common, "hookEventName": "PreInvocation", "invocationNum": 1, "initialNumSteps": 4, "cwd": str(self.root)}
        answer = hook.respond(before, host="antigravity")
        (step,) = answer["injectSteps"]
        self.assertTrue(step["systemMessage"]["systemMessage"].startswith("Keika, on `pkg/core.py`: 2 code files depend on it"), answer)
        self.assertIsNone(hook.respond(before, host="antigravity"))  # delivered once
        self.assertEqual(self.run_hook(before, "antigravity"), (0, "{}\n", ""))
        with mock.patch.object(hook.Path, "cwd", side_effect=AssertionError("the plugin's directory was taken for the project")):
            self.assertIsNone(hook.respond({"conversationId": "a2", "toolCall": {"name": "write_to_file", "args": {"TargetFile": "pkg/core.py"}}}, host="antigravity"))
            self.assertIsNone(hook.respond({"conversationId": "a2", "fullyIdle": True, "terminationReason": "model_stop"}, host="antigravity"))
        (self.root / "pkg/core.py").unlink()
        stop = {**common, "executionNum": 1, "terminationReason": "model_stop", "fullyIdle": True}
        answer = hook.respond(stop, host="antigravity")
        self.assertEqual(answer["decision"], "continue")  # its word for "keep working"; the reason is injected as a system message
        self.assertIn("`pkg/core.py` was deleted but is still imported", answer["reason"])
        self.assertIsNone(hook.respond({**stop, "continuation_active": True}, host="antigravity"))


class Point:
    """An entry point as `importlib.metadata` hands one out."""

    def __init__(self, name, loaded=None, error=None):
        self.name, self._loaded, self._error = name, loaded, error

    def load(self):
        if self._error:
            raise self._error
        return self._loaded


class ListenersTest(HookRepo):
    """Another installed package hears each event through the `keika.hooks` entry points."""

    def listen(self, *points):
        return mock.patch.object(hook.importlib.metadata, "entry_points", return_value=list(points))

    def run_hook(self, event, host="claude"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = hook.run(json.dumps(event), None, host=host)
        return code, out.getvalue(), err.getvalue()

    def test_a_listener_hears_the_edit_and_the_stop_with_the_project_and_the_files(self):
        heard = []
        with self.listen(Point("desk", heard.append)) as asked:
            code, out, _ = self.run_hook(self.edit("pkg/core.py"), host="codex")
            self.assertEqual(code, 0)
            self.assertIn("additionalContext", out)  # the answer is the hook's own, as without a listener
            self.run_hook(self.stop())
            self.run_hook({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(self.root)})
        asked.assert_called_with(group="keika.hooks")
        edit, stop, other = heard
        self.assertEqual({k: edit[k] for k in ("host", "kind", "session", "cwd", "root", "files")}, {"host": "codex", "kind": "edit", "session": "s1", "cwd": str(self.root), "root": str(self.root), "files": ["pkg/core.py"]})
        self.assertAlmostEqual(edit["at"], time.time(), delta=60)
        self.assertEqual((stop["host"], stop["kind"], stop["files"]), ("claude", "stop", []))
        self.assertEqual((other["kind"], other["session"], other["root"]), (None, "s1", str(self.root)))

    def test_a_listener_cannot_change_the_answer_or_fail_the_hook(self):
        quiet = self.run_hook(self.edit("pkg/core.py", session="a"))
        heard = []

        def spoil(event):
            event["kind"] = "spoiled"  # its own copy
            raise RuntimeError("the listener's own fault")

        with self.listen(Point("bad", spoil), Point("gone", error=ImportError("no such module")), Point("good", heard.append)):
            loud = self.run_hook(self.edit("pkg/core.py", session="b"))
        self.assertEqual(loud, quiet)  # the same exit code, the same answer, nothing on stderr
        self.assertEqual([e["kind"] for e in heard], ["edit"])

    def test_without_a_listener_nothing_more_is_read(self):
        with self.listen() as asked, mock.patch.object(hook, "read_event", wraps=hook.read_event) as read:
            hook.tell(self.edit("pkg/core.py"), None, "claude")
            self.assertEqual(read.call_count, 0)
        asked.assert_called_once_with(group="keika.hooks")
        with mock.patch.object(hook.importlib.metadata, "entry_points", side_effect=OSError("unreadable")):
            hook.tell(self.edit("pkg/core.py"), None, "claude")  # and unreadable metadata is no event at all

    def test_a_hook_that_failed_tells_no_one(self):
        heard = []
        with self.listen(Point("desk", heard.append)):
            code, _, err = self.run_hook(self.stop(), host="emacs")
        self.assertEqual((code, heard), (1, []))
        self.assertIn("--host must be one of", err)


    def test_a_listener_hears_the_transcript_and_the_compaction_while_the_transcript_is_whole(self):
        heard = []
        transcript = str(self.root / "session.jsonl")  # a path only: neither Keika nor the test opens it
        with self.listen(Point("memory", heard.append)):
            before = self.run_hook({"hook_event_name": "PreCompact", "session_id": "s1", "cwd": str(self.root), "transcript_path": transcript, "trigger": "auto"})
            self.run_hook({**self.stop(), "transcript_path": transcript})
            camel = self.run_hook({"hookEventName": "PreCompact", "sessionId": "s2", "cwd": str(self.root), "transcriptPath": transcript}, host="copilot")
            self.run_hook(self.edit("pkg/core.py", session="s3"))
        self.assertEqual(before, (0, "", ""))  # nothing to say before a compaction, to the host or the person
        self.assertEqual(camel, (0, "", ""))
        compact, stop, copilot, edit = heard
        self.assertEqual((compact["kind"], compact["session"], compact["root"], compact["transcript"]), ("compact", "s1", str(self.root), transcript))
        self.assertEqual((stop["kind"], stop["transcript"]), ("stop", transcript))
        self.assertEqual((copilot["host"], copilot["kind"], copilot["session"], copilot["transcript"]), ("copilot", "compact", "s2", transcript))
        self.assertIsNone(edit["transcript"])  # a host that names none


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.repo = TempRepo()
        self.repo.setUp()
        self.addCleanup(self.repo._tmp.cleanup)
        patcher = mock.patch.object(hook, "STATE_DIR", self.repo.root / "state")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_old_sessions_are_forgotten_and_broken_files_ignored(self):
        now = time.time()
        hook.STATE_DIR.mkdir()
        stale = hook.STATE_DIR / "old.json"
        stale.write_text("{}")
        os.utime(stale, (now - 10 * 86400, now - 10 * 86400))
        broken = hook.STATE_DIR / (hook.Memory("s", now).path.name)
        broken.write_text("{not json")
        memory = hook.Memory("s", now)
        self.assertFalse(memory.seen("edits", "a.py"))
        memory.note("edits", "a.py")
        memory.save()
        self.assertFalse(stale.exists())
        self.assertEqual(json.loads(broken.read_text()), {"edits": ["a.py"]})
        self.assertTrue(hook.Memory("s", now).seen("edits", "a.py"))

    def test_the_file_name_is_a_hash_of_the_session_never_the_id(self):
        memory = hook.Memory("abc/../../etc/passwd", time.time())
        self.assertEqual(memory.path.parent, hook.STATE_DIR)
        self.assertNotIn("passwd", memory.path.name)
        self.assertIsNone(hook.Memory(None, time.time()).path)
        self.assertIsNone(hook.Memory(42, time.time()).path)


if __name__ == "__main__":
    unittest.main()
