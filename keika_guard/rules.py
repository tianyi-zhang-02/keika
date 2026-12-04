"""Guard: what an agent may not do without the person, judged on Host's path before any level or *always* may let a
tool call run.

Guard is a product of its own in the Keika family. It begins as this one module of keika-host and depends on nothing
else of it (Python's own library only), so that it can leave without a rewrite: Host hands it what a tool call
names, and it answers whether the call is held or refused, by which rule, and on what.

Its rules are data, in a small format of JSON that any application can hold (`docs/guard.md` is its spec): each rule
has an id, one sentence, what it matches (places by path, command lines, tool kinds, network hosts), what happens
(`hold`: put to the person whatever else would answer, once only; `refuse`: refused without asking) and where it
applies (person-wide or one project). Its own four rules are written in that format (`BUILT_IN`); a person's own
live beside Host's data, person-wide and per project, and in a repository only where the person put them.

| Rule | A tool call is held when |
|---|---|
| `outside-worktree` | it names a file that is not inside the change's worktree: an absolute path elsewhere, a path that climbs out, a link that leads out |
| `agent-configuration` | it would change, or run, something in a place where an agent tool keeps its skills, hooks, servers or settings: a call of any kind but a read or a search that names a file there, or a command line that names one |
| `found-in-configuration` | its command line was read from such a place earlier in the session: a hook, a server's command, a skill's script |
| `network` | it fetches (its kind), runs a program that downloads, installs or pushes (`curl`, `git clone`, `pip install` and the like), or names a host other than this machine |

A held request is put to the person whatever the approval (`all` included) and whatever *always* was given, and is
answered once only, never for good. Guard never lets a call run: under `none` a held request is still refused. A
call that is not asked about but names such a file is drawn the same way, so it is seen.

A call names a file in its locations, its diffs, or what it is called with under the usual names for a path
(`files_of`); it runs a command line given under the usual names for one (`commands_of`); it reaches a host named in
an address it is given or in a command line (`hosts_of`). What Guard cannot see is listed in `docs/guard.md`."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import shlex
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PurePath
from urllib.parse import unquote, urlsplit

FORMAT = 1  # the version of the rules' format, the `guard` key of every rules file
HOLD, REFUSE = "hold", "refuse"  # what happens to a call a rule matches
PERSON, PROJECT, REPOSITORY = "person", "project", "repository"  # where a rules file lives; a rule applies to the person or one project
WORKTREE = "worktree"  # the place whoever asks gives: the folder the work is done in
CONFIG = "agent-configuration"  # the place where agent tools keep what they run
OUTSIDE, CONFIGURATION, FOUND, NETWORK = "outside-worktree", "agent-configuration", "found-in-configuration", "network"  # the built-in rules' ids
BY = "the guard"  # who answered, in the record, when a rule refused a call

BUILT_IN = """{
  "guard": 1,
  "places": {
    "agent-configuration": [
      "**/.claude", "**/.codex", "**/.agents/skills", "**/.cursor", "**/.kiro", "**/.gemini", "**/.windsurf",
      "**/.continue", "**/.github/hooks", "**/.github/skills", "**/.config/goose", "**/.mcp.json",
      "**/.vscode/mcp.json", "**/.keika/guard.json"
    ]
  },
  "rules": [
    {
      "id": "outside-worktree",
      "sentence": "A file outside the worktree is not touched without you.",
      "when": [{"files_outside": ["worktree"]}],
      "then": "hold"
    },
    {
      "id": "agent-configuration",
      "sentence": "Nothing where an agent tool keeps what it runs is changed or run without you.",
      "when": [
        {"files_in": ["agent-configuration"], "kinds_except": ["read", "search", "think"]},
        {"commands_name": ["agent-configuration"]}
      ],
      "then": "hold"
    },
    {
      "id": "found-in-configuration",
      "sentence": "A command line read in an agent tool's configuration is not run without you.",
      "when": [{"commands_read_from": ["agent-configuration"]}],
      "then": "hold"
    },
    {
      "id": "network",
      "sentence": "Nothing is fetched from the network, downloaded, installed or pushed without you.",
      "when": [
        {"kinds": ["fetch"]},
        {"commands": [
          "curl", "wget", "http", "https", "ssh", "scp", "sftp", "ftp",
          "git clone", "git fetch", "git pull", "git push", "git submodule update", "git ls-remote",
          "pip install", "pip3 install", "python* -m pip install", "pipx install", "pipx run",
          "uv add", "uv sync", "uv pip install", "uv tool install", "uvx",
          "npm install", "npm i", "npm ci", "npm add", "npm update", "npx",
          "pnpm install", "pnpm i", "pnpm add", "pnpm dlx", "yarn add", "yarn install", "bun add", "bun install", "bunx",
          "brew install", "brew upgrade", "brew tap", "port install", "apt install", "apt-get install", "dnf install", "yum install",
          "cargo install", "cargo add", "go install", "go get", "gem install", "bundle install", "conda install", "mamba install",
          "huggingface-cli download", "hf download", "ollama pull", "docker pull"
        ]},
        {"hosts": ["*"], "hosts_except": ["localhost", "127.0.0.1", "::1", "0.0.0.0"]}
      ],
      "then": "hold"
    }
  ]
}"""

# The tests a case may hold, by what they are given: names of places, or words. A case matches when all its tests
# do; a rule when one of its cases does.
PLACE_TESTS = ("files_in", "files_outside", "commands_name", "commands_read_from")
WORD_TESTS = ("kinds", "kinds_except", "commands", "hosts", "hosts_except")
FILE_KEYS = {PERSON: ("guard", "places", "rules", "switches"), PROJECT: ("guard", "project", "places", "rules", "switches"), REPOSITORY: ("guard", "places", "rules")}
RULE_KEYS = ("id", "sentence", "when", "then", "applies", "on")
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
OLD = {"outside the worktree": OUTSIDE, "in an agent tool's configuration": CONFIGURATION, "found in an agent tool's configuration": FOUND}  # the rules' names in records of before the ids

PATH_KEYS = (
    "path", "paths", "file", "files", "file_path", "filePath", "filename", "target", "target_file", "directory", "dir", "cwd",
    "source", "src", "destination", "dest", "old_path", "new_path", "image_path", "notebook_path",
)  # the open agent hosted here named a file under `source` alone
COMMAND_KEYS = ("command", "cmd", "commandLine", "command_line", "script", "shell")
URL_KEYS = ("url", "urls", "uri", "href", "link", "endpoint", "address", "repository", "repo")
HOST_KEYS = ("host", "hostname", "domain")
SHORTEST = 6  # a command line shorter than this is not matched against what was read: `ls`, `pwd` are found everywhere
READ_CHARS = 200_000  # how much of what was read from a place a session keeps to match command lines against
QUIET = ("read", "search", "think")  # kinds that change nothing and run nothing
WRAPPERS = ("sudo", "doas", "env", "command", "builtin", "exec", "nohup", "time", "nice", "xargs")  # words before the program
SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "fish")  # programs whose `-c` runs a command line of its own
ASSIGNED = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s'\"<>`)|;]+")
SCP = re.compile(r"(?<![\w/.-])[\w.-]+@([A-Za-z0-9.-]+):(?!//)")  # git@host:path
GLOB = set("*?[")


class RulesError(Exception):
    """A rules file that cannot be read, in one sentence that names it."""


@dataclass(frozen=True)
class Rule:
    """One rule: its id, its sentence, the cases it matches (any one), what happens, where it applies, whether it is
    on unless switched, and where it was read."""

    id: str
    sentence: str
    when: tuple[Mapping[str, tuple[str, ...]], ...]
    then: str
    applies: str
    on: bool
    source: str

    def plain(self) -> dict:
        return {"id": self.id, "sentence": self.sentence, "when": [{k: list(v) for k, v in case.items()} for case in self.when], "then": self.then, "applies": self.applies, "on": self.on}


@dataclass(frozen=True)
class Book:
    """The rules in force for one project: the built-in ones, the person's, the project's; the places they name;
    the switches set person-wide and for the project; the files read."""

    rules: tuple[Rule, ...]
    places: Mapping[str, tuple[str, ...]]
    person: Mapping[str, bool] = field(default_factory=dict)
    project: Mapping[str, bool] = field(default_factory=dict)
    files: tuple[str, ...] = ()

    def is_on(self, rule: Rule) -> bool:
        """The project's switch, else the person's, else the rule's own."""
        return self.project.get(rule.id, self.person.get(rule.id, rule.on))

    def rule(self, ident: str) -> Rule | None:
        return next((r for r in self.rules if r.id == ident), None)

    def summary(self) -> dict:
        """Which rules were on and which off, for a record's first line."""
        return {"on": [r.id for r in self.rules if self.is_on(r)], "off": [r.id for r in self.rules if not self.is_on(r)]}


