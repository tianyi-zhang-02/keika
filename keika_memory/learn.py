"""Learning from an agent's session through the hooks: when an agent stops, or before its host compacts the
conversation, what the session said since the last reading is drawn by the model served on this machine into the list
that waits for the person (`waiting.py`). Nothing is written to memory here.

`heard` is the listener `keika hook` hands each event to (the `keika.hooks` entry point). The hook runs while the agent
waits for its answer, so the listener only decides, in a few file reads, whether there is anything to do: a `stop` or
`compact` event, with a transcript, in a project whose memory is set to use and learn. When there is, it starts this
module as a process of its own, which outlives the hook, and returns. It never prints: what a hook prints is the host's.

The process reads the transcript the host named (Claude Code's or Codex's; any other is left alone), from where the
last reading stopped. At a `stop`, a reading with little new in it is left for the next (`LEAST`); before a compaction,
whatever is new is read, while the transcript is still whole. The agent and the session recorded with each candidate
are the hook's host and the session it named, never what the transcript or the agent says of itself. One process at a
time reads a transcript; another that finds it taken leaves it. Every reading's outcome is one line of `learn.log` in
Memory's directory (when, whose, which project, what came of it: nothing of what was said), which `keika memory
status` and the panel show."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from . import distill, paths, places, store

HEARD = ("stop", "compact")  # the moments a session is read at
FORMS = ("claude", "codex")  # the transcripts read through a hook: any other is left alone
LEAST = 400  # characters said since the last reading before a stop is worth a call to the model
KEEP = 200  # lines of the log kept
_HOST = re.compile(r"^[a-z0-9][a-z0-9._-]{0,59}$")
STARTED: list[subprocess.Popen] = []  # the readings this process started: the hook exits long before they end


def log_file() -> Path:
    return paths.home() / "learn.log"


def _job(event: dict) -> dict | None:
    """What the process is to do for this event, or None when there is nothing: decided from the event, the engine's
    list and the switches alone."""
    if not isinstance(event, dict) or event.get("kind") not in HEARD:
        return None
    transcript = event.get("transcript")
    where = event.get("root") or event.get("cwd")
    if not isinstance(transcript, str) or not transcript.strip() or not isinstance(where, str) or not where:
        return None
    host = event.get("host")
    session = event.get("session")
    place = places.place(where)
    if store.mode(place) != "learn":
        return None
    return {
        "host": host if isinstance(host, str) and _HOST.match(host) else "agent",
        "kind": event["kind"],
        "session": session if isinstance(session, str) and 0 < len(session) <= store.NAME and session.isprintable() else None,
        "transcript": transcript,
        "where": place.checkout,
        "at": event.get("at") if isinstance(event.get("at"), (int, float)) else time.time(),
    }


def heard(event: dict) -> None:
    """The `keika.hooks` listener: start the reading of the session in a process of its own when there is one to do,
    and return at once. Whatever goes wrong here is silent: the hook's answer is the host's."""
    try:
        job = _job(event)
        if job is not None:
            _start(job)
    except Exception:  # noqa: BLE001, S110 - a listener never stands in the hook's way
        pass


def _start(job: dict) -> None:
    """This module, run as a process that outlives the hook, with nothing of its own on the hook's output."""
    options: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True, "cwd": str(Path(job["where"]))}
    if sys.platform == "win32":
        options["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        options["start_new_session"] = True
    STARTED.append(subprocess.Popen([sys.executable, "-m", "keika_memory.learn", json.dumps(job)], **options))  # noqa: S603 - this interpreter, this module


@contextmanager
def _alone(thing: str):
    """Whether this process may read the transcript now: True while no other process reads it."""
    locks = paths.home() / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    file = locks / (hashlib.sha256(thing.encode("utf-8")).hexdigest()[:24] + ".lock")
    handle = open(file, "a+b")  # noqa: SIM115 - held for the reading
    try:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        handle.close()


def note(job: dict, outcome: str, proposed: int = 0, now: float | None = None) -> None:
    """One line of the log: when, whose session, which project, what came of the reading."""
    line = {"at": store.stamp(time.time() if now is None else now), "host": job.get("host"), "kind": job.get("kind"), "session": job.get("session"), "project": job.get("project"), "transcript": Path(str(job.get("transcript") or "")).name, "proposed": proposed, "outcome": outcome}
    file = log_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "a", encoding="utf-8") as out:
        out.write(json.dumps(line, ensure_ascii=False) + "\n")
    lines = file.read_text(encoding="utf-8").splitlines()
    if len(lines) > 2 * KEEP:
        scratch = file.with_name(file.name + ".tmp")
        scratch.write_text("\n".join(lines[-KEEP:]) + "\n", encoding="utf-8")
        os.replace(scratch, file)


def last(project: str | None = None) -> dict | None:
    """The last line of the log, for the project when one is given."""
    try:
        lines = log_file().read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            one = json.loads(line)
        except ValueError:
            continue
        if isinstance(one, dict) and (project is None or one.get("project") == project):
            return one
    return None


def learn(job: dict, door: str | None = None) -> dict:
    """Read the session the job names and put what the model draws from it in the waiting list. What came of it, also
    kept as one line of the log."""
    try:
        place = places.place(job["where"])
    except places.Refused as refused:
        note(job, f"no project: {refused}")
        return {"outcome": "no project"}
    job = {**job, "project": place.project}
    if store.mode(place) != "learn":
        note(job, f"not read: memory is {store.MODES[store.mode(place)]} in this project")
        return {"outcome": "off"}
    thing = str(Path(job["transcript"]).expanduser())
    with _alone(thing) as free:
        if not free:
            note(job, "not read: another reading of this transcript is under way")
            return {"outcome": "busy"}
        try:
            doc = distill.distill(thing, place, door=door, via="hook", agent=job["host"], session=job.get("session"), forms=FORMS, least=LEAST if job["kind"] == "stop" else 0)
        except places.Refused as refused:
            note(job, f"not read: {refused}")
            return {"outcome": str(refused)}
        except Exception as exc:  # noqa: BLE001 - said in the log, since nobody reads this process's output
            note(job, f"failed: {type(exc).__name__}")
            return {"outcome": "failed"}
    if doc.get("nothing"):
        note(job, f"nothing asked: {doc['nothing']}")
        return doc
    note(job, f"lines {doc['span'][0]}-{doc['span'][1]} read; {len(doc['proposed'])} proposed, drafted by {doc['drafted_by']}", len(doc["proposed"]))
    return doc


def main(argv: list[str]) -> int:
    try:
        job = json.loads(argv[0])
        if not isinstance(job, dict):
            return 2
        learn(job)
    except Exception:  # noqa: BLE001 - nobody reads this process's output; the log is where it speaks
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
