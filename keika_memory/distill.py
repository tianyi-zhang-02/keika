"""Distilling a transcript: the model served on this machine reads part of an agent's session and proposes what is
worth remembering, and what it proposes waits for the person (`waiting.py`). Nothing is written to memory here.

The model is asked through the door (keika-door, `keika models use`), and only the model served on this machine: the
door's state is read first, and nothing is asked when the door is pinned to a source's model, serves nothing, or is
not on this machine. A call to the door costs nothing; no other address is called.

A transcript is read as the agents write them, one JSON object a line, or as plain text:

| | Read from it |
|---|---|
| Claude Code (`~/.claude/projects/…/SESSION.jsonl`) | the person's messages and the agent's text; its session, model and directory. Tool calls, their results and thinking are left out |
| Codex (`~/.codex/sessions/…/rollout-….jsonl`) | the user's and the assistant's messages; its session, model and directory |
| anything else | the text as it is |

A reading goes on from where the last reading of the same file stopped, while the text up to there is unchanged; a
part longer than the model is given at once is read from its end, the newest part, and how many lines were left out
is said."""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import store, waiting
from .places import Place, Refused

DOOR = "http://127.0.0.1:8766"  # the door's address unless KEIKA_DOOR or --door names another on this machine
CHARS = 12000  # characters of the transcript given to the model at once
TIMEOUT = 180.0  # seconds the model is waited for
ANSWER = 1200  # tokens the model may answer with
BIGGEST = 64 * 1024 * 1024  # bytes of a transcript read at most
COPIED = 120  # characters past which a turn copied whole is not taken as drawn from the session
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
_SECRETS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}"),  # API keys of the common shapes
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}|\bxox[abpr]-[A-Za-z0-9-]{10,}|\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:password|passwd|secret|api[_-]?key|access[_-]?token)\s*[:=]\s*\S{6,}", re.I),
    re.compile(r"(?<![A-Za-z0-9_/.-])(?![0-9a-f]+(?![A-Za-z0-9_-]))(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{40,}"),  # a long run of letters and digits, not a commit
)


@dataclass
class Transcript:
    thing: str  # the file, resolved
    form: str  # claude, codex, text
    agent: str | None = None
    model: str | None = None
    session: str | None = None
    cwd: str | None = None
    lines: int = 0  # lines in the file
    said: list[tuple[int, str, str]] = field(default_factory=list)  # (line, who, text), in order
    raw: list[bytes] = field(default_factory=list)  # each line as it is in the file

    def fingerprint(self, upto: int) -> str:
        """Of the file's text up to line `upto`: whether a reading stopped there still reads the same."""
        return "sha256:" + hashlib.sha256(b"".join(self.raw[:upto])).hexdigest()


def _texts(content: object, keep: tuple[str, ...]) -> list[str]:
    if isinstance(content, str):
        return [content]
    found = []
    for item in content if isinstance(content, list) else []:
        if isinstance(item, dict) and item.get("type") in keep and isinstance(item.get("text"), str):
            found.append(item["text"])
    return found


def read(path: str | Path) -> Transcript:
    """The transcript at `path`: who said what, line by line, and the session it is of when it says."""
    file = Path(path).expanduser()
    if not file.is_file():
        raise Refused(f"{file} is not a file")
    if file.stat().st_size > BIGGEST:
        raise Refused(f"{file} is larger than {BIGGEST // (1024 * 1024)} MB; give a part of it")
    raw = file.read_bytes().splitlines(keepends=True)
    found = Transcript(str(file.resolve()), "text", lines=len(raw), raw=raw)
    parsed = []
    for n, line in enumerate(raw, 1):
        try:
            one = json.loads(line)
        except ValueError:
            one = None
        parsed.append((n, one if isinstance(one, dict) else None))
    objects = sum(1 for _, one in parsed if one is not None)
    if objects and objects >= len([1 for line in raw if line.strip()]) * 0.9:
        if any(one and one.get("type") in ("session_meta", "response_item", "turn_context") for _, one in parsed):
            found.form, found.agent = "codex", "codex"
            for n, one in parsed:
                if not one:
                    continue
                body = one.get("payload") if isinstance(one.get("payload"), dict) else {}
                if one.get("type") == "session_meta":
                    found.session = found.session or body.get("id") or body.get("session_id")
                    found.cwd = found.cwd or body.get("cwd")
                elif one.get("type") == "turn_context":
                    found.model = body.get("model") or found.model
                    found.cwd = found.cwd or body.get("cwd")
                elif one.get("type") == "response_item" and body.get("type") == "message" and body.get("role") in ("user", "assistant"):
                    for text in _texts(body.get("content"), ("input_text", "output_text")):
                        found.said.append((n, body["role"], text))
        else:
            found.form = "claude"
            for n, one in parsed:
                if not one or one.get("isSidechain") or one.get("isMeta"):
                    continue
                found.session = found.session or one.get("sessionId")
                found.cwd = found.cwd or one.get("cwd")
                message = one.get("message") if isinstance(one.get("message"), dict) else None
                if one.get("type") == "user" and message:
                    for text in _texts(message.get("content"), ("text",)):
                        found.said.append((n, "user", text))
                elif one.get("type") == "assistant" and message:
                    found.agent = "claude"
                    found.model = message.get("model") or found.model
                    for text in _texts(message.get("content"), ("text",)):
                        found.said.append((n, "assistant", text))
            found.agent = found.agent or ("claude" if found.session else None)
    else:
        for n, line in enumerate(raw, 1):
            text = line.decode("utf-8", "replace").rstrip("\n")
            if text.strip():
                found.said.append((n, "text", text))
    found.said = [(n, who, _REMINDER.sub("", text).strip()) for n, who, text in found.said]
    found.said = [(n, who, text) for n, who, text in found.said if text]
    return found


