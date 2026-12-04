"""Meter's reading for the title bar of a Keika window: what this machine spent today, with the age of the figure.

The engine (`keika serve`) finds this function through the entry point `meter` of the group `keika.window.readings`,
calls it off any request and holds what it says for ten seconds. It is `usage.today()` for the whole machine: one
query of the store over today's events, no request sent anywhere."""

from __future__ import annotations

from . import usage

LABEL, TITLE = 60, 300  # what the window shows of a reading at most


def reading(now: float | None = None) -> dict | None:
    """`{"label", "title", "at", "state"}`: today on this machine, every project together, in a few words, and what
    it is made of in the hover. `at` is the moment of the last call counted, which is the figure's age: a figure no
    call has changed for an hour reads as an hour old, and one whose reports stopped arriving shows it. With no call
    today, the moment it was read. `warn` while usage is no longer recorded (the figure is what was recorded before)
    and while the day's budget is near or reached. None while nothing is recorded and nothing was today: nothing to
    say."""
    doc = usage.today(None, None, now)
    if doc["text"] is None:
        return None
    title = doc["title"] if doc["recording"] else f"usage is no longer recorded (`keika usage on` starts it again); {doc['title']}"
    return {
        "label": doc["text"][:LABEL],
        "title": title if len(title) <= TITLE else title[: TITLE - 1] + "…",
        "at": doc["updated"] or doc["asked"],
        "state": "ok" if doc["recording"] and (doc["budget"] or {}).get("state", "under") == "under" else "warn",
    }
