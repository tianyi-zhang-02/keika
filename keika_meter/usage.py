"""`keika usage`: what each project, change, agent and model spent, from what the agents report and what the hooks hear.

Off until `keika usage on`. Then two things write to the store (`store.py`): the hooks, through keika's `keika.hooks`
entry point (`heard`), which say which project a session works in, which files an edit touched and when a turn
ended; and OpenTelemetry logs, read by `otlp.py`, which carry the model calls, their tokens and, where the agent
estimates one, their cost. Those come through the model door: its own calls, and what Claude Code and Codex post to
it at `/v1/logs`, handed to `take` in the door's own process (the entry point `usage` of `keika.door.reports`), so
they are recorded whether or not a Keika window is open. `keika app` also takes them at `/v1/logs`, through this
package's panel (`panel_usage.py`), for a reporter pointed at it. `keika usage on` prints the lines each agent needs to send its telemetry here; nothing of another
program's configuration is written."""

from __future__ import annotations

import json
import time
import urllib.request
from contextlib import closing

from . import budget, otlp, store

HOST = "127.0.0.1"
PORT = 8766  # the port the model door listens on unless told otherwise, where agents send their telemetry: kept here because this package imports nothing of the door
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # this machine: never through a proxy


def heard(event: dict) -> None:
    """The listener keika's hook calls with each event: the session's project, an edit's files, a turn's end."""
    if not store.recording():
        return
    agent, session, root, at = event.get("host"), event.get("session"), event.get("root"), event.get("at")
    if not isinstance(agent, str) or not isinstance(at, (int, float)):
        return
    base = {"at": at, "source": "hook", "agent": agent, "session": session, "project": root}
    rows = []
    if event.get("kind") == "edit":
        rows = [{**base, "kind": "edit", "path": path} for path in event.get("files") or [] if isinstance(path, str)]
    elif event.get("kind") == "stop":
        rows = [{**base, "kind": "stop"}]
    if rows:
        store.record(rows)
    elif session and root:
        place(agent, session, root, at)


def take(doc: dict) -> int:
    """The receiver the model door hands each report to in its own process, through the entry point `usage` of the
    group `keika.door.reports`: one OpenTelemetry logs export, read and kept like one posted to `/v1/logs`, while
    usage is recorded. How many events were kept; a report the store already holds is kept once. A store that cannot
    be written raises, so that the door keeps the report and sends it again."""
    found, _ = otlp.events(doc, time.time())
    return store.record(found)


def place(agent: str, session: str, project: str, at: float) -> None:
    """Note where a session works, without an event to record."""
    with closing(store.connect()) as db, db:
        db.execute(
            "INSERT INTO session (agent, session, project, first, last) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (agent, session) DO UPDATE SET project = excluded.project, first = MIN(first, excluded.first), last = MAX(last, excluded.last)",
            (agent, session, project, at, at),
        )


def door_answers(port: int = PORT) -> bool:
    """Whether the model door answers at this port now: asked over HTTP on this machine, as anyone may ask it; this
    package imports nothing of the door."""
    request = urllib.request.Request(f"http://{HOST}:{port}/keika/door")
    try:
        with _DIRECT.open(request, timeout=1) as answer:
            return json.loads(answer.read()).get("kind") == "door"
    except (OSError, ValueError, AttributeError):
        return False


