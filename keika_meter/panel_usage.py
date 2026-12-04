"""Usage on the page of `keika app`, and the address an agent's telemetry is posted to. A panel: the shell finds it
through the `keika.panels` entry point and knows nothing else of it.

The section is shown only while usage is recorded. `/usage.json` answers either way, for this project unless
`scope=all`; `by=change` is what each change cost, with its runs under it. Two more seams of the shell carry the
same figures: `on_rows(root)` puts each change's cost on its row, in every list of changes, and `per_change` puts
the runs of one change on that change's page. What a change cost is every call recorded for it, not the last days
alone: the row, the change's page and the table of changes on this section read the same rows. The routes take an OpenTelemetry export as JSON: the logs are read into the store while recording is on;
metrics and traces are accepted and not kept, so that an exporter set for every signal has nothing to retry."""

from __future__ import annotations

import gzip
import html
import json
import time
from pathlib import Path
from typing import Mapping

from . import budget, otlp, store, usage

id = "usage"  # noqa: A001 - the panel's name: its anchor on the page and its JSON, /usage.json
title = "Usage"
order = 10
per_change = True  # the page of a change asks `data` with `change=ID` and draws its runs there
DAYS = 7  # how far back the page looks, for what is not one change's
ACCEPTED = (200, "application/json; charset=utf-8", '{"partialSuccess": {}}\n')


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _group(n: object) -> str:
    return f"{n:,}" if isinstance(n, int) else str(n)


def _many(n: int, one: str) -> str:
    return f"{n:,} {one}{'' if n == 1 else 's'}"


def _model(entry: Mapping) -> str:
    """A model in a table: the one that answered, and the ones asked for where they differ (`usage.model_words`)."""
    answered = entry.get("model", entry.get("key"))
    other = usage.asked_otherwise(dict(entry))
    named = f"<code>{_e(answered or '-')}</code>"
    return f'{named} (asked for {", ".join("<code>" + _e(name) + "</code>" for name in other)})' if other else named


def data(root: Path, query: Mapping[str, list[str]]) -> dict:
    """`days=N`, `by=model|agent|day|project|change`, and `scope=all` for every project and not this one alone;
    `change=ID` and `session=ID` for the calls of one change or one session, `since=WHEN` and `until=WHEN` for one
    stretch of time in place of `days`; `reading=today` for what was spent today, as a title bar shows it
    (`usage.today`). Grouped by model, as the page asks, the object also carries `changes`: the
    rows `by=change` gives. Every figure also has its cost and its time in words (`text`).

    What a change cost is all its runs: grouped by change, for one change, and in `changes`, the window is everything
    recorded unless `days` or `since` says otherwise. One change is grouped by change unless `by` says otherwise. The
    page of a change asks with `change` and also `branch`, `worktree` and `sha`: a change that landed is asked about
    as `landed/SHA` and its runs were made on `branch/NAME`, which is what is read when the branch is given."""

    def last(name: str) -> str | None:
        return (query.get(name) or [None])[-1] or None

    if last("reading") is not None:  # what a title bar shows: `reading=today`
        if last("reading") != "today":
            raise ValueError("`reading` is `today`")
        return usage.today(str(root), store.places(str(root)))
    change = last("change")
    if change and change.startswith("landed/") and last("branch"):
        change = f"branch/{last('branch')}"  # its runs are under the branch it was made on
    by = last("by") or ("change" if change else "model")
    if by not in store.BY:
        raise ValueError(f"`by` is one of {', '.join(store.BY)}")
    days = last("days")
    if days is not None and (not days.isdigit() or int(days) < 1):
        raise ValueError("`days` must be a positive integer")
    whole = days is None and last("since") is None  # nothing narrowed the window: a change's figures are all of it
    project = None if last("scope") == "all" else str(root)
    kept = {"among": store.places(project) if project else None, "change": change, "session": last("session"), "since": store.moment(last("since")) if last("since") else None, "until": store.moment(last("until")) if last("until") else None}
    now = time.time()  # one moment for every reading, so that they are of the same calls
    doc = store.summary(None if whole and (by == "change" or change) else int(days or DAYS), by, project, now, **kept)
    if by == "model":
        doc["changes"] = store.summary(None if whole else int(days or DAYS), "change", project, now, **kept)["rows"]
        doc["budget"] = budget.reading(project, now)  # the limits that apply here, and where each stands
    return usage.worded(doc)


def on_rows(root: Path) -> dict:
    """What each change of this project cost, for its row in every list of changes: `{change id: {"text", "title"}}`,
    from the rows `by=change` gives, everything recorded. A change no call named has no figure, which is not a cost
    of nothing; nothing at all while usage is not recorded, as the section is not shown then."""
    if not store.recording():
        return {}
    doc = data(root, {"by": ["change"]})
    return {row["key"]: {"text": figure(row), "title": provenance(row)} for row in doc["rows"] if row["key"] is not None}


def figure(row: Mapping) -> str:
    """A change's cost as a row shows it, in the words `keika usage` prints, with a word that says what it is."""
    if row.get("cost_usd") is None:
        return f"{_many(row['calls'] + row['errors'], 'call')}, no cost said"
    return f"cost {row['text']['cost']}"


