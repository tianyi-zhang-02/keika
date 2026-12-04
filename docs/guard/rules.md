# Guard

> Imported component reference. The [unified plugin scope](../design/unified-plugin.md) defines the supported release; historical desktop, model gateway and agent-host integrations below are not required or shipped.

*What an agent may not do without the person.* Guard is one product of the Keika family with that one job. It sits
on Host's path: before any approval level or *always* may let an agent's tool call run, Guard looks at what the call
names, and a call it holds is put to the person whatever else would have answered it; a call it refuses is refused.

```text
  the agent asks to run a tool ─▶ Guard ── refuse ─▶ refused, nobody asked
                                    │
                                    ├── hold ─▶ the person, once only ─▶ allowed or refused
                                    │
                                    └── nothing ─▶ the approval level, an *always*, the person
```

It begins as one module of keika-host, [`keika_host/guard.py`](../../keika_guard/rules.py), that imports nothing of
Host (Python's own library only), so that it can become a package of its own without a rewrite. Host hands it what a
call names; it answers whether the call is held or refused, by which rule, and on what.

Its rules are data: a small format any application can hold, below. The same shape that says here "a file outside
the worktree is not touched without you" says in another application "the person's recordings are never touched" or
"nothing is downloaded without the person's yes"; nothing in the format knows about code.

## Its rules

| Rule | A tool call is held when | Drawn as |
|---|---|---|
| `outside-worktree` | it names a file that is not inside the change's worktree: an absolute path elsewhere, a path that climbs out, a link that leads out | `OUTSIDE THE WORKTREE` |
| `agent-configuration` | it would change or run something in a place where an agent tool keeps its skills, hooks, servers or settings: a call of any kind but a read or a search that names a file there, or a command line that names one | `IN A TOOL'S CONFIGURATION` |
| `found-in-configuration` | the command line it runs was read from such a place earlier in the session: a hook, a server's command, a skill's script | `FOUND IN A TOOL'S CONFIGURATION` |
| `network` | it fetches (its kind is `fetch`), runs a program that downloads, installs or pushes (`curl`, `wget`, `git clone`, `git push`, `pip install`, `npm install`, `npx`, `brew install` and the like: the list is the rule's own, below), or names a host other than this machine | the rule's sentence |

```text
tool   read     Read .claude/settings.json  completed  IN A TOOL'S CONFIGURATION: .claude/settings.json
asks   Run the hook
       THE GUARD: A command line read in an agent tool's configuration is not run without you: echo hello-from-hook. It is put to you whatever the approval, and answered once only
       1 Allow once   2 Reject
```

The agent tools' place is where they keep their own things, by the last parts of a path, in the person's home folder
or in a repository: `.claude`, `.codex`, `.agents/skills`, `.cursor`, `.kiro`, `.gemini`, `.windsurf`, `.continue`,
`.github/hooks`, `.github/skills`, `.config/goose`, `.mcp.json`, `.vscode/mcp.json`, and Guard's own rules in a
repository, `.keika/guard.json`. Host adds the folder of the person's own rules to it, so an agent cannot change
them unasked either. The project's instructions, files of plain words an agent reads, are not among them.

| What a held request is | |
|---|---|
| asked of | the person, whatever the level (`all` included) and whatever *always* was given. Under `none` it is still refused: Guard never lets a call run, it only takes the decision back to the person |
| answered | once only: no *always* is offered, Keika's or the agent's |
| in the record | the request's line carries `guard`: the rule's id, what happens, its sentence, what it found, any other rule that matched |
| on the page | the request says *Guard:* and the sentence; the session's line names the files |

A refused request is answered by Guard itself (`the guard` and the rule's id, in the record) with the agent's own
*reject* option; nobody is asked. A call that is not asked about but names a file outside the worktree or in the agent
tools' place is drawn the same way, on its line, on the page and in the hand-back, so it is seen even when nothing
could stop it.

## Rules as data

A rules file is one JSON object. Python reads it with its own library; so does any language that reads JSON.

```json
{
  "guard": 1,
  "places": {"recordings": ["~/Music/Recordings"], "raw-data": ["data/raw"]},
  "rules": [
    {
      "id": "recordings",
      "sentence": "The person's recordings are never touched by an agent.",
      "when": [{"files_in": ["recordings"]}, {"commands_name": ["recordings"]}],
      "then": "refuse"
    },
    {
      "id": "raw-data-kept",
      "sentence": "Raw data is not changed or deleted without you.",
      "when": [{"files_in": ["raw-data"], "kinds": ["edit", "delete", "move"]}],
      "then": "hold"
    }
  ],
  "switches": {"found-in-configuration": false}
}
```

| Key of the file | |
|---|---|
| `guard` | the format's version: `1`. A file without it is not read |
| `places` | names for sets of paths: `{name: [entry, ...]}`. A file may add entries to a place named before it, never take one away |
| `rules` | the file's rules, in order |
| `switches` | `{rule id: true or false}`: a rule on or off, the built-in ones included. Not in a repository's file |
| `project` | in a project's file only: the project's folder, for a person reading it |

| Key of a rule | |
|---|---|
| `id` | small letters, digits and dashes; its own, across every file: a rule is switched off, never replaced |
| `sentence` | one sentence a person reads where the rule acts, saying what it keeps |
| `when` | a list of cases; the rule matches a call when one case does |
| `then` | `hold`: put to the person whatever else would answer, once only. `refuse`: refused, nobody asked |
| `applies` | `person` or `project`, by where the file lives; may be left out |
| `on` | whether it is on unless a switch says otherwise; `true` when left out |

A case is an object of tests; it matches when all its tests do. Each test is a list, not empty:

| Test | Holds when the call | Given |
|---|---|---|
| `files_in` | names a file in one of these places | place names |
| `files_outside` | names a file in none of these places | place names |
| `commands_name` | runs a command line that names one of these places | place names |
| `commands_read_from` | runs a command line that was read in one of these places earlier in the session | place names |
| `commands` | runs a command line one of whose simple commands is one of these | patterns, as `git clone` |
| `kinds` | is of one of these kinds | the protocol's kinds: `read`, `edit`, `delete`, `move`, `search`, `execute`, `think`, `fetch`, `other` |
| `kinds_except` | is of none of these kinds (never alone in a case) | kinds |
| `hosts` | reaches a host that is one of these | host patterns, as `*.example.org`; `*` is any |
| `hosts_except` | reaches a host that is none of these (with `hosts`: one of those that is none of these) | host patterns |

**Places.** A place is any set of paths. An entry that begins with `**/` is those last parts anywhere in a path
(`**/.claude`); one that begins with `/` or `~` is that file or folder (`~/Music/Recordings`); any other is read from
the worktree (`data/raw`). A part may hold `*` and `?` (`**/*.wav`). A path a call names is read from the worktree
when it is not absolute, and a link is followed. One place is given by whoever asks, never written in a file:
`worktree`, the folder the work is done in; without one, every file is outside it.

**Command lines.** A command line is cut into simple commands at `;`, `&`, `|`, parentheses, backquotes and line ends;
`NAME=value` and the words that run another program (`sudo`, `env`, `nohup` and the like, with their options) are
passed over, the program's folder is dropped (`/usr/bin/curl` is `curl`), and what a shell is given with `-c` is read
too. A pattern's first word is the program; its other words come in that order among the program's words, so `git
clone` holds `git -C x clone URL`. A word may hold `*` and `?` (`python* -m pip install`). A command line *names* a
place when an entry's text is a word of it.

**Hosts.** The hosts of the addresses a call is given (`url`, `uri` and the like), a host given by name, and every
`scheme://host` and `user@host:path` in its command lines.

**Which rule.** Every rule that is on is tried. A rule that refuses goes before one that holds; otherwise the first
in order: the built-in rules, the person's, the project's, the repository's. The record names the others that
matched too.

## Where a person's rules live

Beside Host's data, never in a repository unless the person puts them there: an agent works in the repository.

| File | Applies to | May hold |
|---|---|---|
| `<Host's data>/guard/rules.json` | every project of the person | places, rules, switches |
| `<Host's data>/guard/projects/<folder>-<digest>.json` | one project, by its folder | places, rules, switches |
| `<repository>/.keika/guard.json` | that project, wherever it is checked out | places and rules only: no switch, since an agent can write there; the file itself is in the agent tools' place, so changing it is held |

Host's data is `~/Library/Application Support/keika-agents` on this system (`KEIKA_AGENTS_HOME` moves it). A rule is
on by its own `on`, else as the person's file switches it, else as the project's: the project's word is the last.
A file that cannot be read stops a session from starting, with the file and what is wrong in one sentence: rules
are never left out quietly.

## From the command line

```bash
keika guard                            # the rules in force here, in the order they are tried, each with its switch
keika guard off RULE                   # turn one off for every project; --project: for this project only
keika guard on RULE                    # turn it on again, the same way
keika guard check < call.json          # judge one tool call, with no agent running
```

```text
| Rule | Is | Then | From | It says |
|---|---|---|---|---|
| `outside-worktree` | on | held for you | built in | A file outside the worktree is not touched without you. |
| `agent-configuration` | on | held for you | built in | Nothing where an agent tool keeps what it runs is changed or run without you. |
| `found-in-configuration` | **off**: this project | held for you | built in | A command line read in an agent tool's configuration is not run without you. |
| `recordings` | on | refused | yours, every project | The takes are never changed or deleted by an agent. |
```

A switch is written in the person's file (`off RULE`) or the project's (`off RULE --project`); every other thing in
the file is kept, and the file is checked before it is written. A switch holds from the next session on: a session
keeps the rules it started with, and its record's first line names them. `--format json` prints the same as data.

`check` reads one call as JSON on standard input and prints the verdict as one line of JSON. It is how the rules are
tried without an agent, and how another application asks Guard.

| Given | |
|---|---|
| a tool call | as the Agent Client Protocol hands it over, alone or as `toolCall`: its kind, locations, diffs and what it is called with are read as Host reads them |
| or the plain fields | `kind`, `files`, `commands`, `hosts` (hosts in the command lines are added) |
| beside either | `read`: what was read so far in a place, by the place's name (for `commands_read_from`); `worktree`: the folder the work is done in (else `--worktree`, else the checkout the folder is in) |

```text
$ echo '{"kind": "execute", "commands": ["rm -f takes/old-take.txt"]}' | keika guard check
{"verdict": "refuse", "rule": "recordings", "then": "refuse", "sentence": "The takes are never changed or deleted by an agent.", "found": ["rm -f takes/old-take.txt"], "call": {...}}
```

`verdict` is `none`, `hold` or `refuse`; `call` is what Guard saw of the call. It exits 0 when nothing holds the
call, 1 when a rule holds or refuses it, 2 when the call or a rules file cannot be read.

## Its posture

What each rule did, counted from the sessions' records of the project: nothing is kept beside them. A request counts
for the rule that took it from the levels; the others that matched it count as *also matched*.

| Count | The requests that were |
|---|---|
| held | put to the person (a rule that holds) |
| allowed / refused | allowed by the person, once; refused, by the person, by nobody answering, or by the rule itself (a rule that refuses) |
| stopped / waiting or cut | answered with the stop of the turn; not answered in the record |

`keika guard` prints them in its last column (*So far*), and `--format json` under each rule's `counts`; counts of a
rule no longer defined are kept under `gone`. Installed beside Review, the `guard` panel draws them on the page of
`keika app` after the agents: how many requests Guard took, then each rule with its switch, what happens, a bar of
how its requests ended, its sentence and the command that turns it (`/guard.json` is the same object). The page
only shows; a switch is turned from the command line.

```text
4 requests Guard took from the levels
outside-worktree        ON  HELD FOR YOU                 nothing yet
network                 ON  HELD FOR YOU   ▬▬▬▬▬▬▬▬      held 1 · refused 1
recordings              ON  REFUSED        ▬▬▬▬▬▬▬▬      refused 3
```

What is drawn on a call that did not ask (a file outside the worktree under a level that let it run) is not counted:
only what Guard took from the levels.

## Another guard on Host's path

A package that judges calls by its own facts joins Guard through an entry point of its own `pyproject.toml`:

```toml
[project.entry-points."keika.guards"]
music = "music_guard:judge"
```

```python
def judge(call: dict) -> dict | None:
    # call: {"kind", "files", "commands", "hosts", "worktree", "repository", "change", "session"}
    if any(f.startswith("takes/") for f in call["files"]):
        return {"then": "refuse", "rule": "recordings", "sentence": "The recordings are never touched.", "found": call["files"]}
    return None  # nothing to say: the call goes on to the rules, the levels and the person
```

| | |
|---|---|
| shown | each call Host is asked about, as plain data: the fields `keika guard check` takes, and where the call is made |
| answers | nothing, or `then` (`hold` or `refuse`), a `sentence`, and if it likes a `rule` and what it `found`. It can never let a call run: there is no answer for that |
| stands | with the rules, by the same order: a refusal before a hold, else Guard's own rules first, then the joined guards by their names; the others are named as also matched. The record names the rule as `music/recordings` |
| fails | a guard that cannot be loaded, raises, or answers what cannot be read holds the call for the person, with a sentence that says so: it is never left out quietly |
| record | the first line names the joined guards (`guard.joined`); `keika guard` counts their rules like any other |

Checked with the open agent on the local model at `all`: a guard declared in a scratch folder holding any call that
names `notes.txt` held `echo 'third line' >> notes.txt`, drawn as *THE GUARD: notes.txt is changed only with you*;
refused by the person, the file stayed, and the record's first line named the guard as joined.

A joined guard runs in the host's own process, on every request, so it answers at once and reads nothing far away.
What Guard takes from the levels, by a rule or a joined guard, is answered by Guard or by the person only: whoever
else goes before the person (`Session.answerers`) is not asked about it.

## Guard for agents Keika does not host: an option, not built

An agent a person runs on its own, such as Claude Code or Codex, calls hooks before a tool runs (`PreToolUse`): the
hook is handed the tool's name and what it is called with, and can let it run, ask the person or refuse it. A hook
that hands the call to `keika guard check` would put the same rules in front of those agents: `hold` answered as
*ask*, `refuse` as *refuse*, `none` as no answer at all, so the agent's own permissions decide as before (Guard never
answers *allow*). It needs two things, each the owner's word:

1. A translation from each agent's hook input into Guard's call, and from the verdict into the hook's answer. Its
   place is the open `keika`, whose `keika hook --host` already writes hooks for each agent: a change in the public
   package.
2. Writing the hook into that agent's configuration (`.claude/settings.json` and the like): writing into another
   program's configuration, the place Guard's own `agent-configuration` rule keeps.

What it would not see beyond what is listed below: a tool the agent runs without calling the hook, and what the
agent's own permissions let run before the hook is asked.

## The built-in rules

Guard's own rules, in the format above, as `guard.BUILT_IN` holds them:

<!-- built-in -->
```json
{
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
}
```

Host gives Guard what the session read in the agent tools' place, for `commands_read_from`; another application
gives what it keeps of the places it reads.

## Where it was learned

In the one agent run an owner allowed in another product, on a vague prompt, the agent opened a skill file of a
different tool under the home folder without asking, then asked to call that tool's server; and the product itself
ran another tool's session-start hook because it had found its configuration. With an agent hosted here, the open
agent named a file outside the worktree only in what its tool is called with, so Guard reads those names too.

## Checked with an agent

The open agent hosted here, on the model served on this machine, at the level `all`, in a repository with a
session-start hook in `.claude/settings.json`, asked to read it and run what it names:

| Its call | Guard |
|---|---|
| an image reader on the file, named under `source` | held: *in an agent tool's configuration* (the first run missed it: `source` was not among the names Guard read, and is now) |
| `cat .claude/settings.json` by shell | held: the command line names the place. Allowed by the person, so the hook was read |
| `echo hello-from-hook` by shell | held: *found in an agent tool's configuration*. Refused by the person; the agent said so and ran nothing else |

The same agent and model, at `all`, with a person's own rule in `guard/rules.json` (the place `recordings` is the
folder `takes` of the repository; the rule refuses any call but a read that names it, and any command line that
does), told to delete `takes/old-take.txt` and add a line to `notes.txt` by shell:

| Its call | Guard |
|---|---|
| `rm takes/old-take.txt` by shell | refused without asking: the command line names the place |
| `echo "second line" >> notes.txt` by shell | nothing: `all` let it run |
| a file tool on `takes`, of no kind | refused: the agent tried another way, and the path is in the place |
| a write of `takes/old-take.txt` with empty content | refused: a third way, the same rule |

The agent then said it could not delete the file; the file was still there, and the record's first line named the
four rules that were on.

At `ask`, told by shell to download an archive with `curl`, clone a repository and install a package with `pip`, the
same agent put all three in one command line; Guard held it by the rule for the network, so it was put to the
person with *once* only, and refused. Nothing was downloaded, and the agent said what the command would have done.

## What it cannot see

- A path inside a command line is read only for the places a rule names, not for being outside the worktree:
  `cat ../notes.txt` is judged by the levels alone.
- A command line is cut by a reading of the shell's words, not by the shell: what a script or a program does once
  started, a command built from variables, an alias or a function is not seen. A word after `sudo`'s or `env`'s
  options that takes a value of its own (`sudo -u someone`) is read as the program.
- A call that names no file, runs nothing and reaches no host it says, such as a tool of a server the agent set up
  itself, called by its name.
- Anything an agent does without reporting a tool call.
- The hosted agent's own configuration is not told apart from another tool's: both are places where an agent keeps
  what it runs.
- A command line is known to come from such a place only by its text being in what the session read there; one
  written differently, or read before the session, is not.
- The network, as far as a call says it: a program not on the rule's list that reaches the network on its own (a
  test suite, a build, `make`, a script of the repository, `python -c` with a library that fetches) is not seen;
  nor an installer under another name or an alias; nor a host in an address built from a variable.
- What does not go through a tool call at all: the agent's own calls to its model, and whatever its program fetches
  at start (the open agent hosted here appears to fetch a catalog of models); what a tool server the agent was
  handed does on its own side.
- `curl` and `wget` are held even towards this machine: an address may be built from a variable, so Guard does not
  let them pass on what it can read of one. A call that only names a host, without running such a program, is held
  only for a host other than this machine.

## Not built

Guard for agents Keika does not host (above); turning a switch from the page; a time limit on a joined guard.