def setup(port: int = PORT, answers: bool | None = None) -> str:
    """What each agent needs to report its own calls here, to paste by hand: its OpenTelemetry pointed at the model
    door, which hands what it takes to this package in its own process. `answers` is whether the door answers now
    (asked when not given)."""
    base = f"http://{HOST}:{port}"
    answers = door_answers(port) if answers is None else answers
    now = (
        f"  The door answers at {base} now." if answers else
        f"  Nothing answers at {base} now: `keika models door start` opens the door, `keika models door keep` has the system\n"
        "  start it at login and again if it fails."
    )
    return (
        "Keika records counts, never content: the agent, the model, the tokens, the cost where the agent estimates one, the tools that ran,\n"
        "the files an edit touched. No prompt, no output, no tool arguments, no account.\n\n"
        "Two sources, each set up once:\n\n"
        "- The hooks say which project a session works in. They come with the plugin, or with\n"
        "  `keika integration install --agent claude-hooks` (or `codex-hooks`, `copilot-hooks`, `cursor-hooks`, `kiro-hooks`).\n"
        f"- The agents report their own calls over OpenTelemetry to the model door, at {base}, which hands them to this\n"
        "  package in its own process: they are recorded whether or not a Keika window is open, while the door runs.\n"
        f"{now}\n"
        "  While it does not run, what an agent exports is refused; the agent tries again for a short while, then drops it.\n\n"
        '  Claude Code, in `~/.claude/settings.json`, under `"env"`:\n'
        '    "CLAUDE_CODE_ENABLE_TELEMETRY": "1",\n'
        '    "OTEL_LOGS_EXPORTER": "otlp",\n'
        '    "OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",\n'
        f'    "OTEL_EXPORTER_OTLP_ENDPOINT": "{base}"\n\n'
        "  Codex, in `~/.codex/config.toml`:\n"
        "    [otel]\n"
        f'    exporter = {{ otlp-http = {{ endpoint = "{base}/v1/logs", protocol = "json" }} }}\n\n'
        "  The model door's own calls are recorded by themselves, as they end. A call is joined to the change it worked on\n"
        "  when it says so: its caller is given the address\n"
        "    keika models door address --project PATH --change branch/NAME --session ID\n"
        "  prints, or sets the headers Keika-Project, Keika-Change and Keika-Session. A call that says nothing is counted\n"
        "  as such, and never guessed.\n\n"
        "  Anything else that reports model calls by OpenTelemetry's conventions for generative AI: its logs, as JSON, to\n"
        f"    {base}/v1/logs\n"
    )


def status() -> dict:
    """Whether usage is recorded, since when, where, and how much is there."""
    doc = {"kind": "usage-status", "recording": store.recording(), "since": store.settings().get("usage_since"), "database": str(store.database()), "bytes": 0, "events": 0, "first": None, "last": None}
    path = store.database()
    if path.is_file():
        doc["bytes"] = path.stat().st_size
        with closing(store.connect()) as db:
            count, first, last = db.execute("SELECT COUNT(*), MIN(at), MAX(at) FROM event").fetchone()
        doc.update(events=count, first=_stamp(first), last=_stamp(last))
    return doc


def _stamp(at: float | None) -> str | None:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at)) if at is not None else None


def status_text(doc: dict) -> str:
    state = f"Recording is on, since {doc['since']}." if doc["recording"] else "Recording is off; `keika usage on` starts it."
    if not doc["events"]:
        return f"{state} Nothing has been recorded.\n"
    return f"{state} {doc['events']:,} events from {doc['first']} to {doc['last']}, in {doc['database']} ({doc['bytes'] / 1024:,.0f} KB). Delete that file to forget them.\n"


def called(row: dict) -> str:
    """A row's calls as a table's cell: those answered, then those that failed and those the model door held."""
    besides = [f"{number(row[name])} {word}" for name, word in (("errors", "failed"), ("held", "held")) if row.get(name)]
    return f"{number(row['calls'])}" + (f" ({', '.join(besides)})" if besides else "")


def number(value: object) -> str:
    return f"{value:,}" if isinstance(value, int) and not isinstance(value, bool) else "-"


def count(n: int, one: str) -> str:
    return f"{n:,} {one}{'' if n == 1 else 's'}"


def money(value: object) -> str:
    """A sum of dollars: two decimals, and as many as it takes for a sum under a cent, since a call to a small model
    costs a fraction of one and `$0.00` would read as nothing."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "-"
    if value == 0:
        return "$0"
    if value < 0.000001:
        return "under $0.000001"
    return f"${value:,.2f}" if value >= 0.01 else "$" + f"{value:.6f}".rstrip("0")


def cost(row: dict) -> str:
    """What a row cost, as one cell: the dollars that were said, `nothing` when every cost in it is a model served
    on this machine, `-` when no cost was said; and how many of its calls nothing said a cost for."""
    said, without = row.get("cost_usd"), row.get("unpriced") or 0
    if said is None:
        return "-"
    known = "nothing" if said == 0 and row.get("cost_basis") == ["local"] else money(said)
    return f"{known} + {count(without, 'call')} unpriced" if without else known


def spent(ms: object) -> str:
    """The models' own time: the sum of each call's, as it was reported."""
    if not isinstance(ms, (int, float)) or isinstance(ms, bool):
        return "-"
    if ms < 1000:
        return f"{ms:,.0f} ms"
    if ms < 60_000:
        return f"{ms / 1000:.1f} s"
    minutes, seconds = divmod(round(ms / 1000), 60)
    return f"{minutes:,} min {seconds} s"


def asked_otherwise(entry: dict) -> list[str]:
    """The models a model's calls asked for, where they differ from the one that answered: what a pin, a default or a
    source's own name put between them. Calls that did not say what they asked for name none here."""
    answered = entry.get("model", entry.get("key"))
    return [a["model"] for a in entry.get("asked_for") or [] if a["model"] and a["model"] != answered]