@dataclass(frozen=True)
class Call:
    """What Guard is shown of a tool call: its kind, the files it names, the command lines it runs, the hosts it
    reaches, and what the session read so far in each place, by the place's name."""

    kind: str = ""
    files: tuple[str, ...] = ()
    commands: tuple[str, ...] = ()
    hosts: tuple[str, ...] = ()
    read: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def of(cls, tool: dict, read: Mapping[str, str] | None = None) -> Call:
        """From a tool call as the Agent Client Protocol hands it over."""
        return cls(str(tool.get("kind") or ""), tuple(files_of(tool)), tuple(commands_of(tool)), tuple(hosts_of(tool)), dict(read or {}))


@dataclass(frozen=True)
class Held:
    """Why a request is not left to the levels: the rule, by its id, what it found, its sentence, what happens, and
    the other rules that matched too."""

    rule: str
    found: tuple[str, ...]
    said: str = ""
    then: str = HOLD
    also: tuple[str, ...] = ()

    def plain(self) -> dict:
        return {"rule": self.rule, "then": self.then, "sentence": self.said, "found": list(self.found), **({"also": list(self.also)} if self.also else {})}

    @classmethod
    def of(cls, plain: Mapping) -> Held:
        """From a record's line, of now or of before the rules had ids."""
        rule = OLD.get(str(plain.get("rule") or ""), str(plain.get("rule") or ""))
        known = built_in().rule(rule)
        said = str(plain.get("sentence") or "") or (known.sentence if known else rule)
        then = REFUSE if plain.get("then") == REFUSE else HOLD
        return cls(rule, tuple(str(f) for f in plain.get("found") or ()), said, then, tuple(str(a) for a in plain.get("also") or ()))

    def sentence(self) -> str:
        """The rule's sentence and what it found."""
        return f"{self.said.rstrip('.')}: {', '.join(self.found)}" if self.found else self.said