def excerpt(t: Transcript, first: int = 1, chars: int = CHARS) -> tuple[str, list[int] | None, int]:
    """What the model is given: what was said from line `first` on, the newest part when it is longer than `chars`.
    The text, the span of lines it is from (None when nothing was said there), and how many lines with something said
    were left out."""
    said = [s for s in t.said if s[0] >= first]
    taken, size = [], 0
    for n, who, text in reversed(said):
        piece = f"[{who}] {text}"
        if taken and size + len(piece) > chars:
            break
        taken.append((n, piece[:chars]))
        size += len(piece) + 2
    taken.reverse()
    if not taken:
        return "", None, 0
    left = len({n for n, _, _ in said if n < taken[0][0]})
    return "\n\n".join(p for _, p in taken), [taken[0][0], taken[-1][0]], left


# The door.


def address(given: str | None = None) -> str:
    """The door's address: `given`, else KEIKA_DOOR, else the door's own; refused unless it is on this machine."""
    url = (given or os.environ.get("KEIKA_DOOR") or DOOR).rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3]
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in _LOOPBACK or parts.username or parts.password or parts.query or parts.fragment:
        raise Refused(f"memory asks only the door on this machine (http://127.0.0.1:PORT); not {url}")
    return url


def _get(url: str, timeout: float) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=timeout) as answer:  # noqa: S310 - a loopback address, checked
        return json.loads(answer.read().decode("utf-8"))


def door_state(url: str, timeout: float = 3.0) -> dict:
    """What the door says of itself, when it lets memory ask: it answers, it serves a model here, and no pin sends what
    is asked elsewhere."""
    try:
        state = _get(url + "/keika/door", timeout)
    except (OSError, ValueError) as exc:
        raise Refused(f"the door at {url} does not answer: `keika models use NAME` serves a model here and opens it") from exc
    if not isinstance(state, dict) or state.get("kind") != "door":
        raise Refused(f"what answers at {url} is not the door")
    pin = state.get("pin")
    if pin and pin != "here":
        raise Refused(f"the door is pinned to {pin}, which is not the model served here; memory asks only that one: `keika models pin here` or `keika models pin off`")
    if not state.get("serving"):
        raise Refused("the door serves no model here: `keika models use NAME` serves one")
    return state


PROMPT = """You read part of a session between a person and a coding agent. Pick out what later sessions in the same
project should know.

Keep only lasting things, each of one kind:
- convention: how things are done in this project
- decision: a choice that was made, and why
- fact: how the code or its tests work
- lesson: what went wrong, and how to avoid it
- preference: how the person wants the work done
- reference: where something is found outside the code
Leave out the task of the day, questions, and anything secret: keys, tokens, passwords, personal details.

Write each item in your own words as a short rule or fact that stands on its own, not as a quote of the session.
Every item says something different. At most 5.

Answer with a JSON array and nothing else. Each item is an object with:
"kind": one of the six kinds above
"text": the rule or fact, one or two sentences
"level": "project", or "person" for how the person wants work done in every project
"files": the paths of the project it rests on, as "path" or "path:START-END", only those the session names; else []
When nothing is worth keeping, answer []."""


