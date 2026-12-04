"""Guard without an agent runner: inspect rules, switch them, or judge a proposed call."""

import argparse
import json
import sys
from pathlib import Path

from keika import cli
from keika_memory.places import main_checkout, top
from . import paths, rules


def check(root: Path, given: dict) -> tuple[dict, int]:
    if not isinstance(given, dict):
        raise ValueError("the call must be a JSON object")
    kind = given.get("kind", "")
    if not isinstance(kind, str):
        raise ValueError("kind must be a string")
    words = {}
    for name in ("files", "commands", "hosts"):
        value = given.get(name, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError(f"{name} must be a list of strings")
        words[name] = value
    read = given.get("read", {})
    if not isinstance(read, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in read.items()):
        raise ValueError("read must map place names to text already read there")
    checkout = top(root)
    book = rules.load(paths.home(), main_checkout(checkout))
    hosts = tuple(dict.fromkeys([*words["hosts"], *(h for c in words["commands"] for h in rules.hosts_in(c))]))
    call = rules.Call(kind, tuple(words["files"]), tuple(words["commands"]), hosts, read)
    held = rules.strongest([
        rules.judge(book, call, str(checkout), {rules.CONFIG: [str(paths.home())]}),
        *rules.ask_joined(rules.joined(), rules.plain_call(call, str(checkout))),
    ])
    doc = {"kind": "guard-check", "verdict": held.then if held else "none", "rule": None, "enforced": False}
    if held:
        doc.update(held.plain())
    doc["note"] = "This judges a proposed call. The host must invoke it before execution and enforce the verdict."
    return doc, int(held is not None)


def run(args: argparse.Namespace) -> int:
    try:
        root = cli.root_of(cli.root_given(args))
        project = main_checkout(top(root))
        book = rules.load(paths.home(), project)
        if args.op == "check":
            doc, code = check(root, json.load(sys.stdin))
        elif args.op in ("on", "off"):
            if book.rule(args.rule) is None:
                raise ValueError(f"unknown rule: {args.rule}")
            file = rules.project_file(paths.home(), project) if args.project else rules.person_file(paths.home())
            rules.switch(file, args.rule, args.op == "on", rules.PROJECT if args.project else rules.PERSON, book.places, project)
            doc, code = {"rule": args.rule, "on": args.op == "on", "file": str(file)}, 0
        else:
            doc, code = {"kind": "guard", "rules": [{**r.plain(), "is_on": book.is_on(r)} for r in book.rules], "enforced": False}, 0
        print(json.dumps(doc, ensure_ascii=False, indent=2))
        return code
    except (OSError, ValueError, rules.RulesError) as exc:
        print(f"keika: {exc}", file=sys.stderr)
        return 2


def register_guard(sub):
    p = sub.add_parser("guard", help="inspect tool-call rules; checking a call does not execute or intercept it")
    cli.add_root(p)
    ops = p.add_subparsers(dest="op")
    ops.add_parser("list")
    ops.add_parser("check", help="read kind, files, commands and hosts as JSON on stdin; exit 1 if held or refused")
    for op in ("on", "off"):
        child = ops.add_parser(op)
        child.add_argument("rule")
        child.add_argument("--project", action="store_true")
    p.set_defaults(func=run)
