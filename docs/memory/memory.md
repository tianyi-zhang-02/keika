# Memory

> Imported component reference. The [unified plugin scope](../design/unified-plugin.md) defines the supported release; historical desktop, model gateway and agent-host integrations below are not required or shipped.

What was learned while working on code, kept on this machine for every agent and model, each entry with its source.
This page is the design and the state of `keika-memory`; [design.md in keika-desk](https://github.com/tianyi-zhang-02/keika-desk/blob/main/docs/design.md)
is the whole of Keika it belongs to.

```text
                 the person's ─────────────── every project
                      │
   module "web" ──────┼──────────── a, b        (the engine's `keika projects` says which)
                      │
   a's own ── b's own ┴── c's own   each project, in every checkout and worktree of it
```

## Three levels

| Level | Whose | Who has it |
|---|---|---|
| `project` | one project's own | that project, in every checkout of it: an agent in a worktree has its project's memory |
| `module` | a module's | every project the engine puts in that module, for as long as it is there |
| `person` | the person's | every project |

A project is a checkout, named by its directory; a worktree is the project it was made from, unless the engine lists
the worktree as a project of its own. The modules are the engine's: Memory reads `projects.json`, the list
`keika projects` writes, and never writes it. Moving a project to another module changes which module's entries it
has, the next time it is read, and nothing of its own. A project the engine does not list keeps its own entries and
has the person's.

## An entry

One or a few sentences (2000 characters at most) of one kind:

| Kind | |
|---|---|
| `convention` | how things are done here |
| `decision` | a choice that was made, and why |
| `fact` | how the code is |
| `lesson` | what went wrong once, and how to avoid it |
| `preference` | how the person wants the work done |
| `reference` | where something is found outside the code |

Every entry carries its source, and nothing is kept without one:

| | |
|---|---|
| `agent` | who wrote this version: `person`, or the agent (`claude`, `codex`, ...), as the system recorded it |
| `model`, `session` | the agent's model and session; the person's entries have neither |
| `via` | how it came: the command line, the page, a hook, the memory tools, a transcript (confirmed by the person), an import |
| `from` | for an entry confirmed from the waiting list: the span of the transcript it was drawn from, the model that drafted it, and whether the person edited it |
| `project`, `checkout` | the project it was written in, and the checkout (a worktree perhaps) where its files were read |
| `commit` | what that checkout was at |
| `files` | the files it rests on: a whole file, or a range of lines kept with a fingerprint of their text |

## Whether it still holds

Read from the code as it is now, every time it is asked; never kept.

| State | When | Given to an agent |
|---|---|---|
| `holds` | every file it rests on is there with the text of its lines, and its commit is in the history | yes |
| `changed` | a range it rests on is no longer found as it was: the code it speaks of was edited | yes, with the warning |
| `gone` | a file it rests on is gone, its commit is no longer on any branch or tag nor under what is checked out, or the checkout and its project are both gone | no |

Lines that moved are found again by their text, so an edit above them changes nothing. The commit counts only for an
entry that rests on files: a preference rests on no code, and stays when the branch it was written on is deleted.
`keika memory correct ID`, with nothing else given, anchors an entry to the code as it is now: the same text, its
ranges where they are now, the commit checked out now.

## Off until switched on, project by project

Each project has its own switch, and the projects are independent of each other: memory can be on in one and off in
the one beside it.

| `keika memory` in a project | Agents at work in it | The person |
|---|---|---|
| `off` (the start) | are given nothing and write nothing | reads, adds, corrects and forgets |
| `use` | read it | the same |
| `learn`, *use and learn* | read it and write to it | the same |

The module's entries and the person's have no switch of their own: they follow the project they are read from or
written in. An agent in a project that is off is given none of them; an agent in a project set to use is given them
too. Every switch is a row of the audit with the project it was for, and a project's audit shows its own switches
only. Which of the three a session gets is chosen per session where an agent is hosted (keika-host), within what the
project's switch allows. A switch kept for the whole machine, as before this version, is not read: every project starts
off.

## Who writes

Who wrote an entry is never what the writer says of itself.

| Way in | Who | Taken |
|---|---|---|
| the command line, the page | the person | always |
| a hook | an agent, named by the hook's host and session; what it taught goes to the waiting list | only in a project set to use and learn |
| the memory tools | an agent, named by the client as it named itself to `keika mcp` and the session its call carries | only in a project set to use and learn; at the person's level, to the waiting list |
| the waiting list | what a model drew from an agent's transcript, confirmed by the person | when the person confirms it |

There is no option for an agent to name itself on the command line, nor an argument of the tools that is read as its
name. Through the hooks, what an agent's session taught goes into the waiting list (below), never straight into memory.

## Waiting for you

What an agent's session taught is drawn by the model served on this machine, and waits for the person: nothing of it
is written to memory, or given to an agent, until the person confirms it.

```text
 transcript ──▶ keika memory distill ──▶ the door ──▶ the model served here
 (lines a-b)                                              │ candidates, each with where it came from
                                                          ▼
                     Waiting for you ──▶ confirm (as it is, or edited) ──▶ an entry, via `transcript`
                                    └──▶ reject ──▶ not kept; its fingerprint stops it being proposed again
```

`keika memory distill TRANSCRIPT` reads a transcript as the agents write them (Claude Code's and Codex's, one JSON
object a line, or plain text): the person's messages and the agent's text, never tool calls, their output or
thinking. A reading goes on from where the last reading of the same file stopped, while the text up to there is
unchanged; a part longer than the model is given at once (`--chars`, 12000 characters) is read from its end, and how
many lines were left out is said.

**The door, and only the model served here.** The model is asked through the door (keika-door; `KEIKA_DOOR` or
`--door`, `http://127.0.0.1:8766` by default), never another address: one on another machine is refused. The door's
state is read first, and nothing is asked when it does not answer, serves no model here, or is pinned to a source's
model, since the door cannot tell a runtime on this machine from a relay to a paid API. The request names the model
`here`, at temperature 0, with thinking turned off for a model that thinks first (others ignore it), and says the
project and the agent's session, as the door asks, so that the record joins the call to them. It costs nothing.

**What is left out**, and said: what the project already has (an entry of its three levels, or a candidate waiting
or confirmed), what was rejected before (in the project, or as the person's own anywhere), the same said twice in one
answer, a kind that is none of the six, a question, a long turn of the session copied whole, and anything that looks
like a key, a token or a password, which is not said back either. Files a candidate names are kept only when the
project has them, with the lines it names.

| A candidate | |
|---|---|
| waiting | in the list the panel shows first, and `keika memory waiting` |
| confirmed | written as an entry with `via: transcript`: the agent, its model and session as the transcript says them; the files where they are now; `from` the span and the drafting model. The candidate keeps where it came from and nothing of what it said |
| rejected | not written; what it said is overwritten, and its fingerprint (the text without case, spacing or a final stop) is kept so that it is not proposed again |

Every proposal, confirmation and rejection is a row of the audit. By hand, the person reads any transcript whatever
the switch says, since nothing is written until they confirm. Through the hooks, only in a project set to use and
learn (next section).

### Through the hooks

```text
 agent stops, or its host is about to compact ──▶ keika hook ──▶ memory's listener: stop or compact? a transcript?
                                                     │                                 the project set to learn?
            the host's answer, unchanged ◀───────────┘                                 └──▶ a process of its own
                                                                                              └──▶ distill ──▶ Waiting for you
```

`keika hook` hands every event to the packages listening in the `keika.hooks` group, with the host, the kind of event,
the session, the project's root and the transcript's path as the host sent it. Memory's listener only decides, from
the event, the engine's list and the project's switch, whether there is anything to do: a `stop` or a `compact` (before
the host compacts the conversation, while the transcript is still whole), with a transcript, in a project set to use
and learn. When there is, it starts the reading as a process of its own and returns: the hook answers the host at once
(0.34 s with the real hook), and a listener never prints.

The reading is the same as by hand, with three differences. The agent and the session recorded are the hook's host and
the session it named, never what the transcript or the agent says of itself, and the audit has the host as the writer,
through `hook`. Only Claude Code's and Codex's transcripts are read; any other, or one that is gone, is left alone. At a
`stop`, less than 400 characters said since the last reading are left to add up, so that a short turn costs no call;
before a compaction, whatever is new is read. One process at a time reads a transcript.

Each reading's outcome is one line of `learn.log` in Memory's directory: when, whose session, which project, at which
moment, what came of it (lines read and how many proposed, nothing new, the door not answering, the switch not set to
learn), and nothing of what was said. `keika memory status` and the panel show the project's last.

Checked against a real door on scratch homes and ports, with two models on this machine: a 0.5B coding model, which
quotes the session rather than drawing from it (the quotes and its question were left out), and a 9B model, which drew
three candidates from a made-up session in about four seconds: a decision on `src/settings.py`, the person's
preference, and a fact about the tests. A larger model drafts better; which one is served is the door's.

## The memory tools

Every agent reads and writes memory through the same two tools, served by `keika mcp` after keika's own (the
`keika.tools` entry point), in whichever host runs it.

| Tool | Does | Declared |
|---|---|---|
| `memory_recall` | what the project has at its three levels, newest first, each entry with its id, whose it is and the files it rests on; an entry whose lines changed says so and asks the agent to check the code. `kind` and `query` narrow it; 50 at most | read-only |
| `memory_write` | `text`, `kind`, `level`, `files`: the project's own (the default) or its module's, written at once; the person's level waits for the person | writes |

| While the project is | `memory_recall` | `memory_write` |
|---|---|---|
| off | nothing, and says memory is off | refused |
| use | what holds or changed; never what is gone, never what waits | refused |
| use and learn | the same | taken |

Who wrote is the client's name for itself in `initialize` (`claude-code`, `codex-mcp-client`, ...; `mcp-client` when it
gave none), and the session and model when the call's `_meta` carries them under a key that names them. A write that
says what the project already has is answered with the entry that has it, and nothing is written; one that looks like
it holds a key is refused; a file the project does not have is refused. Every write is a row of the audit, through
`tools`, with the client as the writer.

