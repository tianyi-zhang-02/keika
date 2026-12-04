"""The plugin checkout includes its features without split packages or a running Keika service."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from keika import cli, extensions, mcp
from keika_guard import commands, paths


class BundledTest(unittest.TestCase):
    def test_bundled_commands_survive_unreadable_optional_metadata(self):
        with mock.patch.object(extensions.metadata, "entry_points", side_effect=OSError("unreadable")):
            found = dict(cli.extras())
        self.assertEqual(set(found), {"memory", "usage", "guard"})
        self.assertTrue(all(callable(register) for register in found.values()))

    def test_legacy_split_installation_does_not_run_the_listener_twice(self):
        old = extensions.metadata.EntryPoint(name="usage", value="old:heard", group="keika.hooks")
        with mock.patch.object(extensions.metadata, "entry_points", return_value=[old]):
            points = extensions.entry_points(group="keika.hooks")
        self.assertEqual([(p.name, p.value) for p in points], [("usage", "keika_meter.usage:heard")])

    def test_mcp_advertises_features_and_distinguishes_memory_writes(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(extensions.metadata, "entry_points", return_value=[]):
            server = mcp.Server([Path(temp)])
            tools = server.by_name
        self.assertTrue({"memory_recall", "memory_write", "guard_check", "usage_summary"} <= tools.keys())
        self.assertTrue(tools["memory_recall"].annotations["readOnlyHint"])
        self.assertFalse(tools["memory_write"].annotations["readOnlyHint"])
        self.assertNotIn("agents", cli.commands())
        self.assertNotIn("desk", cli.commands())


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / "guard-home"
        patcher = mock.patch.dict(os.environ, {"KEIKA_GUARD_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_check_inside_outside_network_and_no_file_is_modified(self):
        for call, verdict in [({"kind": "edit", "files": ["code.py"]}, "none"), ({"kind": "edit", "files": ["../elsewhere.py"]}, "hold"), ({"kind": "execute", "commands": ["git push origin main"]}, "hold")]:
            with self.subTest(call=call):
                doc, code = commands.check(self.root, call)
                self.assertEqual(doc["verdict"], verdict)
                self.assertEqual(code, int(verdict != "none"))
                self.assertFalse(doc["enforced"])
        self.assertFalse(self.home.exists())

    def test_malformed_input_is_rejected(self):
        for given in [[], {"files": "../outside"}, {"commands": [False]}, {"kind": []}, {"read": []}, {"read": {"place": False}}]:
            with self.subTest(given=given), self.assertRaises(ValueError):
                commands.check(self.root, given)

    def test_custom_refusal_is_respected(self):
        self.home.mkdir()
        (self.home / "rules.json").write_text(json.dumps({"guard": 1, "rules": [{"id": "no-delete", "sentence": "Deletion is refused.", "when": [{"kinds": ["delete"]}], "then": "refuse"}]}))
        doc, code = commands.check(self.root, {"kind": "delete", "files": ["code.py"]})
        self.assertEqual((doc["verdict"], code), ("refuse", 1))

