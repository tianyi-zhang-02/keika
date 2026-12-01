"""Commands from other packages: an entry point in the `keika.commands` group adds a command to `keika`, and keika's
own commands never pay for the lookup."""

import contextlib
import io
import unittest
from unittest import mock

from keika import cli


class Point:
    """An entry point as `importlib.metadata` hands one out: a name, and `load()` for what it names."""

    def __init__(self, name, loaded=None, error=None):
        self.name = name
        self._loaded = loaded
        self._error = error

    def load(self):
        if self._error:
            raise self._error
        return self._loaded


def register_hello(sub):
    p = sub.add_parser("hello", help="say hello to a name")
    cli.add_root(p, positional=True)
    p.add_argument("--times", type=cli.positive, default=1)
    p.set_defaults(func=lambda args: print(f"hello {cli.root_given(args)}" * args.times) or 7)


def points(*found):
    return mock.patch.object(cli.importlib.metadata, "entry_points", return_value=list(found))


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class ExtrasTest(unittest.TestCase):
    def test_an_entry_point_is_a_command(self):
        with points(Point("hello", register_hello)) as asked:
            self.assertEqual(cli.commands(), (*cli.COMMANDS, "hello"))
            self.assertEqual(run(["hello", "world", "--times", "2"]), (7, "hello worldhello world\n", ""))
            asked.assert_called_with(group="keika.commands")
            code, out, _ = run(["--help"])
            self.assertEqual(code, 0)
            self.assertIn("say hello to a name", out)

    def test_keikas_own_commands_never_ask(self):
        with points(Point("hello", register_hello)) as asked:
            self.assertEqual(run(["hook", "--help"])[0], 0)
            self.assertEqual(run(["scan", "--help"])[0], 0)
            code, _, err = run(["--no-such-option"])  # no command at all: the default, which is keika's own too
            asked.assert_not_called()
        self.assertNotEqual(code, 0)

    def test_its_own_names_win_and_a_name_counts_once(self):
        other = lambda sub: None  # noqa: E731
        with points(Point("scan", other), Point("hello", register_hello), Point("hello", other)):
            self.assertEqual(cli.extras(), [("hello", register_hello)])

    def test_a_package_that_cannot_be_loaded_is_named_and_left_out(self):
        with points(Point("broken", error=ImportError("no module named desk")), Point("hello", register_hello)):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(cli.extras(), [("hello", register_hello)])
        self.assertEqual(err.getvalue(), "keika: the command `broken` could not be loaded (ImportError: no module named desk)\n")
        with mock.patch.object(cli.importlib.metadata, "entry_points", side_effect=OSError("unreadable")):
            self.assertEqual(cli.extras(), [])

    def test_an_unknown_word_is_refused_with_every_command_named(self):
        with points(Point("hello", register_hello)):
            code, _, _ = run(["frobnicate"])
        self.assertEqual(code, f"keika: `frobnicate` is neither a command ({', '.join(cli.COMMANDS)}, hello) nor a directory")
        with points():
            code, _, _ = run(["hello"])
        self.assertEqual(code, f"keika: `hello` is neither a command ({', '.join(cli.COMMANDS)}) nor a directory")

    def test_the_helpers_a_package_uses_keep_their_names(self):
        self.assertIs(cli.add_root, cli._add_root)
        self.assertIs(cli.root_given, cli._root_given)
        self.assertIs(cli.root_of, cli._root)
        self.assertEqual((cli.positive("3"), cli.non_negative("0")), (3, 0))
        self.assertEqual(cli.GROUP, "keika.commands")


if __name__ == "__main__":
    unittest.main()
