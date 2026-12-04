"""Bundled features and optional third-party extensions, also from an uninstalled plugin checkout."""

from importlib import metadata

BUILTINS = {
    "keika.commands": {
        "memory": "keika_memory.commands:register_memory",
        "usage": "keika_meter.commands:register_usage",
        "guard": "keika_guard.commands:register_guard",
    },
    "keika.hooks": {"usage": "keika_meter.usage:heard"},
    "keika.tools": {
        "memory": "keika_memory.tools:tools",
        "guard": "keika_guard.tools:tools",
        "usage": "keika_meter.tools:tools",
    },
}


def entry_points(*, group: str) -> list:
    """Bundled names win over old split-package installations; each listener runs once."""
    bundled = BUILTINS.get(group, {})
    points = [metadata.EntryPoint(name=name, value=value, group=group) for name, value in bundled.items()]
    try:
        points.extend(p for p in metadata.entry_points(group=group) if p.name not in bundled)
    except Exception:  # unreadable optional metadata must not hide bundled features
        pass
    return points
