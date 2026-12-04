"""A budget: limits in dollars at which the model door holds a call before it is sent on.

The person sets them with `keika usage budget set`: a day's (since midnight in this machine's own time, every project
together: the figure on the title bar) and a change's (everything recorded for one change: the figure on its row),
for the whole machine and for one project. They are kept in Meter's `settings.json`, under `budget`.

The door asks `hold()` before each call, through the entry point `budget` of the group `keika.door.holds`: the door
imports nothing of this package, and Meter answers from its own store at the moment of the call, with the same sums
as `keika usage`. A call is held once what was spent has reached a limit that applies to it. What a call will cost
is known only once it is answered, so the call that crosses a limit is let through and the next one is held; calls
running at the same moment are counted once they end and are reported.

What is never held for its cost: a model served on this machine, which costs nothing. What is held while a limit
applies, because what was spent could not be kept to it: a call to a model with no declared price (what it would
cost is not known); any call while usage is not recorded, or while the door's reports do not reach the record: its
last report could not be written by this package's receiver in the door's process, or, with no such receiver, the
door reports nowhere or its last post did not arrive (what was spent is not known)."""

from __future__ import annotations

import math
import time

from . import store

RULES = ("day", "change")  # what a limit is on: a day of this machine, or one change
RECEIVER = "usage"  # the name this package takes the door's reports by, in the door's process (`keika.door.reports`)
NEAR = 0.8  # the share of a limit at which it is said to be near
HELD = 402  # the door's status for a call held by the budget: payment, which no client retries
NOTES = [
    "A model served on this machine costs nothing, and a dollar budget never holds a call to it.",
    "A call to a model with no declared price is held while a limit applies to it: what it would cost is not known. `keika models price SOURCE/MODEL IN OUT` declares its price.",
    "What was spent is what Meter recorded: the costs said with the calls, the agents' own estimates among them, the same figures as `keika usage` and the title bar. While usage is not recorded, or the door's reports go nowhere or do not arrive, what was spent is not known, and a call a limit applies to is held.",
    "A limit is checked before each call against what was spent before it. What a call costs is known only once it is answered, so the call that crosses a limit is let through and the next is held; calls running at that moment are counted when they end.",
]


class BudgetError(ValueError):
    """What cannot be a limit, in one sentence."""


def dollars(given: str) -> float:
    """A limit as the command line gives it: dollars, zero or more (zero holds every call that costs anything)."""
    try:
        found = float(given.strip().lstrip("$"))
    except ValueError:
        raise BudgetError(f"`{given}` is not a sum of dollars: a limit is a number such as 5 or 0.50") from None
    if not math.isfinite(found) or found < 0:
        raise BudgetError(f"`{given}` is not a sum of dollars: a limit is zero or more")
    return round(found, 6)


def _limit(found: object) -> float | None:
    return float(found) if isinstance(found, (int, float)) and not isinstance(found, bool) and math.isfinite(found) and found >= 0 else None


def limits() -> dict:
    """The limits as they are kept: `{"day", "change", "projects": {directory: {"day", "change"}}}`, None where none
    is set. Whatever else the file holds there is read as nothing."""
    kept = store.settings().get("budget")
    kept = kept if isinstance(kept, dict) else {}
    projects = {}
    for place, its in (kept.get("projects") if isinstance(kept.get("projects"), dict) else {}).items():
        if isinstance(place, str) and isinstance(its, dict):
            found = {rule: _limit(its.get(rule)) for rule in RULES}
            if any(v is not None for v in found.values()):
                projects[place] = found
    return {**{rule: _limit(kept.get(rule)) for rule in RULES}, "projects": projects}


def is_set(found: dict | None = None) -> bool:
    found = limits() if found is None else found
    return any(found[rule] is not None for rule in RULES) or bool(found["projects"])


def _save(found: dict, now: float | None = None) -> dict:
    """Keep the limits in `settings.json`, beside the switch, written whole: the door reads it on every call."""
    doc = store.settings()
    kept = {rule: found[rule] for rule in RULES if found[rule] is not None}
    places = {place: {rule: v for rule, v in its.items() if v is not None} for place, its in found["projects"].items()}
    places = {place: its for place, its in places.items() if its}
    if places:
        kept["projects"] = places
    if kept:
        kept["set"] = store.stamp(time.time() if now is None else now)
        doc["budget"] = kept
    else:
        doc.pop("budget", None)
    store.keep_settings(doc)
    return limits()