Checked through the real `keika mcp` over standard input and output, as a host speaks to it: the two tools listed after
keika's own, a write recorded as `claude-code` with the session its `_meta` carried, a write at the person's level
waiting for the person, and the recall.

## What the agents already keep, and what goes back to them

**Import, read only.** `keika memory import` offers what Claude Code and Codex already keep for the project, item by
item, each with the file and lines it comes from. Their files are read and never written, and nothing is ticked.

| Agent | Read | Offered as |
|---|---|---|
| Claude Code | its memory of the project and of each directory above it under the person's home (`~/.claude/projects/<the directory>/memory/*.md`, each file one memory with its `type`; `MEMORY.md`, an index, is not one) | `user`, `feedback`: a preference, the person's; `project`: a fact, the project's; `reference`: a reference, the project's. A memory longer than an entry (2000 characters) is offered as its own description |
| Claude Code | `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md` of the checkout; `~/.claude/CLAUDE.md` | each list item or paragraph (never a heading, code or a table): a convention, the project's; from the person's own file, a preference, the person's |
| Codex | `AGENTS.md`, `AGENTS.override.md` of the checkout; `~/.codex/AGENTS.md`; the markdown of its memories (`memories`, `memories_v2`) when there is any | the same |

`CLAUDE_CONFIG_DIR` and `CODEX_HOME` move the two directories, as they do for the agents. An item is `new`, `in memory`
(memory says it already: shown, not taken again), `forgotten` (taken once, then forgotten: it can be taken again) or
`too long`; one that looks like it holds a key is not offered at all. `keika memory import --take ID ID` takes the ones
named, merge only: each becomes an entry through `import` with the agent whose file it was, and `from` the span of the
file and its fingerprint as it was read; nothing in memory is changed. On the page, the same list with a box for each,
none ticked, and *Import the ticked*.