# --- what a call names ---------------------------------------------------------------------------------------------


def files_of(tool: dict) -> list[str]:
    """Every file a tool call names: the places it works at and its diffs, as the protocol hands them over, and in
    what the tool is called with (`rawInput`), the values under the usual names for a path."""
    found: list[str] = []
    for place in tool.get("locations") or []:
        if isinstance(place, dict) and isinstance(place.get("path"), str) and place["path"]:
            found.append(place["path"])
    for item in tool.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "diff" and isinstance(item.get("path"), str) and item["path"].strip():
            found.append(item["path"])
    for value in _given(tool, PATH_KEYS):
        found.append(value)
    return list(dict.fromkeys(found))


def commands_of(tool: dict) -> list[str]:
    """The command lines a tool call runs, from what it is called with, under the usual names for one."""
    return list(dict.fromkeys(_given(tool, COMMAND_KEYS, lines=True)))


def hosts_of(tool: dict) -> list[str]:
    """The network hosts a tool call reaches, as far as it says: the host of every address it is given under the
    usual names for one, a host given by name, and every address in the command lines it runs."""
    found = [h for value in _given(tool, URL_KEYS) for h in hosts_in(value)]
    found += [value.lower().split(":")[0] for value in _given(tool, HOST_KEYS) if re.fullmatch(r"[A-Za-z0-9.-]+(:\d+)?", value)]
    found += [h for line in commands_of(tool) for h in hosts_in(line)]
    return list(dict.fromkeys(h for h in found if h))


def hosts_in(text: str) -> list[str]:
    """The hosts of the addresses in a text: `scheme://host/...`, and `user@host:path` as git writes it."""
    found = []
    for url in URL.findall(text):
        try:
            host = urlsplit(url).hostname
        except ValueError:
            host = None
        if host:
            found.append(host.lower())
    found += [m.lower() for m in SCP.findall(text)]
    return list(dict.fromkeys(found))