def set_limits(day: float | None = None, change: float | None = None, project: str | None = None, now: float | None = None) -> dict:
    """Set a day's limit, a change's, or both, for the machine or for one project; the limits as they now are."""
    if day is None and change is None:
        raise BudgetError("say which limit: --day DOLLARS, --change DOLLARS, or both")
    found = limits()
    place = found if project is None else found["projects"].setdefault(project, {rule: None for rule in RULES})
    for rule, given in (("day", day), ("change", change)):
        if given is not None:
            place[rule] = given
    return _save(found, now)


def turn_off(rules: tuple[str, ...] = RULES, project: str | None = None, now: float | None = None) -> dict:
    """Turn limits off: the ones named, for the machine or for one project; the limits as they now are."""
    found = limits()
    place = found if project is None else found["projects"].get(project)
    for rule in rules if place is not None else ():
        place[rule] = None
    return _save(found, now)


def applying(project: str | None, found: dict | None = None) -> list[tuple[str, float, str | None]]:
    """The limits a call that names `project` is held at: `(rule, dollars, the project they are set for or None for
    the machine's)`. A project's limits apply to the calls that name any checkout of its repository."""
    found = limits() if found is None else found
    held = [(rule, found[rule], None) for rule in RULES if found[rule] is not None]
    if project:
        for place, its in found["projects"].items():
            if project == place or project in store.places(place):
                held += [(rule, its[rule], place) for rule in RULES if its[rule] is not None]
    return held


def _cost(doc: dict) -> float:
    return (doc.get("total") or {}).get("cost_usd") or 0.0


def spent_today(place: str | None, now: float) -> float:
    """What was said spent since midnight: on the whole machine, or in one project."""
    since = store.midnight(now)
    if place is None:
        return _cost(store.summary(None, "project", None, now, since=since))
    return _cost(store.summary(None, "project", place, now, among=store.places(place), since=since))


def spent_on(change: str, project: str | None, now: float) -> float:
    """What one change has cost, everything recorded: the figure on its row. A change is its project's."""
    if project:
        doc = store.summary(None, "change", project, now, among=store.places(project), change=change)
        return sum(r["cost_usd"] or 0.0 for r in doc["rows"] if r["key"] == change)
    doc = store.summary(None, "change", None, now, change=change)
    return sum(r["cost_usd"] or 0.0 for r in doc["rows"] if r["key"] == change and r["project"] is None)


def money(value: float) -> str:
    return f"${value:,.2f}" if value >= 0.01 or value == 0 else "$" + f"{value:.6f}".rstrip("0")


def _held(rule: str, sentence: str) -> dict:
    return {"then": "hold", "rule": rule, "status": HELD, "sentence": sentence}


def hold(call: dict) -> dict | None:
    """What the model door asks before a call is sent on (the entry point `budget` of `keika.door.holds`): None to say
    nothing, or the call held with why. A model served on this machine is never held; a limit applies to a call by
    its project, and a change's limit to a call that names a change."""
    if call.get("here"):  # served on this machine: it costs nothing
        return None
    project, change = call.get("project"), call.get("change")
    checks = [(rule, limit, place) for rule, limit, place in applying(project) if rule == "day" or change]
    if not checks:
        return None
    if not store.recording():
        return _held("unrecorded", "a budget is set and usage is not recorded, so what was spent is not known: `keika usage on` records it, `keika usage budget off` lifts the budget")
    reporting = call.get("reporting") if isinstance(call.get("reporting"), dict) else {}
    receivers = reporting.get("receivers") if isinstance(reporting.get("receivers"), dict) else {}
    if RECEIVER in receivers:  # this package takes the door's reports in the door's own process: they land as calls end
        if receivers[RECEIVER] is False:
            return _held("unreported", "a budget is set and the door's last report could not be written to the record, so what was spent is not known: it is kept and sent again; `keika usage status` says where the record is")
    elif not reporting.get("to"):
        return _held("unreported", "a budget is set and the door reports its calls nowhere, so what they cost is not counted: start the door with `--report-to` the address of `keika app`")
    elif reporting.get("arriving") is False:
        return _held("unreported", f"a budget is set and the door's last report did not arrive at {reporting['to']}, so what was spent is not known: start `keika app` there, or lift the budget with `keika usage budget off`")
    if call.get("price") is None:
        named = f"{call.get('provider')}/{call.get('model')}"
        return _held("unpriced", f"a budget is set and no price is declared for `{named}`, so what this call would cost is not known: `keika models price {named} IN OUT` declares it")
    now = time.time()
    for rule, limit, place in checks:
        if rule == "day":
            spent = spent_today(place, now)
            where = f"in {place}" if place else "on this machine"
            if spent >= limit:
                return _held("project-day" if place else "day", f"the limit of {money(limit)} a day {where} is reached: {money(spent)} spent since midnight. `keika usage budget` shows it")
        else:
            spent = spent_on(change, project, now)
            if spent >= limit:
                return _held("project-change" if place else "change", f"the limit of {money(limit)} a change{' in ' + place if place else ''} is reached: `{change}` has cost {money(spent)}. `keika usage budget` shows it")
    return None