def provenance(row: Mapping) -> str:
    """Where a change's figure comes from and how old it is: what the hover of its row says."""
    return f"keika usage: {_many(len(row['runs']), 'run')}, {_many(row['calls'], 'call')}, {row['text']['time']} of the models' time; every call recorded for this change; the last {row['updated']}"


def shown(doc: Mapping) -> bool:
    """On the page only while usage is recorded; on the page of a change only when a call named it."""
    return bool(doc.get("recording")) and (not doc.get("change") or bool(doc.get("rows")))


def section(doc: Mapping) -> str:
    """What this project spent, by model, and what each change cost; for one change, its runs; a reading, as a line."""
    if doc.get("kind") == "usage-reading":
        return f'<p class="detail">{_e(doc.get("text") or doc.get("why") or "")}</p>'
    if doc.get("change") and doc.get("by") == "change":
        return _runs(doc)
    total, days = doc.get("total") or {}, doc["days"]
    stretch, src_stretch = (f"in {days} days", f"the last {days} days") if days else ("since recording began", "everything recorded")
    src = f'<p class="src">keika usage · {src_stretch} · reported by the agents over OpenTelemetry, and heard by the hooks · recording since {_e(doc.get("since") or "?")}</p>'
    if not (total.get("calls") or total.get("edits") or total.get("tools") or total.get("held")):
        return f'<h2>Usage is being recorded; nothing was reported for this {"change" if doc.get("change") else "project"} {stretch}.</h2><p class="cap"><code>keika usage on</code> prints what each agent needs to report here.</p>{_budget(doc)}{src}'
    said = usage.cost(total)  # one way of saying a cost, here and in `keika usage`
    if total.get("cost_usd") is None:
        cost = ""
    elif said == "nothing":
        cost = ', and cost <b class="n">nothing</b>: the model was served on this machine'
    else:
        cost = f', {"estimated at" if total.get("cost_basis") == ["estimated"] else "at"} <b class="n">{_e(said)}</b>'
    headline = (
        f'This {"change" if doc.get("change") else "project"} made <b class="n">{_group(total["calls"])}</b> model {"call" if total["calls"] == 1 else "calls"} {stretch}: '
        f'<b class="n">{_group(total["tokens_in"])}</b> tokens in, <b class="n">{_group(total["tokens_out"])}</b> out, <b class="n">{_group(total["tokens_cache_read"])}</b> read from the cache{cost}.'
    )
    rows = "".join(
        f'<tr><td>{_model(r)}</td><td class="num">{_group(r["calls"])}</td><td class="num">{_group(r["tokens_in"])}</td><td class="num">{_group(r["tokens_out"])}</td>'
        f'<td class="num">{_group(r["tokens_cache_read"])}</td><td class="num">{_e(usage.spent(r["duration_ms"]))}</td><td class="num">{_e(usage.cost(r))}</td></tr>'
        for r in doc["rows"]
    )
    table = f'<div class="scroll"><table><thead><tr><th>Model</th><th class="num">Calls</th><th class="num">Tokens in</th><th class="num">Out</th><th class="num">Cache read</th><th class="num">Time</th><th class="num">Cost</th></tr></thead><tbody>{rows}</tbody></table></div>' if rows else ""
    agents = ", ".join(_e(store.TITLES.get(a, a)) for a in doc.get("agents") or [])
    heard = f'<p class="cap">{_many(total["sessions"], "session")} of {agents} · {_many(total["tools"], "tool run")} · {_many(total["edits"], "edit")} heard · last reported {_e(total.get("updated") or "-")}</p>'
    return f'<h2>{headline}</h2>{table}{heard}{_budget(doc)}{_changes(doc)}{src}'


def _budget(doc: Mapping) -> str:
    """The limits that apply here and where each stands, as `keika usage budget` says them; nothing without one."""
    said = doc.get("budget") or {}
    if not said.get("set"):
        return ""
    marks = {"over": "reached: calls are held", "near": "near"}
    items = " · ".join(f'{_e(item["text"])}{" (" + marks[item["state"]] + ")" if item["state"] in marks else ""}' for item in said.get("readings") or [])
    held = said.get("held_today") or 0
    return (
        f'<p class="cap">Budget: {items or "no limit applies to this project"} · {_many(held, "call")} held today by the model door. '
        f'A model served on this machine costs nothing and is never held; a model with no declared price is held while a limit applies. <code>keika usage budget</code> sets it.</p>'
    )


