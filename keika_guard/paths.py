"""Guard's data, retaining the old location unless KEIKA_GUARD_HOME names a new one."""

import os
import sys
from pathlib import Path


def home() -> Path:
    if os.environ.get("KEIKA_GUARD_HOME"):
        return Path(os.environ["KEIKA_GUARD_HOME"]).expanduser()
    if os.environ.get("KEIKA_AGENTS_HOME"):
        return Path(os.environ["KEIKA_AGENTS_HOME"]).expanduser() / "guard"
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))).expanduser()
    return base / "keika-agents/guard"
