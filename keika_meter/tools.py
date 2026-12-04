"""Reported usage for the current project through every MCP host."""

from . import store, usage


def summary(arguments, call):
    days = arguments.get("days", 7)
    if not isinstance(days, int) or isinstance(days, bool) or days < 1:
        raise ValueError("days must be a positive integer")
    by = arguments.get("by", "model")
    if by not in store.BY:
        raise ValueError("unknown grouping")
    root = call["root"]
    doc = usage.worded(store.summary(days, by, root, among=store.places(root)))
    return usage.markdown(doc), doc


def tools():
    return [{
        "name": "usage_summary", "title": "Read this project's reported usage",
        "description": "Reported calls, tokens and known costs for this project. Unreported activity is unknown; this is not the provider's invoice or a spending gate.",
        "properties": {"root": {"type": "string"}, "days": {"type": "integer", "minimum": 1}, "by": {"type": "string", "enum": list(store.BY)}},
        "required": [], "run": summary,
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    }]