def model_words(entry: dict, mark: str = "") -> str:
    """A model as a table shows it: the one that answered and, only where they differ, the ones asked for:
    *qwen3.5-9b-mlx-4bit (asked for default)*. `mark` is put around each name (a backtick in markdown)."""
    answered = entry.get("model", entry.get("key"))
    named = f"{mark}{answered}{mark}" if answered else "-"
    other = asked_otherwise(entry)
    return f"{named} (asked for {', '.join(f'{mark}{name}{mark}' for name in other)})" if other else named


def label(by: str, key: object) -> str:
    """A row's name: the agent's title, the project's directory, the model, the day; `-` where none is known."""
    if key is None:
        return "not known" if by == "project" else "-"
    return store.TITLES.get(key, key) if by == "agent" else str(key)


def today(project: str | None = None, among: list[str] | None = None, now: float | None = None) -> dict:
    """What was spent today on this machine, as a reading a title bar shows: since midnight in this machine's own
    time, every project together (`all`, the calls that named no project among them), and the share of `project`
    (`mine`) when one is given. `text` is the reading in a few words (the tokens in and out, and the cost), `title` the hover, `updated` the moment of the
    last call counted and `age_seconds` how long ago that was when the reading was `asked`. `text` is None while
    nothing is recorded, with `why`. The same sums as `keika usage`, so a figure here is the one there. `budget` is
    the machine's day limit and where it stands (`budget.day`), None without one: when it is near or reached, `text`
    says the cost against it in place of the tokens."""
    now = time.time() if now is None else now
    since = store.midnight(now)
    every = store.summary(None, "project", None, now, since=since)
    mine = store.summary(None, "project", project, now, among=among, since=since) if project is not None else None
    whole = worded({"rows": [], "total": every["total"]})["total"] if every["total"] else None
    part = worded({"rows": [], "total": mine["total"]})["total"] if mine and mine["total"] else None
    doc = {
        "kind": "usage-reading", "reading": "today", "recording": every["recording"], "since": every["since"],
        "from": store.stamp(since), "asked": store.stamp(now), "project": project, "among": mine["among"] if mine else None,
        "all": whole, "mine": part, "text": None, "title": None, "why": None, "updated": None, "age_seconds": None,
        "budget": budget.day(now),
    }
    calls = (whole["calls"] + whole["errors"]) if whole else 0
    if not every["recording"] and not calls:
        doc["why"] = "usage is not recorded: `keika usage on` starts it"
        return doc
    started = time.strftime("%H:%M", time.localtime(since))
    if not calls:
        doc.update(text="today: no model call", title=f"keika usage: no model call reported on this machine since {started}, its own time")
        return doc
    said = whole["text"]["cost"]
    spent = ("cost " + said if said.startswith("nothing") else said) if whole["cost_usd"] is not None else "no cost said"
    doc["text"] = f"today: {short(whole['tokens_in'] + whole['tokens_out'])} tokens, {spent}"
    share = f"; this project: {part['text']['cost']} in {count(part['calls'], 'call')}" if part is not None else ""
    doc["title"] = (
        f"keika usage: since {started}, this machine's own time, every project: {count(whole['calls'], 'call')}, {number(whole['tokens_in'])} tokens in, "
        f"{number(whole['tokens_out'])} out, {whole['text']['time']} of the models' time, {whole['text']['cost']}{share}; the last call {whole['updated']}"
    )
    doc["updated"] = whole["updated"]
    doc["age_seconds"] = max(0, int(now - whole["last"])) if whole["last"] else None
    limit = doc["budget"]
    if limit is not None:  # the day's limit beside the cost: in the words when it is near or reached, in the hover always
        if limit["state"] != "under":
            doc["text"] = f"today: {budget.money(limit['spent'])} of {budget.money(limit['limit'])} a day" + (", calls held" if limit["state"] == "over" else f" ({limit['share']:.0%})")
        held = f"; {count(limit['held'], 'call')} held by the budget" if limit["held"] else ""
        doc["title"] += f"; budget: {budget.money(limit['limit'])} a day on this machine, {budget.money(limit['spent'])} spent ({limit['state']}){held}"
    return doc


