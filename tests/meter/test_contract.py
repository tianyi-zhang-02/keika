"""What this package promises the rest of Keika: a panel as the shell's contract describes one, a command and a hook
listener declared where keika looks for them, and no import of anything but the standard library and keika.

The contract is `docs/panels.md` of keika-desk. It is repeated here as assertions because this package imports
nothing of the shell, so the shell's own check cannot be called from this suite."""

import ast
import json
import re
import sys
import unittest
from pathlib import Path

from helpers import Store, run  # first: it finds keika, and keeps the suite out of the user's own directories
from keika_meter import commands, panel_usage, usage

HERE = Path(__file__).resolve().parents[2]
ID = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
THE_SHELLS = ("home", "changes", "brief", "landed", "scan", "v1")  # addresses no panel may take


class PanelContractTest(Store):
    def test_the_panel_is_what_the_shell_hosts(self):
        self.assertIsInstance(panel_usage.id, str)
        self.assertRegex(panel_usage.id, ID)
        self.assertNotIn(panel_usage.id, THE_SHELLS)
        self.assertEqual((panel_usage.id, panel_usage.title, panel_usage.order), ("usage", "Usage", 10))  # the shell's documents name these
        for name in ("data", "section", "shown"):
            self.assertTrue(callable(getattr(panel_usage, name)), name)
        self.assertIsInstance(getattr(panel_usage, "style", ""), str)
        self.assertIs(panel_usage.per_change, True)  # the page of a change asks it about that change
        self.assertTrue(callable(panel_usage.on_rows))  # and the rows of changes take a figure from it
        found = panel_usage.on_rows(Path("/w/app"))
        self.assertEqual(json.loads(json.dumps(found)), found)

    def test_its_object_is_json_and_its_section_is_drawn_from_that_object_alone(self):
        doc = panel_usage.data(Path("/w/app"), {})  # an empty query: what the page asks
        self.assertEqual(json.loads(json.dumps(doc)), doc)
        self.assertIsInstance(panel_usage.shown(doc), bool)
        self.assertIsInstance(panel_usage.section(json.loads(json.dumps(doc))), str)  # from the object as the JSON carries it

    def test_its_routes_are_keyed_by_method_and_path_and_answer_a_status_a_type_and_a_text(self):
        self.assertEqual(sorted(panel_usage.routes), [("POST", "/v1/logs"), ("POST", "/v1/metrics"), ("POST", "/v1/traces")])
        for (method, path), handler in panel_usage.routes.items():
            self.assertTrue(callable(handler), path)
            status, kind, text = handler({"content-type": "application/json"}, b"{}")
            self.assertEqual((status, kind, text), (200, "application/json; charset=utf-8", '{"partialSuccess": {}}\n'), path)


class KeptTest(unittest.TestCase):
    """The package was renamed from keika-observe to keika-meter; the record's directory and its variable were not, so
    that nobody's record moves."""

    def test_the_record_stays_where_it_was(self):
        from unittest import mock

        from keika_meter import paths

        kept = {k: v for k, v in __import__("os").environ.items() if k not in ("KEIKA_OBSERVE_HOME", "XDG_DATA_HOME", "LOCALAPPDATA")}
        for platform, expected in (("darwin", "/home/u/Library/Application Support/keika-observe"), ("linux", "/home/u/.local/share/keika-observe"), ("win32", "/home/u/AppData/Local/keika-observe")):
            with mock.patch.dict("os.environ", kept, clear=True), mock.patch.object(paths.sys, "platform", platform), mock.patch.object(paths.Path, "home", return_value=Path("/home/u")):
                self.assertEqual(paths.home(), Path(expected), platform)
        with mock.patch.dict("os.environ", {"KEIKA_OBSERVE_HOME": "/elsewhere", "KEIKA_METER_HOME": "/not-read"}):
            self.assertEqual(paths.home(), Path("/elsewhere"))


class DeclaredTest(unittest.TestCase):
    def test_the_command_the_listener_and_the_panel_are_declared_and_keika_is_the_only_dependency(self):
        from keika.extensions import BUILTINS
        self.assertEqual(BUILTINS["keika.commands"]["usage"], "keika_meter.commands:register_usage")
        self.assertEqual(BUILTINS["keika.hooks"]["usage"], "keika_meter.usage:heard")
        import tomllib
        self.assertEqual(tomllib.loads((HERE / "pyproject.toml").read_text())["project"]["dependencies"], [])
        self.assertTrue(callable(commands.register_usage) and callable(usage.heard))

    def test_the_help_names_the_command(self):
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"\{[a-z,]*\busage\}")  # among keika's commands, after its own
        self.assertRegex(out, r"\n    usage +what each project, change, agent and model\s+spent")
        code, out, _ = run("usage", "--help")
        self.assertEqual(code, 0)
        self.assertIn("{on,off,status,today,budget,import}", out)
        for option in ("--by {project,agent,model,day,change}", "--change ID", "--session ID", "--since WHEN", "--until WHEN"):
            self.assertIn(option, out)
        self.assertNotIn("--port", run("usage", "on", "--help")[1])
        self.assertIn("{set,off}", run("usage", "budget", "--help")[1])
        self.assertIn("--day DOLLARS", run("usage", "budget", "set", "--help")[1])

    def test_nothing_is_imported_but_the_standard_library_keika_and_the_package_itself(self):
        modules = sorted((HERE / "keika_meter").glob("*.py"))
        self.assertEqual([m.name for m in modules], ["__init__.py", "budget.py", "commands.py", "otlp.py", "panel_usage.py", "paths.py", "store.py", "tools.py", "usage.py", "window.py"])
        for module in modules:
            for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [] if node.level else [node.module or ""]  # a relative import is the package's own
                else:
                    continue
                for name in names:
                    top = name.split(".")[0]
                    self.assertTrue(top == "keika" or top in sys.stdlib_module_names, f"{module.name} imports {name}")


if __name__ == "__main__":
    unittest.main()
