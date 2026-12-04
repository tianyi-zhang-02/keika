"""Memory through the same MCP tools in every agent: the entry point of the `keika.tools` group, which `keika mcp`
serves after its own tools, in whichever host runs it.

| Tool | Does | Declared |
|---|---|---|
| `memory_recall` | what the project has, at its three levels, each entry with its source and whether it holds: nothing while memory is off in the project, never an entry that is gone, never what waits for the person | read-only |
| `memory_write` | write what was learned, while the project is set to use and learn: the project's own or its module's at once; what would hold for every project (the person's level) waits for the person instead | writes |

Who wrote is what the system says, never what the agent says of itself: the client as it named itself when the server
started (`initialize`), and the session and model the call's `_meta` carries, when it carries them. A write that says
what the project already has is not written twice; one that looks like it holds a key, a token or a password is
refused. Every write is a row of the audit, through `tools`."""

from __future__ import annotations

import re

from . import distill, places, source, store, waiting

MOST = 50  # entries one recall gives at most
_NAME = re.compile(r"[^a-z0-9._-]+")


def _agent(client: object) -> str:
    """The client's own name for itself, as memory names an agent: `claude-code`, `codex-mcp-client`, ..."""
    name = client.get("name") if isinstance(client, dict) else None
    said = _NAME.sub("-", name.strip().lower()).strip("-._")[:60] if isinstance(name, str) else ""
    return said if said and said[0].isalnum() else "mcp-client"


def _from_meta(meta: object, word: str) -> str | None:
    """A session or a model the call's `_meta` carries, under any key that names it (`sessionId`, `claudecode/session`)."""
    if not isinstance(meta, dict):
        return None
    for key, value in meta.items():
        if isinstance(key, str) and word in key.lower() and isinstance(value, str) and 0 < len(value.strip()) <= store.NAME and value.isprintable():
            return value.strip()
    return None


def _place(call: dict) -> places.Place:
    root = call.get("root") if isinstance(call, dict) else None
    if not root:
        raise ValueError("`root` names no checkout")
    try:
        return places.place(root)
    except places.Refused as refused:
        raise ValueError(str(refused)) from refused


def _one(e: dict) -> dict:
    src = e["source"]
    return {
        "id": e["id"],
        "level": e["level"],
        "kind": e["kind"],
        "text": e["text"],
        "state": e["state"],
        "why": e["why"],
        "source": {"agent": src["agent"], "model": src["model"], "session": src["session"], "via": src["via"], "commit": src["commit"], "files": [source.label(f) for f in src["files"]]},
    }


def recall(arguments: dict, call: dict) -> tuple[str, dict]:
    """What an agent at work in the project is given."""
    place = _place(call)
    kind = arguments.get("kind")
    if kind is not None and kind not in store.KINDS:
        raise ValueError(f"`kind` is one of {', '.join(store.KINDS)}")
    query = arguments.get("query")
    mode = store.mode(place)
    doc = {"kind": "memory-recall", "project": place.project, "name": place.name, "module": place.module, "mode": mode, "entries": []}
    if mode == "off":
        return f"Memory is off in {place.name}: nothing is given. The person switches it on with `keika memory use`.\n", doc
    found = [e for e in store.recall(place) if (kind is None or e["kind"] == kind) and (not query or str(query).lower() in e["text"].lower())]
    doc["entries"] = [_one(e) for e in found[:MOST]]
    doc["more"] = max(0, len(found) - MOST)
    if not found:
        return f"Memory of {place.name} has nothing{' of that' if kind or query else ''} yet.\n", doc
    whose = {"project": f"{place.name}'s own", "module": f"the module {place.module}'s", "person": "the person's"}
    lines = [f"Memory of {place.name}: {len(found)} {'entry' if len(found) == 1 else 'entries'}, newest first."]
    for e in doc["entries"]:
        rests = ", ".join(e["source"]["files"])
        said = f"- [{e['kind']}] {e['text']} ({whose[e['level']]}; {e['id']}" + (f"; rests on {rests}" if rests else "") + ")"
        if e["state"] == "changed":
            said += f"\n  Changed since it was written: {e['why']}. Check the code before relying on it."
        lines.append(said)
    if doc["more"]:
        lines.append(f"And {doc['more']} more: narrow with `kind` or `query`.")
    return "\n".join(lines) + "\n", doc


