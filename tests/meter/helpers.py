import atexit
import contextlib
import io
import os
import shutil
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
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # keika_meter itself, from this checkout

# The command line and the hooks keep what the analyzers read in the user's cache directory; the suite must leave that
# alone, so every test process gets a cache directory of its own, removed when it exits.
_CACHE_DIR = tempfile.mkdtemp(prefix="keika-test-cache-")
os.environ["KEIKA_CACHE_DIR"] = _CACHE_DIR
atexit.register(shutil.rmtree, _CACHE_DIR, ignore_errors=True)

# keika-meter keeps the usage store and its switch in the user's data directory; the suite gets a home of its own,
# and each `Store` test one of its own inside the test.
_HOME = tempfile.mkdtemp(prefix="keika-meter-test-home-")
os.environ["KEIKA_OBSERVE_HOME"] = _HOME
atexit.register(shutil.rmtree, _HOME, ignore_errors=True)


def run(*argv):
    """`keika ARGV` in this process, with this package's command added as an installation adds it: the exit code,
    what was printed, what was said on standard error."""
    from keika import cli  # here, not above: keika is on the path only once this module has run
    from keika_meter import commands

    added = [("usage", commands.register_usage)]  # what this package's `keika.commands` entry point hands to keika
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "extras", return_value=added), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Store(unittest.TestCase):
    """A store of its own per test."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        patcher = mock.patch.dict(os.environ, {"KEIKA_OBSERVE_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)


class Nesting(HTMLParser):
    VOID = frozenset({"meta", "br", "link"})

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
    parser = Nesting()
    parser.feed(text)
    return parser.wrong == [] and parser.stack == []
