"""The plugin at the repository root: the Agent Plugins manifest and server file that Codex, Copilot, VS Code, Cursor
and Kiro read, Claude Code's and Antigravity's own manifests beside them, the marketplace files that let Claude Code
and Codex install from this repository, the hooks (Claude Code's and Codex's, Copilot's, Antigravity's), and the
launcher all of them run."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from keika import __version__, templates

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts" / "keika"
HOOK_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/keika" hook'  # Claude Code substitutes the variable; Codex sets it in the hook's environment
PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
ANTIGRAVITY_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"
# antigravity.google/docs/build-plugins, read 2026-11-30: the manifest's schema is closed too; these are the keys it shares with
# the portable one plus the two the Marketplace shows; `name` must be kebab-case under --strict
ANTIGRAVITY_KEYS = {"$schema", "name", "displayName", "logo", "version", "description", "author", "homepage", "repository", "license", "keywords", "suggestedPrompts"}
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# agent-plugins.org, 1.0.0: both schemas say `additionalProperties: false`
PLUGIN_KEYS = {"$schema", "name", "version", "description", "author", "homepage", "repository", "license", "keywords", "extensions"}
STDIO_KEYS = {"type", "command", "args", "env", "cwd"}


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class ManifestTest(unittest.TestCase):
    def test_the_three_manifests_describe_one_plugin_at_keikas_version(self):
        claude, portable, antigravity = load(".claude-plugin/plugin.json"), load("plugin.json"), load(".antigravity-plugin/plugin.json")
        for manifest in (claude, portable, antigravity):
            self.assertEqual(manifest["name"], "keika")
            self.assertEqual(manifest["version"], __version__)
            self.assertEqual(manifest["license"], "MIT")
            self.assertEqual(manifest["repository"], "https://github.com/tianyi-zhang-02/keika")
            self.assertLessEqual(set(manifest["author"]), {"name", "url"})  # no email, anywhere Keika writes
            self.assertNotIn("@", json.dumps(manifest))
        self.assertEqual(claude["description"], portable["description"])
        self.assertEqual(claude["keywords"], portable["keywords"])
        self.assertEqual((antigravity["description"], antigravity["keywords"], antigravity["author"]), (portable["description"], portable["keywords"], portable["author"]))

    def test_the_portable_manifest_keeps_to_the_agent_plugins_schema(self):
        portable = load("plugin.json")
        self.assertEqual(portable["$schema"], PLUGIN_SCHEMA)
        self.assertLessEqual(set(portable), PLUGIN_KEYS)
        openai = portable["extensions"]["com.openai"]
        self.assertEqual(openai["hooks"], "./hooks/hooks.json")
        self.assertEqual(openai["interface"]["displayName"], "Keika")

    def test_antigravity_reads_its_own_manifest_and_server_file(self):
        """Antigravity's schema takes every portable key but no others, so its two extra keys live in its own manifest, which
        takes precedence over the root one; it loads servers from mcp_config.json, with its own plugin-root variable."""
        manifest, portable = load(".antigravity-plugin/plugin.json"), load("plugin.json")
        self.assertEqual(manifest["$schema"], ANTIGRAVITY_SCHEMA)
        self.assertLessEqual(set(manifest), ANTIGRAVITY_KEYS)
        self.assertTrue(KEBAB.match(manifest["name"]), manifest["name"])
        interface = portable["extensions"]["com.openai"]["interface"]
        self.assertEqual((manifest["displayName"], manifest["suggestedPrompts"]), (interface["displayName"], interface["defaultPrompt"]))
        self.assertLessEqual(len(manifest["suggestedPrompts"]), 3)
        servers = load("mcp_config.json")
        self.assertEqual(servers, {"mcpServers": {"keika": {"command": "python3", "args": ["${PLUGIN_ROOT}/scripts/keika", "mcp", "--plugin"]}}})

    def test_the_logo_is_a_square_svg_inside_the_plugin_that_reads_on_both_themes(self):
        """Antigravity's manifest wants a 1:1 icon of 128 px or more with transparent padding, inside the plugin, as a relative
        path; it shows a generic icon without one (antigravity.google/docs/build-plugins, read 2026-11-30)."""
        rel = load(".antigravity-plugin/plugin.json")["logo"]
        self.assertEqual(rel, "assets/logo.svg")
        text = (ROOT / rel).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<svg ") and 'viewBox="0 0 256 256"' in text and 'width="256" height="256"' in text, text[:120])
        self.assertIn('rx="30"', text)  # a filled tile carries its own ground, so the mark reads on light and on dark
        self.assertEqual(set(re.findall(r"#[0-9a-f]{6}", text)), {"#17151e", "#f0eef6", "#b0a0ff"})  # ink, paper, the soft accent of the grain: no other colour
        self.assertEqual(text.count("<path "), 1)  # one silhouette, then the two eyes and the grain: no outline, no limbs
        self.assertEqual(text.count("<ellipse "), 2)
        self.assertTrue(text.index('x="26"') and 'width="204"' in text)  # about ten percent of transparent padding
        self.assertNotIn("http://www.w3.org/1999/xlink", text)
        self.assertNotIn("<script", text)

    def test_claude_code_starts_the_launcher_on_the_project(self):
        servers = load(".claude-plugin/plugin.json")["mcpServers"]
        self.assertEqual(servers, {"keika": {"command": "python3", "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/keika", "mcp", "--root", "${CLAUDE_PROJECT_DIR}"]}})

    def test_the_portable_server_entry_starts_the_launcher_as_a_plugin(self):
        """Agent Plugins 1.0: a `./` command is resolved against the plugin root and run there, with no variable to expand
        (Cursor expands none of the standard ones); `--plugin` keeps that directory from being taken for the checkout."""
        doc = load("mcp.json")
        self.assertEqual(doc["$schema"], MCP_SCHEMA)
        (server,) = doc["mcpServers"].values()
        self.assertLessEqual(set(server), STDIO_KEYS)
        self.assertEqual((server["type"], server["command"], server["args"]), ("stdio", "./scripts/keika", ["mcp", "--plugin"]))
        # a `.mcp.json` at the root would also be this repository's project servers in Claude Code, with the plugin's variables unexpanded
        self.assertFalse((ROOT / ".mcp.json").exists())


class MarketplaceTest(unittest.TestCase):
    def test_each_host_finds_the_plugin_at_the_repository_root(self):
        claude, codex = load(".claude-plugin/marketplace.json"), load(".agents/plugins/marketplace.json")
        self.assertEqual((claude["name"], codex["name"]), ("keika", "keika"))
        (entry,) = claude["plugins"]
        self.assertEqual((entry["name"], entry["source"]), ("keika", "./"))
        (entry,) = codex["plugins"]
        self.assertEqual((entry["name"], entry["source"]), ("keika", {"source": "local", "path": "./"}))
        self.assertEqual(set(entry["policy"]), {"installation", "authentication"})  # what Codex wants on every entry
        self.assertIn("category", entry)
        self.assertNotIn("@", json.dumps(claude) + json.dumps(codex))


class HooksTest(unittest.TestCase):
    def test_the_plugin_hooks_are_the_integration_hooks_run_through_the_launcher(self):
        groups = load("hooks/hooks.json")["hooks"]
        self.assertEqual(set(groups), set(templates.HOOKS))
        for event, template in templates.HOOKS.items():
            (group,) = groups[event]
            expected = {**template, "hooks": [{**h, "command": h["command"].replace("keika hook", HOOK_COMMAND)} for h in template["hooks"]]}
            self.assertEqual(group, expected, event)

    def test_copilot_reads_its_own_hooks_file_from_its_namespace(self):
        """Agent Plugins 1.0 has no hooks; Copilot reads them from `com.github.copilot/hooks/hooks.json`, in the shape of its
        `.github/hooks/*.json`, with the plugin's directory as `${PLUGIN_ROOT}` (docs.github.com, plugin reference, read 2026-11-30)."""
        doc = load("com.github.copilot/hooks/hooks.json")
        plugin_command = 'python3 "${PLUGIN_ROOT}/scripts/keika" hook --host copilot'
        self.assertEqual(doc, json.loads(json.dumps(templates.COPILOT_HOOKS).replace("keika hook --host copilot", plugin_command.replace('"', '\\"'))))

    def test_antigravity_reads_a_root_hooks_file_of_its_own_shape(self):
        """Named groups of events: PreToolUse and PostToolUse wrap handlers in matcher groups, the others take them flat; the
        commands are relative, since a plugin's hooks run in the plugin's directory (antigravity.google/docs, read 2026-11-30).
        The Agent Plugins 1.1 draft reserves the same path for a file of another shape; Antigravity reads this one as its own
        because `.antigravity-plugin/plugin.json` takes precedence over the root manifest."""
        doc = load("hooks.json")
        self.assertEqual(set(doc), {"keika"})
        group = doc["keika"]
        self.assertEqual(set(group), {"PostToolUse", "PreInvocation", "Stop"})
        command = "python3 ./scripts/keika hook --host antigravity"
        (post,) = group["PostToolUse"]
        self.assertEqual(post["matcher"], "write_to_file|replace_file_content|multi_replace_file_content")  # its editing tools
        self.assertEqual(post["hooks"], [{"type": "command", "command": command, "timeout": 60}])
        self.assertEqual(group["PreInvocation"], [{"type": "command", "command": command, "timeout": 20}])  # carries what PostToolUse cannot
        self.assertEqual(group["Stop"], [{"type": "command", "command": command, "timeout": 120}])
        self.assertNotIn("PLUGIN_ROOT", json.dumps(doc))  # older CLIs do not set it, and the directory is the plugin's anyway


