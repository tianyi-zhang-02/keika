"""Where keika-meter keeps its own things: the usage store and its switch. Never inside a repository.
`KEIKA_OBSERVE_HOME` moves it. The directory and the variable keep the names they had before the package was renamed
from keika-observe to keika-meter, so that nobody's record moves."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def home() -> Path:
    given = os.environ.get("KEIKA_OBSERVE_HOME")
    if given:
        return Path(given).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "keika-observe"
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return (Path(local) if local else Path.home() / "AppData" / "Local") / "keika-observe"
    data = os.environ.get("XDG_DATA_HOME")
    return (Path(data).expanduser() if data else Path.home() / ".local" / "share") / "keika-observe"