def _state(spent: float, limit: float) -> str:
    return "over" if spent >= limit else "near" if limit and spent >= NEAR * limit else "under"


def _share(spent: float, limit: float) -> float | None:
    return round(spent / limit, 4) if limit else None


def reading(project: str | None = None, now: float | None = None) -> dict:
    """Where each limit stands: the `keika usage budget --format json` object, and what the panel and the title bar
    read. For one project, the machine's limits and that project's; without one, every limit. A change's limit is
    shown with the change that cost most under it."""
    now = time.time() if now is None else now
    found = limits()
    doc = {
        "kind": "usage-budget", "asked": store.stamp(now), "recording": store.recording(), "set": is_set(found), "limits": found, "project": project,
        "from": store.stamp(store.midnight(now)), "unpriced": "hold", "readings": [], "held_today": 0, "notes": list(NOTES),
    }
    if not doc["set"]:
        return doc
    places = [None, *(place for place in found["projects"] if project is None or project == place or project in store.places(place))]
    for place in places:
        its = found if place is None else found["projects"][place]
        for rule in RULES:
            limit = its[rule]
            if limit is None:
                continue
            item = {"rule": rule, "project": place, "limit": limit, "change": None}
            if rule == "day":
                item["spent"] = spent_today(place, now)
                item["text"] = f"{money(item['spent'])} of {money(limit)} today {'in ' + place if place else 'on this machine'}"
            else:
                rows = store.summary(None, "change", place, now, among=store.places(place) if place else None)["rows"]
                rows = [r for r in rows if r["key"] is not None]
                top = max(rows, key=lambda r: r["cost_usd"] or 0.0, default=None)
                item["spent"] = (top["cost_usd"] or 0.0) if top else 0.0
                item["change"] = top["key"] if top else None
                item["text"] = f"{money(item['spent'])} of {money(limit)} a change, on {top['key']}, the most" if top else f"no change has cost anything yet of {money(limit)} a change"
            item["share"], item["state"] = _share(item["spent"], limit), _state(item["spent"], limit)
            doc["readings"].append(item)
    today = store.summary(None, "project", None, now, since=store.midnight(now))
    doc["held_today"] = (today.get("total") or {}).get("held") or 0
    return doc


def day(now: float | None = None) -> dict | None:
    """The machine's day limit as the title bar shows it: `{"limit", "spent", "share", "state", "held"}`, or None
    when no day limit is set for the machine."""
    limit = limits()["day"]
    if limit is None:
        return None
    now = time.time() if now is None else now
    today = store.summary(None, "project", None, now, since=store.midnight(now))
    spent = _cost(today)
    return {"limit": limit, "spent": spent, "share": _share(spent, limit), "state": _state(spent, limit), "held": (today.get("total") or {}).get("held") or 0}


def text(doc: dict) -> str:
    """`keika usage budget`: each limit and where it stands, then what is never held and what always is."""
    lines = [f"# Budget, as of {doc['asked']}", ""]
    if not doc["set"]:
        return "\n".join(lines + ["No budget is set: no call is held for what it costs. `keika usage budget set --day 5` holds calls through the model door once $5 is spent in a day; `--change 1` once a change has cost $1.", ""])
    state = "" if doc["recording"] else "Usage is not recorded, so what was spent is not known: every call a limit applies to is held until `keika usage on`. "
    lines += [f"{state}A call through the model door is held once what was spent reaches a limit that applies to it.", ""]
    lines += ["| Limit | On | Spent | Left | State |", "|---|---|---|---|---|"]
    for item in doc["readings"]:
        on = (f"`{item['project']}`" if item["project"] else "this machine, every project") if item["rule"] == "day" else (f"each change of `{item['project']}`" if item["project"] else "each change")
        spent = f"{money(item['spent'])} since {time.strftime('%H:%M', time.localtime(store.moment(doc['from'])))}" if item["rule"] == "day" else (f"{money(item['spent'])} on `{item['change']}`, the most" if item["change"] else "nothing yet")
        share = f" ({item['share']:.0%})" if item["share"] is not None and item["spent"] else ""
        left = money(max(0.0, item["limit"] - item["spent"]))
        lines.append(f"| {money(item['limit'])} a {item['rule']} | {on} | {spent}{share} | {left} | {item['state']} |")
    held = doc["held_today"]
    lines += ["", f"{held:,} {'call' if held == 1 else 'calls'} held today.", ""]
    lines += [f"- {note}" for note in doc["notes"]]
    return "\n".join(lines) + "\n"