**Projection, a preview.** `keika memory projection [--into claude|agents]` shows what the project remembers as a
section of `CLAUDE.md` or `AGENTS.md`, between two markers, and the change it would make to the file: added at its end,
or replaced where it already is. The section has the project's own entries and its module's that hold; never the
person's, since a repository is shared, nor one whose code changed. Nothing is written into a repository; the page
shows the same preview. What the section says is not offered back by the import.

Checked read only against this machine's real folders, for one project, with a scratch store: 40 items offered in 23
ms (21 from Claude Code's memory of the directory above the project, 15 from Codex's `AGENTS.md`; 18 as their
descriptions), none that looks like a key, every one of the 795 files read the same afterwards, and no store made.

## Versions, forgetting, the audit

A correction is a new entry that replaces the old one. The old one stays, marked with what replaced it, and is never
given to an agent: `--replaced` lists it, `show` lists every version. Forgetting removes the entry and every version of
it, and the store overwrites what they said (SQLite's secure delete, and its log of writes truncated). Only the person
forgets.

Every write is a row of the audit: what was added, corrected, forgotten, and every switch, with when, by whom and
through what. A forgotten entry's row keeps its id, its kind and its level, and nothing of what it said.

## The command

| | |
|---|---|
| `keika memory [list]` | what this project has, by level, each entry with its source and whether it holds; `--level`, `--kind`, `--replaced`, `--project PATH` |
| `keika memory show ID` | one entry: what it says, its source, where each range is now, its versions |
| `keika memory add TEXT --kind KIND` | write one: this project's own, or `--level module` / `--level person`; `--file path:10-20` for each file it rests on |
| `keika memory correct ID [TEXT]` | a new version; `--kind`, `--file`, `--no-files`; with nothing else, anchored to the code now |
| `keika memory forget ID` | the whole id; removes every version |
| `keika memory audit` | every write that touched what this project has, newest first; `--everywhere` |
| `keika memory waiting` | what waits for the person in this project, oldest first, each with where it came from |
| `keika memory distill TRANSCRIPT` | the model served here reads a transcript and proposes; `--again` reads from the start, `--chars N`, `--door URL`, `--timeout S` |
| `keika memory confirm ID [TEXT]` | write a candidate as an entry: as it is, or with `TEXT`, `--kind`, `--level` as the person sets them |
| `keika memory reject ID` | leave a candidate out: not kept, and not proposed again |
| `keika memory import [--take ID …]` | what Claude Code and Codex keep, offered item by item, none taken unless named; `--take` takes them, merge only |
| `keika memory projection [--into claude\|agents]` | the section `CLAUDE.md` or `AGENTS.md` would have, and the change: a preview |
| `keika memory status` | this project's switch and the projects switched on elsewhere, its module and what it shares, what waits, how much the store holds |
| `keika memory off`, `use`, `learn` | this project's switch |

`--format json` gives each as the object a page or a program reads. An id may be given by its start (four characters
or more) everywhere but `forget`. A refusal is one line on standard error and exit 2.

## On the page

The `memory` panel (`keika.panels`, order 40) is a section of the page of `keika app`, hosted by keika-review. It is
there while memory is on in the project, while the project has an entry, or while something waits for the person;
off and empty, it is not. What waits comes first: each candidate with its kind, whose it would be, where it came from
(the agent's session, the lines of its transcript, the agent's model, the model that drafted it, when), the files it
rests on, and *Confirm*, *Edit* (its text, kind and level, then *Confirm as edited*) and *Reject*.

```text
 Memory: 4 entries for demo
 Agents at work here read memory and write nothing to it. It is in the module demo-module.
 ┌ Waiting for you 2 ───────────────────────────────────────────────────────────────────────────┐
 │ Tests need DEMO_HOME set to a temporary directory.                                            │
 │ [fact] [this project] 3d3f0978 · from claude's session …, lines 1-6 of s.jsonl · drafted by … │
 │ [Confirm] ▸ Edit [Reject]                                                                     │
 └───────────────────────────────────────────────────────────────────────────────────────────────┘
 (All 4) (Convention 1) (Decision 1) (Fact 1) (Lesson 0) (Preference 1) (Reference 0) (Replaced 0) (Audit 5)
 ─────────────────────────────────────────────────────────────────────────────────────────────
 save() writes the whole file at once; a partial write is never kept.
 [fact] [this project] 6cb8e2d1 · you · 2026-12-02 21:08 · at 9cab6736 · rests on src/settings.py:7-9
 ▸ Correct  ▸ Forget
```

| Tab | Shows |
|---|---|
| All, and one per kind with its count | the entries of now, each with its source and, when it does not hold, why; a kind's tab opens with its sentence |
| Replaced | what a newer entry replaced, each linked to what replaced it; never given to agents |
| Audit | the writes that touched what this project has, newest first, and every switch |

The tabs are radio buttons and labels: the section reads the same with scripts off. Below them, *Add an entry* and
the switch, a row with one control. Every form is a plain form: the shell puts the page's token into it and keeps the
door (only this service's own page, with its token, or a program on this machine).

| Address | Does |
|---|---|
| `GET /memory.json` | the object the section is drawn from: the listing of `keika memory --format json` with the versions replaced, `audit` and `store`; `kind`, `level` narrow it |
| `POST /memory/add` | `text`, `kind`, `level`, `files` (one a line) |
| `POST /memory/correct` | `id`, `text`, `kind` |
| `POST /memory/forget` | `id`, whole |
| `POST /memory/confirm` | `id`, and `text`, `kind`, `level` as the person changed them |
| `POST /memory/reject` | `id` |
| `POST /memory/import` | `take`, one or more ids |
| `POST /memory/switch` | `to`: off, use, learn, for this project |

A form (with `back`) is answered with the page it came from; a refusal with one sentence and a link back. A program
posting JSON gets the entry as JSON. What is written here is the person's, through the page (`via: panel`).

## Where it keeps things

`memory.db` (SQLite: the entries, their versions, what waits and what was decided, where each transcript's reading
stopped, the audit) and `settings.json` (each project's switch), in
`~/Library/Application Support/keika-memory` on macOS, `%LOCALAPPDATA%\keika-memory` on Windows, and
`$XDG_DATA_HOME/keika-memory` elsewhere. `KEIKA_MEMORY_HOME` moves both. Nothing is written into a repository, and
reading writes nothing: a store is made by the first write. The list of projects is read where the engine keeps it,
which `KEIKA_DESK_HOME` moves.

## How it carries over

Memory is one of the pieces of Keika carried into other software as designs and record formats, not code. What
carries is the shape of the record, which names nothing of code where it costs nothing:

| | Here | Elsewhere |
|---|---|---|
| a source | a span of a thing at a version | the same |
| the thing | a file of a checkout, or a transcript | a song, or a session's log |
| the span | lines, with a fingerprint of their text | bars, with a fingerprint of their notes |
| the version | a commit, or the fingerprint of the transcript up to the span | a snapshot |
| holds / changed / gone | the span found as it was / found edited / its thing or version gone | the same |
| the waiting list | a model proposes, the person confirms, edits or rejects; a rejection is remembered | the same |

## Where it stands

| Slice | State |
|---|---|
| 1. The store and `keika memory` | built: the three levels, the source on every entry, holds/changed/gone, versions, forgetting, the audit, the switch |
| 2. A panel on the page, through `keika.panels` | built: entries as tabs by kind with counts, what replaced what, the audit; add, correct, forget and the switch through the page's door |
| 3. Learning: what a model draws from a transcript waits for the person | built: the switch per project, agents written only through the system's ways, the waiting list, `keika memory distill` through the door, and the `keika.hooks` listener feeding the list at a stop and before a compaction (with a keika that hands listeners the transcript) |
| 4. Every agent reads through the same MCP tools | built: `memory_recall` and `memory_write` through the `keika.tools` seam of the open `keika` |
| 5. Import, read only, and a projection into the files each agent reads | built: `keika memory import` (nothing ticked, merge only, each item with its file and lines) and `keika memory projection` (a preview; writing it into a repository waits for the person's word, and is not built) |

Checked by the suite with fixtures only (repositories and transcripts made up in a temporary directory, the engine's
list written there, a stand-in for the door on a loopback port: no model runs in the suite), and by hand against the
engine's real list of projects, read only, with a store of its own, against a real door with a model served on this
machine, and through the real `keika hook` of a keika that hands listeners the transcript, on scratch homes and ports. The panel is
also hosted on the real service by the suite when keika-review is installed or `KEIKA_REVIEW` names its checkout
(its page, its JSON, its forms through the door with and without the token), and was used in a browser on a scratch
`keika app`: a kind's tab, a form posted from the page, the audit.