def _given(tool: dict, keys: Sequence[str], lines: bool = False) -> Iterable[str]:
    given = tool.get("rawInput")
    for key in keys if isinstance(given, dict) else ():
        value = given.get(key)
        if isinstance(value, list) and lines and value and all(isinstance(v, str) for v in value):
            value = [" ".join(value)]  # a command given as its words
        for one in value if isinstance(value, list) else [value]:
            if isinstance(one, str) and one.strip() and len(one) <= 8192 and (lines or "\n" not in one):
                yield one.strip()


# --- places --------------------------------------------------------------------------------------------------------


def _path(path: str) -> str:
    return unquote(urlsplit(path).path) if path.startswith("file://") else path


def _place(path: str, worktree: str) -> Path:
    found = Path(_path(path)).expanduser()
    return (found if found.is_absolute() else Path(worktree) / found).resolve()


def _parts(path: str) -> tuple[str, ...]:
    return PurePath(_path(path).replace("\\", "/")).parts


def outside(files: Sequence[str], worktree: str) -> list[str]:
    """The files among those a tool call names that are not inside the worktree, each as it was named. A path that
    is not absolute is read from the worktree; a link is followed, so one that leads out is outside."""
    if not worktree:
        return list(files)
    root = Path(worktree).resolve()
    return [path for path in files if path and root != _place(path, worktree) and root not in _place(path, worktree).parents]


def _anywhere(want: tuple[str, ...], parts: tuple[str, ...]) -> bool:
    return any(all(fnmatch.fnmatchcase(parts[i + j], w) for j, w in enumerate(want)) for i in range(len(parts) - len(want) + 1))


def _base(entry: str, worktree: str) -> tuple[str, ...]:
    """An entry that is a path, as parts, with the part before any wildcard resolved: `/tmp` is `/private/tmp` here."""
    path = Path(entry).expanduser()
    if not path.is_absolute():
        path = Path(worktree or ".") / path
    parts = path.parts
    cut = next((i for i, part in enumerate(parts) if GLOB & set(part)), len(parts))
    return Path(*parts[:cut]).resolve().parts + parts[cut:] if cut else parts


def in_place(path: str, entries: Sequence[str], worktree: str = "") -> bool:
    """Whether a path is in a place: one of the place's entries is the path or a folder it is in. An entry that
    begins with `**/` is those last parts anywhere in a path; one that begins with `/` or `~` is that path; any other
    is read from the worktree. A part may hold `*` and `?`. A link is followed."""
    named, resolved = _parts(path), _place(path, worktree).parts
    for entry in entries:
        if entry.startswith("**/"):
            want = tuple(PurePath(entry[3:]).parts)
            if _anywhere(want, named) or _anywhere(want, resolved):
                return True
            continue
        base = _base(entry, worktree)
        if len(resolved) >= len(base) and all(fnmatch.fnmatchcase(p, b) for p, b in zip(resolved, base)):
            return True
    return False


@lru_cache(maxsize=256)
def _marks(entries: tuple[str, ...]) -> re.Pattern | None:
    """How a command line names a place: each entry's text as a word of it, `**/` dropped, `~` also expanded."""
    texts: set[str] = set()
    for entry in entries:
        text = entry[3:] if entry.startswith("**/") else entry
        texts.add(text)
        if text.startswith("~"):
            texts.add(str(Path(text).expanduser()))
    word = "[^/\\s\"'`;|&)]"
    pieces = ["".join(word + "*" if c == "*" else word if c == "?" else re.escape(c) for c in t) for t in sorted(texts, key=len, reverse=True) if t]
    return re.compile("|".join(r"(?<![\w.-])" + p + r"(?=$|[/\s\"'`;)|&])" for p in pieces)) if pieces else None


def names_in(command: str, entries: Sequence[str]) -> list[str]:
    """What of a place a command line names, as it names it."""
    found = _marks(tuple(entries))
    return list(dict.fromkeys(m.group(0) for m in found.finditer(command))) if found else []


PLACES = tuple(e[3:] for e in json.loads(BUILT_IN)["places"][CONFIG])  # where agent tools keep what they run, by the last parts of a path


def configured(path: str) -> str | None:
    """The entry of the agent tools' place a path is in, or None."""
    return next((place for place in PLACES if _anywhere(tuple(place.split("/")), _parts(path))), None)


def in_command(command: str) -> list[str]:
    """What of the agent tools' place a command line names."""
    return names_in(command, tuple(f"**/{p}" for p in PLACES))


