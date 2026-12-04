"""The command keika-memory adds to `keika`, through its entry point in the `keika.commands` group of pyproject.toml:
`keika` calls the function with its subparsers action, and the function adds `keika memory`."""

from __future__ import annotations

import argparse
import json
import sys

from . import distill, imports, places, report, store, waiting

OPS = ("list", "show", "add", "correct", "forget", "waiting", "distill", "confirm", "reject", "import", "projection", "audit", "status", *store.MODES)


def _print(doc: object, fmt: str, text: str) -> None:
    sys.stdout.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n" if fmt == "json" else text)


def _cmd_memory(args: argparse.Namespace) -> int:
    op = args.op or "list"
    fmt = args.format
    try:
        if op == "list":
            place = places.place(args.project)
            doc = report.listing(place, args.level, args.kind, args.replaced)
            _print(doc, fmt, report.listing_text(doc))
        elif op == "show":
            doc = store.entry(args.id)
            _print(doc, fmt, report.entry_text(doc))
        elif op == "add":
            place = places.place(args.project)
            doc = store.add(place, args.level or "project", args.kind, args.text, args.file or ())
            doc = store.entry(doc["id"])
            _print(doc, fmt, report.entry_text(doc) + _after(doc))
        elif op == "correct":
            files = [] if args.no_files else args.file
            doc = store.correct(args.id, args.text, args.kind, files)
            doc = store.entry(doc["id"])
            _print(doc, fmt, report.entry_text(doc) + _after(doc))
        elif op == "waiting":
            doc = report.waiting_list(places.place(args.project))
            _print(doc, fmt, report.waiting_text(doc))
        elif op == "distill":
            if args.chars < 500:
                raise places.Refused("the model is given at least 500 characters at once")
            doc = distill.distill(args.transcript, places.place(args.project), door=args.door, again=args.again, chars=args.chars, timeout=args.timeout)
            _print(doc, fmt, report.distilled_text(doc))
        elif op == "confirm":
            doc = waiting.confirm(args.id, args.text, args.kind, args.level)
            _print(doc, fmt, report.entry_text(doc) + _after(doc))
        elif op == "import":
            place = places.place(args.project)
            if args.take:
                doc = imports.take(place, [i for given in args.take for i in given.replace(",", " ").split()])
                _print(doc, fmt, report.imported_text(doc))
            else:
                found = imports.offered(place)
                doc = {"kind": "memory-offered", "tool": report.tool(), "project": place.project, "name": place.name, "counts": imports.summary(found), "items": found}
                _print(doc, fmt, report.offered_text(doc))
        elif op == "projection":
            place = places.place(args.project)
            docs = [imports.projection(place, t) for t in ([args.into] if args.into else list(imports.TARGETS))]
            _print({"kind": "memory-projections", "tool": report.tool(), "project": place.project, "previews": docs}, fmt, report.projection_text(docs))
        elif op == "reject":
            doc = waiting.reject(args.id)
            _print(doc, fmt, f"Rejected {doc['id']}: not written, and not proposed again. What it said is not kept.\n")
        elif op == "forget":
            ident = args.id.strip().lower()
            if len(ident) != 8:
                raise places.Refused("forgetting takes an entry's whole id, all 8 characters, as `keika memory list` prints it")
            ids = store.forget(ident)
            said = f"Forgot {ids[-1]}" + (f" and its {len(ids) - 1} earlier version{'s' if len(ids) > 2 else ''} ({', '.join(ids[:-1])})" if len(ids) > 1 else "") + ". The audit keeps that it was forgotten, and nothing of what it said.\n"
            _print({"kind": "memory-forgot", "ids": ids}, fmt, said)
        elif op == "audit":
            place = None if args.everywhere else places.place(args.project)
            rows = store.audit(place, args.limit)
            _print({"kind": "memory-audit", "tool": report.tool(), "project": place.project if place else None, "writes": rows}, fmt, report.audit_text(rows))
        elif op == "status":
            doc = report.status(places.place(args.project))
            _print(doc, fmt, report.status_text(doc))
        else:
            place = places.place(args.project)
            store.switch(place, op)
            doc = report.status(place)
            _print(doc, fmt, report.status_text(doc))
    except places.Refused as refused:
        print(f"keika: {refused}", file=sys.stderr)
        return 2
    return 0


