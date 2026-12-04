"""The command keika-meter adds to `keika`, through its entry point in the `keika.commands` group of pyproject.toml:
`keika` calls the function with its subparsers action, and the function adds the command of the entry point's name."""

from __future__ import annotations

import argparse
import json
import sys

from pathlib import Path

from keika import cli

from . import budget, store, usage


def _cmd_usage(args: argparse.Namespace) -> int:
    op = args.op or "report"
    fmt = getattr(args, "format", "md")
    if op == "on":
        store.switch(True)
        sys.stdout.write(usage.status_text(usage.status()) + "\nHook events are now recorded. Import host-reported OTLP JSON with `keika usage import FILE`.\nNo telemetry receiver or model gateway is started; unreported calls remain unknown.\n")
    elif op == "import":
        try:
            given = json.loads(Path(args.file).read_text(encoding="utf-8"))
            if not isinstance(given, dict):
                raise ValueError("the export must be a JSON object")
            count = usage.take(given)
        except (OSError, ValueError) as exc:
            print(f"keika: {exc}", file=sys.stderr)
            return 2
        print(json.dumps({"recorded": count, "recording": store.recording()}))
    elif op == "off":
        store.switch(False)
        sys.stdout.write(usage.status_text(usage.status()))
    elif op == "status":
        doc = usage.status()
        sys.stdout.write(json.dumps(doc, indent=2) + "\n" if fmt == "json" else usage.status_text(doc))
    elif op == "budget":
        project = str(cli.root_of(args.project)) if args.project else None
        try:
            if args.budget_op == "set":
                budget.set_limits(budget.dollars(args.day) if args.day is not None else None, budget.dollars(args.change) if args.change is not None else None, project)
            elif args.budget_op == "off":
                budget.turn_off(tuple(rule for rule in budget.RULES if getattr(args, rule)) or budget.RULES, project)
        except budget.BudgetError as refused:
            print(f"keika: {refused}", file=sys.stderr)
            return 2
        doc = budget.reading(project)
        sys.stdout.write(json.dumps(doc, indent=2) + "\n" if fmt == "json" else budget.text(doc))
    elif op == "today":
        project = str(cli.root_of(args.project)) if args.project else None
        doc = usage.today(project, store.places(project) if project else None)
        sys.stdout.write(json.dumps(doc, indent=2) + "\n" if fmt == "json" else usage.today_text(doc))
    else:
        project = str(cli.root_of(args.project)) if args.project else None
        try:
            since, until = (None if given is None else store.moment(given) for given in (args.since, args.until))
        except ValueError as refused:
            print(f"keika: {refused}", file=sys.stderr)
            return 2
        by = args.by or ("change" if args.change or args.session else "model" if project else "project")
        days = args.days if args.days is not None else None if by == "change" else 7  # a change's cost is all its runs
        doc = usage.worded(store.summary(days, by, project, among=store.places(project) if project else None, change=args.change, session=args.session, since=since, until=until))
        sys.stdout.write(json.dumps(doc, indent=2) + "\n" if fmt == "json" else usage.markdown(doc))
    return 0


def register_usage(sub: argparse._SubParsersAction) -> None:
    """`keika usage`."""
    p = sub.add_parser("usage", help="what each project, change, agent and model spent: model calls, tokens, time and, where one was said, cost, as the agents report them in OpenTelemetry JSON exports, with the edits and ended turns the hooks heard; `--by change` is each change with its runs, a run being the calls of one session on one change; off until `keika usage on`, which also prints the lines each agent needs; counts only, never a prompt, an output or a tool's arguments")
    p.add_argument("--days", type=cli.positive, default=None, metavar="N", help="how far back (default 7; by change, everything recorded, since what a change cost is all its runs)")
    p.add_argument("--by", choices=store.BY, help="group by project, agent, model, day or change (default: project; model when --project is given; change when --change or --session is)")
    p.add_argument("--project", metavar="PATH", help="one project's usage: its directory. Every checkout of its repository counts as the project")
    p.add_argument("--change", metavar="ID", help="the calls that worked on one change, by its id in the project's list of changes: `branch/NAME`")
    p.add_argument("--session", metavar="ID", help="the calls of one session")
    p.add_argument("--since", metavar="WHEN", help="from this moment and not `--days` back: seconds since 1970, or a time like 2026-12-02T20:15:00Z")
    p.add_argument("--until", metavar="WHEN", help="up to this moment, which is left out: with `--since`, one stretch of a session, a turn for example")
    p.add_argument("--format", choices=("md", "json"), default="md")
    ops = p.add_subparsers(dest="op", metavar="{on,off,status,today,budget,import}")
    on = ops.add_parser("on", help="start recording, and print what each agent needs to report here")
    on.add_argument("--port", type=cli.positive, default=usage.PORT, metavar="N", help=argparse.SUPPRESS)  # accepted for old scripts; no receiver is started
    imported = ops.add_parser("import", help="read a host-reported OpenTelemetry JSON export; recording must be on")
    imported.add_argument("file", metavar="FILE")
    ops.add_parser("off", help="stop recording; what was recorded stays until its file is deleted")
    status = ops.add_parser("status", help="whether usage is recorded, since when, where, and how much is there")
    status.add_argument("--format", choices=("md", "json"), default=argparse.SUPPRESS)
    today = ops.add_parser("today", help="what was spent today on this machine, since midnight in its own time, and this project's share with --project: the reading a title bar shows, with the moment of the last call it counts")
    today.add_argument("--project", metavar="PATH", default=argparse.SUPPRESS, help="the project whose share to say")
    today.add_argument("--format", choices=("md", "json"), default=argparse.SUPPRESS)
    held = ops.add_parser("budget", help="reported-usage limits (advisory without an external enforcing adapter): a day's on this machine (the figure on the title bar) and a change's (the figure on its row), for every project or one; with nothing after it, where each limit stands. A model served on this machine costs nothing and is never held; a model with no declared price is held while a limit applies")
    held.add_argument("--project", metavar="PATH", default=argparse.SUPPRESS, help="the project whose limits to show beside the machine's")
    held.add_argument("--format", choices=("md", "json"), default=argparse.SUPPRESS)
    held.set_defaults(budget_op=None)
    limits = held.add_subparsers(dest="budget_op", metavar="{set,off}")
    given = limits.add_parser("set", help="set a day's limit, a change's, or both: for every project, or with --project for one")
    given.add_argument("--day", metavar="DOLLARS", help="what may be spent in a day, since midnight in this machine's own time")
    given.add_argument("--change", metavar="DOLLARS", help="what one change may cost, all its runs")
    given.add_argument("--project", metavar="PATH", default=argparse.SUPPRESS, help="for this project alone, beside the machine's")
    gone = limits.add_parser("off", help="turn limits off: --day, --change, or both when neither is named")
    gone.add_argument("--day", action="store_true", help="the day's limit")
    gone.add_argument("--change", action="store_true", help="the change's limit")
    gone.add_argument("--project", metavar="PATH", default=argparse.SUPPRESS, help="this project's, not the machine's")
    p.set_defaults(func=_cmd_usage)