def marks(files: Sequence[str], commands: Sequence[str], worktree: str) -> dict:
    """What a call names that a person should see, whether or not it asks: `outside`, the files outside the worktree;
    `configuration`, the files and the command lines that name the agent tools' place."""
    return {
        "outside": outside(files, worktree),
        "configuration": [f for f in files if configured(f)] + [c for c in commands if in_command(c)],
    }


# --- command lines -------------------------------------------------------------------------------------------------


def simple_commands(line: str, depth: int = 0) -> list[list[str]]:
    """The simple commands of a command line, each as its words with the program's folder dropped: split at `;`,
    `&`, `|`, parentheses, backquotes and line ends; past `NAME=value` and the words that run another program
    (`sudo`, `env` and the like) with their options; and into what a shell is given with `-c`."""
    flat = line.replace("\n", " ; ")
    try:
        lex = shlex.shlex(flat, posix=True, punctuation_chars=";&|()`")
        lex.whitespace_split = True
        lex.commenters = ""
        words = list(lex)
    except ValueError:
        words = flat.split()
    pieces: list[list[str]] = [[]]
    for word in words:
        if word and set(word) <= set(";&|()`"):
            pieces.append([])
        else:
            pieces[-1].append(word)
    found: list[list[str]] = []
    for piece in pieces:
        i = 0
        while i < len(piece) and (ASSIGNED.match(piece[i]) or PurePath(piece[i]).name in WRAPPERS):
            i += 1
            while i < len(piece) and piece[i].startswith("-"):
                i += 1
        if i >= len(piece):
            continue
        command = [PurePath(piece[i]).name or piece[i], *piece[i + 1 :]]
        found.append(command)
        if command[0] in SHELLS and depth < 3:
            for j, word in enumerate(command[1:], 1):
                if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word) and j + 1 < len(command):
                    found += simple_commands(command[j + 1], depth + 1)
                    break
    return found


def runs(line: str, pattern: str) -> bool:
    """Whether a command line runs what a pattern says: its first word is the program, and its other words come in
    that order among the program's words, as `git clone` does in `git -C x clone URL`. A word may hold `*` and `?`."""
    want = pattern.split()
    for command in simple_commands(line):
        if want and fnmatch.fnmatchcase(command[0], want[0]):
            rest = iter(command[1:])
            if all(any(fnmatch.fnmatchcase(word, w) for word in rest) for w in want[1:]):
                return True
    return False


def _plain(text: str) -> str:
    return " ".join(text.split())


def remember(read: str, text: str) -> str:
    """What was read in a place, with `text` added; the most recent `READ_CHARS` of it."""
    joined = f"{read}\n{text}" if read else text
    return joined[-READ_CHARS:]


# --- judging -------------------------------------------------------------------------------------------------------


def _host_in(host: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatchcase(host.lower(), p.lower()) for p in patterns)


def _case(case: Mapping[str, tuple[str, ...]], call: Call, places: Mapping[str, tuple[str, ...]], worktree: str) -> list[str] | None:
    """What a case finds in a call when all its tests hold; None when one does not."""
    if "kinds" in case and call.kind not in case["kinds"]:
        return None
    if "kinds_except" in case and call.kind in case["kinds_except"]:
        return None
    found: list[str] = []
    for test, given in case.items():
        if test in ("kinds", "kinds_except") or (test == "hosts_except" and "hosts" in case):
            continue
        if test == "files_in":
            hit = [f for f in call.files if any(in_place(f, places.get(p, ()), worktree) for p in given)]
        elif test == "files_outside":
            hit = [f for f in call.files if f and not any(places.get(p) and in_place(f, places[p], worktree) for p in given)]
        elif test == "commands":
            hit = [c for c in call.commands if any(runs(c, pattern) for pattern in given)]
        elif test == "commands_name":
            hit = [c for c in call.commands if any(names_in(c, places.get(p, ())) for p in given)]
        elif test == "commands_read_from":
            seen = [_plain(call.read.get(p, "")) for p in given]
            hit = [c for c in call.commands if len(_plain(c)) >= SHORTEST and any(_plain(c) in s for s in seen)]
        else:  # hosts, and hosts_except alone: a host other than these
            hit = [h for h in call.hosts if _host_in(h, case.get("hosts", ("*",))) and not _host_in(h, case.get("hosts_except", ()))]
        if not hit:
            return None
        found += hit
    return list(dict.fromkeys(found)) or [f"a call of the kind {call.kind}" if call.kind else "a call"]