def short(n: int) -> str:
    """A count as a few characters on a bar: 917, 2.8k, 18k, 1.2M."""
    if n < 1000:
        return f"{n:,}"
    if n < 9_950:
        return f"{n / 1000:.1f}k"
    if n < 999_500:
        return f"{round(n / 1000):,}k"
    return f"{n / 1_000_000:.1f}M"


def today_text(doc: dict) -> str:
    """`keika usage today`: the reading, then what it is made of."""
    if doc["text"] is None:
        return f"Nothing to read: {doc['why']}.\n"
    lines = [f"{doc['text'][0].upper()}{doc['text'][1:]}.", "", f"{doc['title']}.", ""]
    if doc["updated"]:
        lines.append(f"As of {doc['asked']}; the last call counted was {doc['age_seconds']:,} s before.")
    return "\n".join(lines).rstrip("\n") + "\n"


def worded(doc: dict) -> dict:
    """The answer with each figure's cost and time also in words, as `text.cost` and `text.time`, and a model's
    names as `text.model`: the words the tables of `keika usage` print. Whatever shows a figure shows these, so a
    cost reads the same on every surface."""

    def word(row: dict | None) -> None:
        if row is not None:
            row["text"] = {"cost": cost(row), "time": spent(row.get("duration_ms"))}
            if "asked_for" in row:  # a model: the one that answered, and the ones asked for where they differ
                row["text"]["model"] = model_words(row)

    for row in [*doc["rows"], *(doc.get("changes") or [])]:
        word(row)
        for run in row.get("runs") or []:
            word(run)
            for model in run["models"]:
                word(model)
    word(doc["total"])
    word(doc.get("unattributed"))
    return doc


def _stretch(doc: dict) -> str:
    if doc.get("from") or doc.get("until"):
        return " ".join(part for part in (f"from {doc['from']}" if doc.get("from") else "", f"until {doc['until']}" if doc.get("until") else "") if part)
    if doc["days"] is None:
        return "everything recorded"
    return f"the last {doc['days']} days" if doc["days"] != 1 else "the last day"


def _kept(doc: dict) -> str:
    """Which calls an answer is about, when it is not all of them."""
    return "".join(f", {name} `{doc[name]}`" for name in ("change", "session") if doc.get(name))


def _silent(doc: dict) -> list[str]:
    """The line for what named no project, when the answer is one project's: it is in no project's figures."""
    nowhere = doc.get("unattributed") or {}
    if not doc["project"] or not nowhere.get("calls"):
        return []
    return [f"{count(nowhere['calls'], 'call')} on this machine named no project in that time (tokens: {number(nowhere['tokens_in'])} in, {number(nowhere['tokens_out'])} out; last {nowhere['updated']}): {'it is' if nowhere['calls'] == 1 else 'they are'} in no project's figures.", ""]