def _after(e: dict) -> str:
    mode = store.mode(e["source"]["project"] or "")
    if mode == "off":
        return "\nKept. Memory is off in this project, so no agent at work here is given it until `keika memory use` or `keika memory learn`.\n"
    if e["state"] == "gone":
        return "\nKept, and not recalled: what it rests on is gone.\n"
    return ""


def _options(p: argparse.ArgumentParser, *names: str, inner: bool = True) -> None:
    """The options several of the operations take. On `keika memory` itself they have defaults; on an operation
    they are only set when given, so that `keika memory --project P list` and `keika memory list --project P` mean
    the same."""
    hide = {"default": argparse.SUPPRESS} if inner else {}
    if "project" in names:
        p.add_argument("--project", metavar="PATH", help="the project: a directory of it, a worktree included (default: the current one)", **(hide or {"default": "."}))
    if "format" in names:
        p.add_argument("--format", choices=("text", "json"), help="json: the same as an object, as a page or a program reads it", **(hide or {"default": "text"}))
    if "level" in names:
        p.add_argument("--level", choices=store.LEVELS, help="project: this project's own; module: its module's, shared by the projects `keika projects` puts in it; person: yours, in every project", **(hide or {"default": None}))
    if "kind" in names:
        p.add_argument("--kind", choices=tuple(store.KINDS), help="; ".join(f"{k}: {v}" for k, v in store.KINDS.items()), **(hide or {"default": None}))
    if "replaced" in names:
        p.add_argument("--replaced", action="store_true", help="also the versions newer entries replaced", **hide)


def _source(p: argparse.ArgumentParser) -> None:
    p.add_argument("--file", action="append", metavar="PATH[:LINES]", help="a file it rests on, in the project's checkout: `path`, `path:12` or `path:10-20`; again for another")