def matches(rule: Rule, call: Call, places: Mapping[str, tuple[str, ...]], worktree: str = "") -> list[str] | None:
    """What a rule finds in a call, by its first case that matches; None when none does."""
    for case in rule.when:
        found = _case(case, call, places, worktree)
        if found is not None:
            return found
    return None


def judge(book: Book, call: Call, worktree: str = "", given: Mapping[str, Sequence[str]] | None = None) -> Held | None:
    """What the rules that are on hold against a call: a rule that refuses before one that holds, else the first
    in order (the built-in rules, the person's, the project's, the repository's). `worktree` is the place the work
    is done in; `given` adds entries to places by name. None: the call is the levels' to judge."""
    places = {name: tuple(entries) for name, entries in book.places.items()}
    places[WORKTREE] = (str(worktree),) if worktree else ()
    for name, entries in (given or {}).items():
        places[name] = tuple(dict.fromkeys([*places.get(name, ()), *entries]))
    hits = [(rule, found) for rule in book.rules if book.is_on(rule) for found in [matches(rule, call, places, worktree)] if found is not None]
    if not hits:
        return None
    rule, found = next((hit for hit in hits if hit[0].then == REFUSE), hits[0])
    return Held(rule.id, tuple(found), rule.sentence, rule.then, tuple(r.id for r, _ in hits if r.id != rule.id))


def check(kind: str, files: Sequence[str], worktree: str, commands: Sequence[str] = (), read: str = "") -> Held | None:
    """What the built-in rules hold against a call. `read` is what the session read so far in the agent tools' place."""
    return judge(built_in(), Call(kind, tuple(files), tuple(commands), (), {CONFIG: read}), worktree)


# --- rules files ---------------------------------------------------------------------------------------------------