def changes(doc: dict) -> str:
    """`keika usage --by change`: each change with what it cost, and under it its runs."""
    days = _stretch(doc)
    where = f" in `{doc['project']}`" if doc["project"] else ""
    lines = [f"# Usage by change, {days}{where}{_kept(doc)}", ""]
    total, rows = doc["total"], doc["rows"]
    state = f"Recording since {doc['since']}." if doc["recording"] else "Recording is off; `keika usage on` starts it." if not (total and total["calls"]) else "Recording is off; this is what was recorded while it was on."
    if not rows:
        return "\n".join(lines + [f"{state} No model call was reported in {days}{where}{_kept(doc)}.", "", *_silent(doc)])
    named = [r for r in rows if r["key"] is not None]
    unnamed = sum(r["calls"] + r["errors"] for r in rows if r["key"] is None)
    said = f"{count(sum(len(r['runs']) for r in named), 'run')} on {count(len(named), 'change')}" if named else "No call named a change"
    lines += [f"{state} {said}{'; ' + count(unnamed, 'call') + ' named no change' if unnamed else ''}. As of {doc['asked']}.", ""]
    across = not doc["project"]
    lines += [f"| {'Project | ' if across else ''}Change | Run | Agent | Model | Calls | Tokens in | Tokens out | Cache read | Time | Cost | Updated |", "|---|---|---|---|---|---|---|---|---|---|---|" + ("---|" if across else "")]

    def cells(row: dict) -> str:
        return f"{called(row)} | {number(row['tokens_in'])} | {number(row['tokens_out'])} | {number(row['tokens_cache_read'])} | {spent(row['duration_ms'])} | {cost(row)} | {row['updated']} |"

    for row in rows:
        place = (f"`{row['project']}` | " if row["project"] else "not known | ") if across else ""
        name = f"`{row['key']}`" if row["key"] is not None else "no change named"
        lines.append(f"| {place}{name} | {count(len(row['runs']), 'run')} | | | {cells(row)}")
        for run in row["runs"]:
            models = ", ".join(model_words(m, "`") for m in run["models"])
            lines.append(f"| {'| ' if across else ''}| {'`' + run['session'] + '`' if run['session'] else 'no session named'} | {store.TITLES.get(run['agent'], run['agent'])} | {models} | {cells(run)}")
    if len(rows) > 1:
        lines.append(f"| {'| ' if across else ''}**All** | {count(sum(len(r['runs']) for r in rows), 'run')} | | | {cells(total)}")
    lines += ["", *_silent(doc)]
    lines += ["- A run is the calls of one session on one change. Time is the models' own, call by call; Updated is the moment of the last call counted in the row."]
    lines += [f"- {note}" for note in doc["notes"]]
    return "\n".join(lines) + "\n"


def markdown(doc: dict) -> str:
    if doc["by"] == "change":
        return changes(doc)
    days = _stretch(doc)
    where = f" in `{doc['project']}`" if doc["project"] else ""
    lines = [f"# Usage, {days}{where}{_kept(doc)}", ""]
    total = doc["total"]
    if not doc["recording"] and not (total and total["sessions"]):
        return "\n".join(lines + ["Recording is off, and nothing was recorded. `keika usage on` starts it and says what each agent needs.", ""])
    state = f"Recording since {doc['since']}." if doc["recording"] else "Recording is off; this is what was recorded while it was on."
    if not total or not (total["calls"] or total["edits"] or total["tools"] or total["sessions"]):
        return "\n".join(lines + [f"{state} Nothing was reported in {days}{where}.", ""])
    agents = ", ".join(store.TITLES.get(a, a) for a in doc["agents"])
    spread = "" if doc["project"] else f", in {count(doc['projects'], 'project')}"
    lines += [f"{state} {count(total['sessions'], 'session')} of {agents}{spread}.", ""]
    head = {"project": "Project", "agent": "Agent", "model": "Model", "day": "Day"}[doc["by"]]
    acts = doc["by"] != "model"  # a tool that ran and a file that was edited belong to no model
    lines += [f"| {head} | Calls | Tokens in | Tokens out | Cache read | Cache write | Time | Cost |{' Tools | Edits |' if acts else ''} Sessions | Updated |", "|---|---|---|---|---|---|---|---|---|---|" + ("---|---|" if acts else "")]
    for row in [*doc["rows"], {"key": "**All**", **total}] if len(doc["rows"]) > 1 else doc["rows"]:
        name = row["key"] if row["key"] == "**All**" else model_words(row, "`") if doc["by"] == "model" and row["key"] is not None else f"`{label(doc['by'], row['key'])}`" if doc["by"] == "project" and row["key"] is not None else label(doc["by"], row["key"])
        done = f" {number(row['tools'])} | {number(row['edits'])} |" if acts else ""
        lines.append(
            f"| {name} | {called(row)} | {number(row['tokens_in'])} | {number(row['tokens_out'])} | {number(row['tokens_cache_read'])} | {number(row['tokens_cache_write'])} "
            f"| {spent(row['duration_ms'])} | {cost(row)} |{done} {number(row['sessions'])} | {row['updated'] or '-'} |"
        )
    lines += ["", *_silent(doc)]
    lines += [f"- {note}" for note in doc["notes"]]
    return "\n".join(lines) + "\n"
