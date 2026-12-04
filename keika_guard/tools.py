"""An advisory rule check; MCP alone cannot intercept another tool's execution."""

import json
from pathlib import Path
from . import commands, rules


def check(arguments, call):
    try:
        doc, _ = commands.check(Path(call["root"]), arguments)
    except rules.RulesError as exc:
        raise ValueError(str(exc)) from exc
    return json.dumps(doc, indent=2) + "\n", doc


def tools():
    return [{
        "name": "guard_check", "title": "Check a proposed tool call",
        "description": "Judge a proposed call against the person's rules. Advisory: this tool does not intercept or stop other tools. A host adapter must enforce hold/refuse before execution.",
        "properties": {
            "root": {"type": "string"}, "kind": {"type": "string"},
            "read": {"type": "object", "additionalProperties": {"type": "string"}},
            **{name: {"type": "array", "items": {"type": "string"}} for name in ("files", "commands", "hosts")},
        },
        "required": ["kind"], "run": check,
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    }]
