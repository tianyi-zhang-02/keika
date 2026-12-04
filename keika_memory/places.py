"""Which project a directory is, and which module that project is in.

A project is a checkout, named by its directory. A worktree of a checkout is the same project: an agent at work in a
worktree has its project's memory. The module is read from the engine's list (`keika projects`), which Memory reads
and never writes: moving a project to another module there changes what it shares the next time it is read, and
nothing of its own. A project the engine does not list still has a memory of its own, and shares none but the
person's."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import paths


class Refused(ValueError):
    """Why it cannot be done, in one sentence for the person."""


@dataclass(frozen=True)
class Place:
    project: str  # the project's directory: the checkout the engine lists, else the main checkout
    module: str | None  # the module the engine puts it in, or None
    listed: bool  # whether the engine lists it
    checkout: str  # the checkout the path was in, a worktree perhaps: where the files an entry rests on are read

    @property
    def name(self) -> str:
        return Path(self.project).name or self.project


def git(cwd: Path, *args: str) -> str | None:
    """What git printed, or None when it failed or is not there."""
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, capture_output=True, timeout=30, check=False)  # noqa: S603, S607
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def listed(file: Path | None = None) -> dict[str, str | None]:
    """The engine's projects, each with its module or None. No list yet is an empty one."""
    file = paths.projects() if file is None else file
    if not file.exists():
        return {}
    try:
        doc = json.loads(file.read_text(encoding="utf-8"))
        return {str(e["path"]): (e.get("module") or None) for e in doc["projects"]}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise Refused(f"{file} is not a list of projects as `keika projects` writes it") from exc


def modules(file: Path | None = None) -> dict[str, list[str]]:
    """Each module with its projects' directories, in the engine's order."""
    found: dict[str, list[str]] = {}
    for project, module in listed(file).items():
        if module:
            found.setdefault(module, []).append(project)
    return found


def top(path: str | Path) -> Path:
    """The top of the checkout `path` is inside, or the directory itself outside git."""
    given = Path(path).expanduser().resolve()
    if not given.is_dir():
        raise Refused(f"{given} is not a directory")
    said = git(given, "rev-parse", "--show-toplevel")
    return Path(said.strip()).resolve() if said and said.strip() else given


def main_checkout(checkout: Path) -> Path:
    """The main checkout of the repository a worktree belongs to; the checkout itself when it is the main one."""
    said = git(checkout, "worktree", "list", "--porcelain")
    for line in (said or "").splitlines():
        if line.startswith("worktree "):
            return Path(line[len("worktree "):]).resolve()
    return checkout


def place(path: str | Path = ".", file: Path | None = None) -> Place:
    """The project at `path`: the checkout itself when the engine lists it, else its main checkout, with the module the
    engine gives it."""
    projects = listed(file)
    here = top(path)
    main = main_checkout(here)
    for candidate in dict.fromkeys((str(here), str(main))):
        if candidate in projects:
            return Place(candidate, projects[candidate], True, str(here))
    return Place(str(main), None, False, str(here))
