"""Where Memory keeps its own things, and where it reads the list of projects.

Its own: the store (`memory.db`: the entries, what replaced what, the audit of every write) and its switch
(`settings.json`), in the person's data directory and never inside a repository. `KEIKA_MEMORY_HOME` moves both.

Read only: the list of projects and the module each belongs to, which the engine writes (`keika projects`) in the
place the desktop app has always used. Memory never writes it. `KEIKA_DESK_HOME` moves it, as it moves the engine's."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _data(name: str) -> Path:
    """The person's data directory for `name`, on this system."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / name
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return (Path(local) if local else Path.home() / "AppData" / "Local") / name
    data = os.environ.get("XDG_DATA_HOME")
    return (Path(data).expanduser() if data else Path.home() / ".local" / "share") / name


def home() -> Path:
    given = os.environ.get("KEIKA_MEMORY_HOME")
    return Path(given).expanduser() if given else _data("keika-memory")


def database() -> Path:
    return home() / "memory.db"


def settings() -> Path:
    return home() / "settings.json"


def projects() -> Path:
    """The engine's list of projects and their modules: read here, never written."""
    given = os.environ.get("KEIKA_DESK_HOME")
    return (Path(given).expanduser() if given else _data("keika-desk")) / "projects.json"