class LauncherTest(unittest.TestCase):
    """`scripts/keika` is `keika` from this checkout, wherever it is run from and whatever else is installed."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        self.env["KEIKA_CACHE_DIR"] = str(self.tmp / "cache")

    def run_python(self, *args, stdin=None):
        return subprocess.run([sys.executable, *args], cwd=self.tmp, input=stdin, capture_output=True, text=True, timeout=120, env=self.env)

    def test_it_runs_this_checkouts_keika_from_any_directory(self):
        res = self.run_python(str(LAUNCHER), "--version")
        self.assertEqual((res.returncode, res.stdout.strip(), res.stderr), (0, f"keika {__version__}", ""))
        probe = (
            "import runpy, sys\n"
            "sys.argv = ['keika', '--version']\n"
            "try:\n"
            f"    runpy.run_path({str(LAUNCHER)!r}, run_name='__main__')\n"
            "except SystemExit:\n"
            "    pass\n"
            "import keika\n"
            "print(keika.__file__)\n"
        )
        res = self.run_python("-c", probe)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(Path(res.stdout.strip().splitlines()[-1]).resolve(), (ROOT / "keika" / "__init__.py").resolve())

    def test_the_hook_and_the_server_answer_through_it(self):
        event = {"hook_event_name": "Stop", "session_id": "plugin-test", "cwd": str(self.tmp)}  # a directory without git: nothing to say
        res = self.run_python(str(LAUNCHER), "hook", stdin=json.dumps(event))
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "keika_repos", "arguments": {}}},
        ]
        res = self.run_python(str(LAUNCHER), "mcp", "--root", str(ROOT), stdin="".join(json.dumps(m) + "\n" for m in messages))
        self.assertEqual(res.returncode, 0, res.stderr)
        replies = [json.loads(line) for line in res.stdout.splitlines() if line.strip()]
        self.assertEqual([r["id"] for r in replies], [1, 2])
        self.assertEqual(replies[1]["result"]["structuredContent"]["repos"][0]["root"], str(ROOT))

    def test_it_is_executable_in_git_for_the_host_that_runs_it_directly(self):
        try:
            res = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", "scripts/keika"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git is not available")
        if res.returncode != 0 or not res.stdout.strip():
            self.skipTest("not a checkout")
        self.assertTrue(res.stdout.startswith("100755 "), res.stdout)
        self.assertTrue(LAUNCHER.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3\n"))


if __name__ == "__main__":
    unittest.main()