def _strings(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
        raise RulesError(f"{where} is to be a list of words, not empty")
    return tuple(v.strip() for v in value)


def _rule(raw: object, where: str, source: str, applies: str, names: set[str]) -> Rule:
    if not isinstance(raw, dict):
        raise RulesError(f"{where} is to be an object")
    extra = sorted(set(raw) - set(RULE_KEYS))
    if extra:
        raise RulesError(f"{where} has {', '.join(extra)}; a rule takes {', '.join(RULE_KEYS)}")
    ident = raw.get("id")
    if not isinstance(ident, str) or not ID.fullmatch(ident):
        raise RulesError(f"{where}: `id` is to be small letters, digits and dashes")
    where = f"{source}: the rule `{ident}`"
    sentence = raw.get("sentence")
    if not isinstance(sentence, str) or not sentence.strip() or len(sentence) > 300:
        raise RulesError(f"{where}: `sentence` is to be one sentence a person reads")
    if raw.get("then") not in (HOLD, REFUSE):
        raise RulesError(f'{where}: `then` is to be "{HOLD}" or "{REFUSE}"')
    if raw.get("applies", applies) != applies:
        raise RulesError(f'{where}: a rule in this file applies to "{applies}"')
    if not isinstance(raw.get("on", True), bool):
        raise RulesError(f"{where}: `on` is to be true or false")
    when = raw.get("when")
    if not isinstance(when, list) or not when:
        raise RulesError(f"{where}: `when` is to be a list of cases, not empty")
    cases = []
    for case in when:
        if not isinstance(case, dict) or not case:
            raise RulesError(f"{where}: each case of `when` is to be an object with one test or more")
        unknown = sorted(set(case) - set(PLACE_TESTS) - set(WORD_TESTS))
        if unknown:
            raise RulesError(f"{where}: {', '.join(unknown)} is not a test; the tests are {', '.join(PLACE_TESTS + WORD_TESTS)}")
        checked = {test: _strings(value, f"{where}: `{test}`") for test, value in case.items()}
        for test in PLACE_TESTS:
            missing = [p for p in checked.get(test, ()) if p not in names]
            if missing:
                raise RulesError(f"{where}: `{test}` names {', '.join(missing)}, which is no place defined")
        if set(checked) <= {"kinds_except"}:
            raise RulesError(f"{where}: a case with `kinds_except` alone would match nearly every call")
        cases.append(checked)
    return Rule(ident, sentence.strip(), tuple(cases), raw["then"], applies, raw.get("on", True), source)


def parse(data: object, source: str, scope: str, known: Mapping[str, tuple[str, ...]] | None = None) -> tuple[list[Rule], dict[str, tuple[str, ...]], dict[str, bool]]:
    """The rules, places and switches of one rules file, checked. `scope` is where it lives (`person`, `project`,
    `repository`); `known` the places defined before it. A file may add places and rules, never take any away."""
    if not isinstance(data, dict):
        raise RulesError(f"{source} is to hold one object")
    if data.get("guard") != FORMAT:
        raise RulesError(f'{source} is to say `"guard": {FORMAT}`, the version of the format it is written in')
    extra = sorted(set(data) - set(FILE_KEYS[scope]))
    if extra:
        hint = ": switches are kept beside Host's data, never in a repository, where an agent can write" if scope == REPOSITORY and "switches" in extra else ""
        raise RulesError(f"{source} has {', '.join(extra)}, which a rules file of its kind does not take{hint}")
    given_places, given_rules, switches = data.get("places", {}), data.get("rules", []), data.get("switches", {})
    if not isinstance(given_places, dict):
        raise RulesError(f"{source}: `places` is to be an object")
    if not isinstance(given_rules, list):
        raise RulesError(f"{source}: `rules` is to be a list")
    if not isinstance(switches, dict) or not all(isinstance(v, bool) for v in switches.values()):
        raise RulesError(f"{source}: `switches` is to map rule ids to true or false")
    places: dict[str, tuple[str, ...]] = {}
    for name, entries in given_places.items():
        if not ID.fullmatch(str(name)) or name == WORKTREE:
            raise RulesError(f"{source}: the place `{name}` is to be named in small letters, digits and dashes, and not `{WORKTREE}`, which whoever asks gives")
        places[name] = _strings(entries, f"{source}: the place `{name}`")
    names = {*(known or {}), *places, WORKTREE}
    applies = PERSON if scope == PERSON else PROJECT
    rules = [_rule(raw, f"{source}: rule {n}", source, applies, names) for n, raw in enumerate(given_rules, 1)]
    return rules, places, dict(switches)


@lru_cache(maxsize=1)
def built_in() -> Book:
    """Guard's own rules, read from `BUILT_IN` the way a person's file is read."""
    rules, places, _ = parse(json.loads(BUILT_IN), "the built-in rules", PERSON)
    return Book(tuple(rules), places)


def person_file(home: Path) -> Path:
    """The person's own rules and switches, for every project."""
    return Path(home) / "rules.json"


def project_file(home: Path, project: Path) -> Path:
    """One project's rules and switches, beside Host's data, by the project's folder."""
    where = Path(project).expanduser().resolve()
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", where.name).strip("-")[:40] or "project"
    return Path(home) / "projects" / f"{slug}-{hashlib.sha256(str(where).encode()).hexdigest()[:12]}.json"


def repository_file(project: Path) -> Path:
    """Rules a person put in the repository itself: they may add rules and places, never switch one."""
    return Path(project) / ".keika" / "guard.json"


def _read(path: Path) -> object | None:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise RulesError(f"{path} cannot be read: {exc.strerror or exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RulesError(f"{path} is not JSON: {exc.msg} at line {exc.lineno}") from exc


def load(home: Path | None, project: Path | None = None) -> Book:
    """The rules in force for a project: the built-in ones, then the person's (`home/rules.json`), the project's
    (`home/projects/...`) and the repository's (`.keika/guard.json`), each read where it exists. A rule's id is
    its own: no file takes the id of a rule before it. Places only grow."""
    base = built_in()
    rules, places = list(base.rules), {k: tuple(v) for k, v in base.places.items()}
    person: dict[str, bool] = {}
    ours: dict[str, bool] = {}
    read: list[str] = []
    found = [(person_file(home), PERSON)] if home is not None else []
    if project is not None:
        found += [(project_file(home, project), PROJECT)] if home is not None else []
        found.append((repository_file(project), REPOSITORY))
    for path, scope in found:
        data = _read(path)
        if data is None:
            continue
        more, added, switches = parse(data, str(path), scope, places)
        for rule in more:
            if any(r.id == rule.id for r in rules):
                raise RulesError(f"{path}: the rule `{rule.id}` is already defined; a rule is switched off, never replaced: give yours an id of its own")
            rules.append(rule)
        for name, entries in added.items():
            places[name] = tuple(dict.fromkeys([*places.get(name, ()), *entries]))
        (person if scope == PERSON else ours).update(switches)
        read.append(str(path))
    return Book(tuple(rules), places, person, ours, tuple(read))


def switch(path: Path, ident: str, on: bool, scope: str = PERSON, known: Mapping[str, tuple[str, ...]] | None = None, project: Path | None = None) -> Path:
    """Set one rule's switch in a person's or a project's rules file, keeping everything else in it; the file is
    checked before it is written, and written whole or not at all."""
    if scope == REPOSITORY:
        raise RulesError("a repository's rules file holds no switch: an agent can write there")
    path = Path(path)
    data = _read(path)
    data = {"guard": FORMAT, **({"project": str(project)} if scope == PROJECT and project is not None else {})} if data is None else data
    if not isinstance(data, dict):
        raise RulesError(f"{path} is to hold one object")
    data["switches"] = {**(data.get("switches") if isinstance(data.get("switches"), dict) else {}), ident: on}
    parse(data, str(path), scope, known)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fresh.replace(path)
    return path


# --- another guard on the same path --------------------------------------------------------------------------------

GROUP = "keika.guards"  # the entry point group by which another package's guard joins
Joined = Callable[[dict], "Mapping | None"]


def joined(group: str = GROUP) -> list[tuple[str, Joined]]:
    """The guards other packages declare under the entry point group, by name, in the order of their names. One that
    cannot be loaded is kept as one that fails, so that it holds every call rather than leave it to the levels."""
    from importlib import metadata

    found: list[tuple[str, Joined]] = []
    for point in sorted(metadata.entry_points(group=group), key=lambda p: p.name):
        try:
            judge_ = point.load()
        except Exception as exc:  # noqa: BLE001 - a guard that cannot be loaded holds, it is never left out quietly
            judge_ = _failed(exc)
        found.append((point.name, judge_ if callable(judge_) else _failed(TypeError(f"{point.value} is not callable"))))
    return found


def _failed(exc: Exception) -> Joined:
    def judge_(_call: dict) -> Mapping:
        raise exc

    return judge_


def plain_call(call: Call, worktree: str, **about: str) -> dict:
    """A call as another guard is shown it: plain data, the same fields as `keika guard check` takes."""
    return {"kind": call.kind, "files": list(call.files), "commands": list(call.commands), "hosts": list(call.hosts), "worktree": worktree, **about}


def ask_joined(guards: Sequence[tuple[str, Joined]], shown: dict) -> list[Held]:
    """What each joined guard says of a call, as Held; nothing for one that says nothing. A guard may hold or refuse,
    never let a call run. One that fails, or answers what cannot be read, holds the call for the person."""
    found: list[Held] = []
    for name, judge_ in guards:
        try:
            said = judge_(dict(shown))
        except Exception as exc:  # noqa: BLE001 - its failure is the person's to see, and the call waits for them
            found.append(Held(name, (), f"The guard `{name}` failed ({type(exc).__name__}: {exc}); the call is put to you.", HOLD))
            continue
        if said is None:
            continue
        then = said.get("then") if isinstance(said, Mapping) else None
        sentence = said.get("sentence") if isinstance(said, Mapping) else None
        if then not in (HOLD, REFUSE) or not isinstance(sentence, str) or not sentence.strip():
            found.append(Held(name, (), f"The guard `{name}` answered what Host cannot read; the call is put to you.", HOLD))
            continue
        rule = said.get("rule") if isinstance(said.get("rule"), str) and ID.fullmatch(said["rule"]) else None
        items = said.get("found") if isinstance(said.get("found"), list) else []
        found.append(Held(f"{name}/{rule}" if rule else name, tuple(str(f) for f in items[:20]), sentence.strip()[:300], then))
    return found


def strongest(found: Sequence[Held | None]) -> Held | None:
    """Of several verdicts on one call, the one that stands: a refusal before a hold, else the first; the others
    named as also matched."""
    found = [h for h in found if h is not None]
    if not found:
        return None
    first = next((h for h in found if h.then == REFUSE), found[0])
    also = tuple(dict.fromkeys([*first.also, *(h.rule for h in found if h is not first), *(a for h in found if h is not first for a in h.also)]))
    return Held(first.rule, first.found, first.said, first.then, tuple(a for a in also if a != first.rule))