def ask(url: str, place: Place, t: Transcript, text: str, timeout: float = TIMEOUT) -> tuple[str, str | None]:
    """The model's answer, and the name of the model that gave it. The call says, as the door asks, which project and
    session it is for."""
    body = {
        "model": "here",
        "temperature": 0,
        "max_tokens": ANSWER,
        "chat_template_kwargs": {"enable_thinking": False},  # a model that thinks first would spend the answer thinking; others ignore it
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"The project: {place.name}\n\nThe session:\n\n{text}"},
        ],
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json", "Keika-Project": quote(place.project, safe="/")}
    if t.session:
        headers["Keika-Session"] = quote(t.session, safe="")
    request = urllib.request.Request(url + "/v1/chat/completions", data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as answer:  # noqa: S310 - a loopback address, checked
            doc = json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        said = exc.read().decode("utf-8", "replace").strip()[:300]
        raise Refused(f"the door answered {exc.code}: {said or exc.reason}") from exc
    except (OSError, ValueError) as exc:
        raise Refused(f"the door did not answer in {timeout:.0f} s: {exc}") from exc
    try:
        content = doc["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise Refused("the door's answer is not a chat completion") from exc
    return str(content or ""), (doc.get("model") if isinstance(doc.get("model"), str) else None)


def items(answer: str) -> list[dict]:
    """The objects in the model's answer: a JSON array, perhaps fenced or among other words, or one object a line.
    What is not an object is left out; whether each is an entry is the waiting list's to say."""
    text = re.sub(r"```(?:json)?", "", answer)
    decoder = json.JSONDecoder()
    found: list[dict] = []
    i = 0
    while i < len(text):
        if text[i] in "[{":
            try:
                value, end = decoder.raw_decode(text, i)
            except ValueError:
                i += 1
                continue
            if isinstance(value, list):
                found += [v for v in value if isinstance(v, dict)]
            elif isinstance(value, dict):
                found.append(value)
            i = end
            continue
        i += 1
    tidy = []
    for one in found:
        kind = str(one.get("kind") or "").strip().lower().rstrip("s") if isinstance(one.get("kind"), str) else ""
        files = one.get("files")
        tidy.append({
            "kind": kind if kind in store.KINDS else str(one.get("kind") or ""),
            "text": one.get("text") if isinstance(one.get("text"), str) else "",
            "level": str(one.get("level") or "project").strip().lower(),
            "files": [str(f) for f in files if isinstance(f, (str, int))] if isinstance(files, list) else [],
        })
    return tidy


def secret(text: str) -> bool:
    """Whether what a candidate says looks like it holds a key, a token or a password: such a candidate is not kept."""
    return any(pattern.search(text) for pattern in _SECRETS)


def distill(path: str | Path, place: Place, door: str | None = None, again: bool = False, chars: int = CHARS, timeout: float = TIMEOUT, via: str = "command", agent: str | None = None, session: str | None = None, forms: tuple[str, ...] | None = None, least: int = 0) -> dict:
    """Read the transcript at `path` from where the last reading stopped, ask the model served here what is worth
    remembering, and put what it proposes in the list that waits for the person. What was read and what came of it.

    Through a hook (`via="hook"`) the agent and the session are the ones the hook's host named, not what the transcript
    says of itself; only the `forms` given are read; and nothing is asked while less than `least` characters were
    said since the last reading, which is left where it was so that they add up."""
    t = read(path)
    if agent:
        t.agent = agent
    if session:
        t.session = session
    url = address(door)
    last = None if again else waiting.reading(t.thing)
    first = 1
    if last and last["upto"] <= t.lines and t.fingerprint(last["upto"]) == last["digest"]:
        first = last["upto"] + 1
    text, span, left = excerpt(t, first, max(500, chars))
    if forms is not None and t.form not in forms:
        span, text = None, ""
    doc = {"kind": "memory-distilled", "thing": t.thing, "form": t.form, "agent": t.agent, "model": t.model, "session": t.session, "lines": t.lines, "from_line": first, "span": span, "left_out": left, "door": url, "drafted_by": None, "proposed": [], "known": 0, "rejected": 0, "repeated": 0, "refused": []}
    if forms is not None and t.form not in forms:
        doc["nothing"] = f"a transcript memory does not read ({t.form})"
        return doc
    if span is None:
        doc["nothing"] = "nothing new was said since the last reading" if first > 1 else "nothing in it was said by the person or the agent"
        return doc
    if len(text) < least:
        doc["nothing"] = f"less than {least} characters were said since the last reading"
        return doc
    state = door_state(url)
    answer, model = ask(url, place, t, text, timeout)
    found = items(answer)
    kept, refused, seen, repeated = [], [], set(), 0
    copied = {waiting.digest(said) for _, _, said in t.said if len(said) > COPIED}
    for one in found:
        fingerprint = waiting.digest(one["text"]) if one["text"] else None
        if fingerprint and fingerprint in seen:
            repeated += 1  # a small model may say the same thing over and over
            continue
        seen.add(fingerprint)
        if secret(one["text"]):
            refused.append({"text": None, "why": "it looks like it holds a key, a token or a password"})
        elif one["text"].strip().endswith("?"):
            refused.append({"text": one["text"], "why": "a question is not something to remember"})
        elif fingerprint in copied:
            refused.append({"text": one["text"], "why": "a whole turn of the session copied, not drawn from it"})
        else:
            kept.append(one)
    # The door's own name for what it serves: the runtime behind it answers with the name it was asked by.
    drafted = {"model": state.get("serving") or model, "through": url + "/v1"}
    origin = {"agent": t.agent, "model": t.model, "session": t.session, "thing": t.thing, "span": span, "version": t.fingerprint(span[1])}
    done = waiting.propose(place, kept, origin, drafted, via=via)
    waiting.read(t.thing, place.project, span[1], t.fingerprint(span[1]))
    doc.update({"drafted_by": drafted["model"], "answered": len(found), "repeated": repeated, **done, "refused": refused + done["refused"]})
    return doc