def _changes(doc: Mapping) -> str:
    """What each change cost: one row a change, from the rows `by=change` gives. Nothing when no call named one."""
    rows = [r for r in doc.get("changes") or [] if r.get("key") is not None]
    if not rows:
        return ""
    body = "".join(
        f'<tr><td><code>{_e(r["key"])}</code></td><td class="num">{_group(len(r["runs"]))}</td><td class="num">{_group(r["calls"])}</td><td class="num">{_group(r["tokens_in"])}</td><td class="num">{_group(r["tokens_out"])}</td>'
        f'<td class="num">{_e(usage.spent(r["duration_ms"]))}</td><td class="num">{_e(usage.cost(r))}</td><td>{_e(r["updated"] or "-")}</td></tr>'
        for r in rows
    )
    unnamed = sum(r["calls"] for r in doc.get("changes") or [] if r.get("key") is None)
    rest = f' {_many(unnamed, "call")} of this project named no change.' if unnamed else ""
    whole = " Each change's figures are every call recorded for it, the same as on its row and its page." if doc.get("days") else ""
    return (
        '<div class="scroll"><table><thead><tr><th>Change</th><th class="num">Runs</th><th class="num">Calls</th><th class="num">Tokens in</th><th class="num">Out</th><th class="num">Time</th><th class="num">Cost</th><th>Updated</th></tr></thead>'
        f'<tbody>{body}</tbody></table></div><p class="cap">A run is the calls of one session on one change, joined by what each call said of itself.{rest}{whole}</p>'
    )


def _runs(doc: Mapping) -> str:
    """One change's runs, for the page of that change: each session with the agent that reported it, the models that
    answered, and the same figures as its row."""
    (row,) = doc["rows"] or [None]  # one change was asked for
    stretch = "every call recorded for it" if doc.get("days") is None and not doc.get("from") else f"the last {doc['days']} days" if not doc.get("from") else f"from {doc['from']}" + (f" until {doc['until']}" if doc.get("until") else "")
    src = f'<p class="src">keika usage --change {_e(doc["change"])} · {_e(stretch)} · reported through the model door, joined by what each call said of itself · as of {_e(doc.get("asked") or "?")}</p>'
    if row is None:
        return f'<h2>No model call named this change.</h2>{src}'
    failed = f', <b class="n">{_group(row["errors"])}</b> failed' if row["errors"] else ""
    failed += f', <b class="n">{_group(row["held"])}</b> held by the model door' if row.get("held") else ""
    head = (
        f'<h2>What this change cost: <b class="n">{_e(row["text"]["cost"])}</b>, in <b class="n">{_group(len(row["runs"]))}</b> {"run" if len(row["runs"]) == 1 else "runs"} '
        f'and <b class="n">{_group(row["calls"])}</b> model {"call" if row["calls"] == 1 else "calls"}{failed}: <b class="n">{_group(row["tokens_in"])}</b> tokens in, '
        f'<b class="n">{_group(row["tokens_out"])}</b> out, <b class="n">{_e(row["text"]["time"])}</b> of the models\' time.</h2>'
    )
    body = "".join(
        f'<tr><td><code>{_e(run["session"] or "no session named")}</code></td><td>{_e(store.TITLES.get(run["agent"], run["agent"]))}</td>'
        f'<td>{", ".join(_model(m) for m in run["models"])}</td><td class="num">{_group(run["calls"])}</td><td class="num">{_group(run["tokens_in"])}</td>'
        f'<td class="num">{_group(run["tokens_out"])}</td><td class="num">{_e(run["text"]["time"])}</td><td class="num">{_e(run["text"]["cost"])}</td><td>{_e(run["updated"] or "-")}</td></tr>'
        for run in row["runs"]
    )
    table = (
        '<div class="scroll"><table><thead><tr><th>Run</th><th>Agent</th><th>Model</th><th class="num">Calls</th><th class="num">Tokens in</th><th class="num">Out</th><th class="num">Time</th><th class="num">Cost</th><th>Updated</th></tr></thead>'
        f'<tbody>{body}</tbody></table></div>'
    )
    return f'{head}{table}<p class="cap">A run is the calls of one session on this change. Time is the models\' own, call by call; Updated is the moment of the last call counted.</p>{src}'


def take_logs(headers: Mapping[str, str], body: bytes) -> tuple[int, str, str]:
    """`POST /v1/logs`: an OpenTelemetry logs export, as JSON, gzip accepted."""
    if "json" not in (headers.get("content-type") or "").lower():
        return 415, "text/plain; charset=utf-8", "keika: send OpenTelemetry as JSON: OTEL_EXPORTER_OTLP_PROTOCOL=http/json, or protocol = \"json\" in Codex's [otel]\n"
    try:
        if "gzip" in (headers.get("content-encoding") or "").lower():
            body = gzip.decompress(body)
        doc = json.loads(body)
    except (OSError, ValueError, EOFError):
        return 400, "text/plain; charset=utf-8", "keika: the export is not JSON\n"
    found, _ = otlp.events(doc, time.time())
    store.record(found)
    return ACCEPTED


def accept(headers: Mapping[str, str], body: bytes) -> tuple[int, str, str]:
    """`POST /v1/metrics` and `/v1/traces`: accepted, not kept."""
    if "json" not in (headers.get("content-type") or "").lower():
        return take_logs(headers, body)  # the same refusal, with the setting that makes it JSON
    return ACCEPTED


routes = {("POST", "/v1/logs"): take_logs, ("POST", "/v1/metrics"): accept, ("POST", "/v1/traces"): accept}