def register_memory(sub: argparse._SubParsersAction) -> None:
    """`keika memory`."""
    p = sub.add_parser("memory", help="what was learned, kept on this machine in three levels: this project's own, its module's (shared by the projects `keika projects` puts in one module) and yours; every entry with its source (who wrote it, the model and session, the commit, the files and lines it rests on), every write in an audit. Off in each project until `keika memory use` or `keika memory learn` there; you read, add, correct and forget entries whatever it is set to")
    _options(p, "project", "format", "level", "kind", "replaced", inner=False)
    ops = p.add_subparsers(dest="op", metavar="{" + ",".join(OPS) + "}")
    lst = ops.add_parser("list", help="the entries this project has, by level, each with its source and whether it still holds (the default)")
    _options(lst, "project", "format", "level", "kind", "replaced")
    show = ops.add_parser("show", help="one entry: what it says, its source, whether it holds, and the versions it replaced")
    show.add_argument("id", help="its id, or the start of it")
    _options(show, "format")
    add = ops.add_parser("add", help="write an entry: this project's own unless --level says otherwise")
    add.add_argument("text", help="what it says, one or a few sentences")
    add.add_argument("--kind", required=True, choices=tuple(store.KINDS), help="; ".join(f"{k}: {v}" for k, v in store.KINDS.items()))
    add.add_argument("--level", choices=store.LEVELS, default=argparse.SUPPRESS, help="project (the default), module or person")
    _options(add, "project", "format")
    _source(add)
    fix = ops.add_parser("correct", help="replace an entry with a new version, which is what is recalled from then on; the old one is kept as replaced. With nothing but the id, the entry is anchored to the code as it is now")
    fix.add_argument("id", help="its id, or the start of it")
    fix.add_argument("text", nargs="?", help="what it says now (default: what it said)")
    fix.add_argument("--kind", choices=tuple(store.KINDS), default=argparse.SUPPRESS, help="its kind now")
    fix.add_argument("--no-files", action="store_true", help="it rests on no file now")
    _options(fix, "format")
    _source(fix)
    forget = ops.add_parser("forget", help="remove an entry and every version of it; the audit keeps that it was forgotten, and nothing of what it said")
    forget.add_argument("id", help="its whole id")
    _options(forget, "format")
    wait = ops.add_parser("waiting", help="what waits for you: what the model served here drew from a transcript, each with where it came from; nothing of it is given to an agent until you confirm it")
    _options(wait, "project", "format")
    dis = ops.add_parser("distill", help="have the model served here (through the door, `keika models use`) read a transcript of an agent's session and propose what is worth remembering; what it proposes waits for you. Reads on from where the last reading of the file stopped")
    dis.add_argument("transcript", help="the transcript file: Claude Code's or Codex's, one JSON object a line, or plain text")
    _options(dis, "project", "format")
    dis.add_argument("--again", action="store_true", help="read from the start, not from where the last reading stopped")
    dis.add_argument("--chars", type=int, default=distill.CHARS, metavar="N", help=f"characters of the transcript the model is given at once, the newest part (default {distill.CHARS})")
    dis.add_argument("--door", metavar="URL", help=f"the door, on this machine (default: KEIKA_DOOR, else {distill.DOOR})")
    dis.add_argument("--timeout", type=float, default=distill.TIMEOUT, metavar="S", help=f"seconds the model is waited for (default {distill.TIMEOUT:.0f})")
    ok = ops.add_parser("confirm", help="write a candidate as an entry: as it is, or as you change it; it carries where it came from")
    ok.add_argument("id", help="its id, or the start of it")
    ok.add_argument("text", nargs="?", help="what it says, as you write it (default: what it said)")
    ok.add_argument("--kind", choices=tuple(store.KINDS), default=argparse.SUPPRESS, help="its kind, as you set it")
    ok.add_argument("--level", choices=store.LEVELS, default=argparse.SUPPRESS, help="whose it is: project, module or person")
    _options(ok, "format")
    no = ops.add_parser("reject", help="leave a candidate out: not written, what it said not kept, and not proposed again")
    no.add_argument("id", help="its id, or the start of it")
    _options(no, "format")
    imp = ops.add_parser("import", help="what Claude Code and Codex keep (their memory of this project and the directories above it, CLAUDE.md, AGENTS.md), read and never written, offered item by item with the file and lines each comes from; none is taken unless you name it")
    imp.add_argument("--take", action="append", metavar="ID", help="take the items named, as new entries; again, or several at once, for more. Merge only: nothing in memory is changed")
    _options(imp, "project", "format")
    pro = ops.add_parser("projection", help="a preview of what this project remembers as a section of CLAUDE.md or AGENTS.md: its own entries and its module's that hold, never yours; nothing is written")
    pro.add_argument("--into", choices=tuple(imports.TARGETS), help="claude: CLAUDE.md; agents: AGENTS.md (default: both)")
    _options(pro, "project", "format")
    aud = ops.add_parser("audit", help="every write, newest first: what was added, corrected, forgotten and switched, by whom and through what")
    _options(aud, "project", "format")
    aud.add_argument("--everywhere", action="store_true", help="the writes of every project, not only those this project has")
    aud.add_argument("--limit", type=int, default=50, metavar="N", help="at most N writes (default 50)")
    status = ops.add_parser("status", help="what memory is set to, which module this project shares, and how much the store holds")
    _options(status, "project", "format")
    for name, title in store.MODES.items():
        said = {"off": "agents are given nothing and write nothing (the start)", "use": "agents read memory and write nothing to it", "learn": "use and learn: agents read memory and write to it"}[name]
        one = ops.add_parser(name, help=f"set memory to {title} in this project: {said}; every other project keeps its own switch")
        _options(one, "project", "format")
    p.set_defaults(func=_cmd_memory, text=None, id=None, file=None, no_files=False, everywhere=False, limit=50, transcript=None, again=False, chars=distill.CHARS, door=None, timeout=distill.TIMEOUT, take=None, into=None)