def write(arguments: dict, call: dict) -> tuple[str, dict]:
    """Write what an agent learned, under the source the system records."""
    place = _place(call)
    text = arguments.get("text")
    kind = arguments.get("kind")
    level = arguments.get("level") or "project"
    files = arguments.get("files") or []
    if not isinstance(text, str) or not text.strip():
        raise ValueError("`text` says what was learned")
    if kind not in store.KINDS:
        raise ValueError(f"`kind` is one of {', '.join(store.KINDS)}")
    if level not in store.LEVELS:
        raise ValueError(f"`level` is one of {', '.join(store.LEVELS)}")
    if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
        raise ValueError("`files` is a list of `path`, `path:12` or `path:10-20`")
    if distill.secret(text):
        raise ValueError("it looks like it holds a key, a token or a password: memory does not keep one")
    agent = _agent(call.get("client"))
    session, model = _from_meta(call.get("meta"), "session"), _from_meta(call.get("meta"), "model")
    mode = store.mode(place)
    if mode != "learn":
        raise ValueError(f"memory in {place.name} is {store.MODES[mode]}: agents write to it only while the person has set it to use and learn")
    said = waiting.digest(text)
    for e in store.entries(place):
        if waiting.digest(e["text"]) == said:
            return f"Already remembered as {e['id']}: nothing written.\n", {"kind": "memory-written", "written": None, "same_as": e["id"]}
    if level == "person":
        origin = {"agent": agent, "model": model, "session": session, "thing": "memory_write", "span": None, "version": None}
        done = waiting.propose(place, [{"kind": kind, "text": text, "level": "person", "files": files}], origin, {"model": model or agent, "through": "the memory tools"}, via="tools")
        if not done["proposed"]:
            why = "it was rejected before" if done["rejected"] else "the same waits already" if done["known"] else "; ".join(r["why"] for r in done["refused"])
            return f"Not proposed: {why}.\n", {"kind": "memory-written", "written": None, "waiting": None, "why": why}
        c = done["proposed"][0]
        return f"What holds for every project is the person's to write: proposed as {c['id']}, waiting for them to confirm it.\n", {"kind": "memory-written", "written": None, "waiting": c["id"]}
    try:
        e = store.add(place, level, kind, text, files, agent=agent, model=model, session=session, via="tools")
    except places.Refused as refused:
        raise ValueError(str(refused)) from refused
    return f"Written as {e['id']}: {e['kind']}, {place.name}'s own.\n" if level == "project" else f"Written as {e['id']}: {e['kind']}, the module {place.module}'s.\n", {"kind": "memory-written", "written": _one({**e, **source.Checks().state(e)})}


def tools() -> list[dict]:
    """The `keika.tools` entry point."""
    kinds = {"type": "string", "enum": list(store.KINDS), "description": "; ".join(f"{k}: {v}" for k, v in store.KINDS.items())}
    return [
        {
            "name": "memory_recall",
            "title": "Recall what this project remembers",
            "description": "What was learned in this project before, by agents and the person: the project's own, its module's (shared with other projects) and the person's, each with its source and the files it rests on. An entry whose code changed since says so. Nothing while the person has memory switched off in this project.",
            "properties": {"root": {"type": "string"}, "kind": {**kinds, "description": "only entries of this kind: " + kinds["description"]}, "query": {"type": "string", "description": "only entries whose text has these words"}},
            "required": [],
            "run": recall,
            "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        },
        {
            "name": "memory_write",
            "title": "Remember something for later sessions",
            "description": "Write one thing worth knowing in later sessions of this project: a convention, a decision and why, a fact about the code, a lesson, a reference. Short, standing on its own, not the task of the day. Taken only while the person has memory set to use and learn in this project; what holds for every project (level person) waits for the person to confirm. You are recorded as the client this server was started by.",
            "properties": {
                "root": {"type": "string"},
                "text": {"type": "string", "description": "one or two sentences"},
                "kind": kinds,
                "level": {"type": "string", "enum": ["project", "module", "person"], "description": "project (the default): this project's own; module: shared with the projects of its module; person: how the person works in every project, which waits for them"},
                "files": {"type": "array", "items": {"type": "string"}, "description": "files of the project it rests on: `path`, `path:12` or `path:10-20`"},
            },
            "required": ["text", "kind"],
            "run": write,
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
        },
    ]
