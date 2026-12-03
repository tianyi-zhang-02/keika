# Hooks: Keika while the agent works

Five hosts run Keika from their own lifecycle hooks. Claude Code, Codex, Copilot (the CLI, VS Code, the cloud agent),
Cursor and Kiro read a hooks file in the project, which `keika integration install` writes; Claude Code, Codex,
Copilot and Antigravity also get the same hooks from the [plugin](plugins.md), for every project, with nothing
written into any. Every file runs one command, `keika hook`, at two moments, with the host named (`--host`) so that
the answer comes back as that host's JSON, or as nothing at all.

```bash
keika integration install --agent claude-hooks --agent codex-hooks   # .claude/settings.json, .codex/hooks.json
keika integration install --agent copilot-hooks                      # .github/hooks/keika.json: the CLI, VS Code, the cloud agent
keika integration install --agent cursor-hooks --agent kiro-hooks    # .cursor/hooks.json, .kiro/hooks/keika.json
keika integration status        # names the hooks file each host has
keika integration remove        # your own hooks and settings around Keika's stay as they were
```

| Host | File | After an edit, the agent gets | At a stop, the findings go to |
|---|---|---|---|
| Claude Code | `.claude/settings.json`, one group per event next to yours | context next to the tool's result | you, as a system message; the agent first with `stop_hook = "block"` |
| Codex | `.codex/hooks.json`, the same groups | the same | the same |
| Copilot | `.github/hooks/keika.json`, Keika's own file; its events in PascalCase, so the fields are Claude Code's | `additionalContext` next to the tool's result | you, as a warning (the hook exits 2 with the text on stderr); the agent first with `stop_hook = "block"` |
| Cursor | `.cursor/hooks.json`, one entry per event next to yours | `additional_context` | the agent, as a follow-up message, the one thing its stop hook carries |
| Kiro | `.kiro/hooks/keika.json`, Keika's own file | the text itself, which Kiro adds to the agent's context | the agent, as `decision: block`, its word for "keep working" |
| Antigravity | the plugin's `hooks.json` only | nothing at the edit, which carries nothing back there; the sentences wait and go out before the model is next called (`PreInvocation`), as a system message | the agent, as `decision: continue` with the findings as the reason |

Where a host's stop hook has one audience, the agent (Cursor, Kiro, Antigravity), it hears the findings whatever
`stop_hook` says, once each. Copilot and Cursor read a project's `.claude/settings.json` as well, so `claude-hooks`
alone reaches them in Claude Code's shape; their own file is the documented way and the one that speaks their JSON.
What follows is what the hooks say, in every host.

## After an edit

When the agent edits or writes a file (Claude Code's and Copilot's `Edit|Write`, Cursor's `Write`, Kiro's `write`
tools, Antigravity's `write_to_file` and its two replacers; Codex's `apply_patch` answers to the first pair, and the
hook reads the file names out of the patch), the agent is told what the edited code file can reach, as context next
to the tool's result:

> Keika, on `keika/since.py`: 8 code files in 2 modules depend on it, 6 directly (`keika/brief.py`,
> `keika/cli.py`, `keika/hook.py`, `keika/mcp.py`, `keika/sinceview.py`, `keika/triage.py`); 17 test files
> reach it (`tests/test_brief.py`, `tests/test_moves.py`, `tests/test_since.py`, `tests/test_htmlreport.py`,
> `tests/test_integration.py` and 12 more), candidates to run, not runs. The code it reaches is maintained by
> Tianyi Zhang 100%. The evidence and the full lists: `keika impact keika/since.py`.

That is the first half of `keika impact <path>` in a few sentences of fact, which is the form the hosts ask for in
a hook's context. Each file is spoken about once per session, so an agent iterating on one file hears it the first
time only. A file nothing depends on gets no sentence at all, and neither does a file outside the project, a
deleted one, or one Keika does not analyse.

## When the agent stops

When the agent ends its turn, the hook runs `check --since HEAD` on the uncommitted work and, when that finds
anything at warn or block severity (a file deleted but still imported, files nothing reaches any more, a new or
grown cycle, changed code nobody active maintains), says so once:

> Keika, on the uncommitted work: `pkg/core.py` was deleted but is still imported (`pkg/app.py`, `pkg/cli.py`,
> `tests/test_core.py`). The evidence: `keika check --since HEAD`; the page to hand over: `keika brief --since HEAD`.

By default that line goes to the person, as Claude Code's and Codex's `systemMessage` or as Copilot's warning: a
stop is the hand-off moment, and the findings are for whoever stands behind the change. With `stop_hook = "block"`
in `.keika.toml` the agent gets the same line first, as the host's `decision: block` with the findings as the
reason, so it continues and can deal with them; the host marks its next stop as continued, and whatever is still
open then goes to the person. Cursor's, Kiro's and Antigravity's stop hooks carry one thing, a word to the agent (a
follow-up message, a decision to keep working), so there the agent hears the findings either way, and the hosts'
own limits on consecutive continuations hold. Each finding reaches each audience once per session. A clean change, a turn that edited nothing, a directory
without git or a repository without a commit yet produce no message.

## What it costs, and what it remembers

After an edit the hook analyses the working tree once (about half a second on a repository of a hundred files;
on two thousand, two to three seconds the first time and well under a second after, since what the analyzers read
from each file is [kept between runs](configuration.md#the-cache)); at a stop it compares the tree with HEAD, two analyses, and only when a
code file changed. The hosts run hooks synchronously; the installed entries carry timeouts of 60 and 120 seconds, and Antigravity's
`PreInvocation`, which runs before every model call, reads one small file and answers in well under a second.
What each session has been told lives in one small JSON file per session under `keika-hooks/` in the system's
temporary directory, named by a hash of the host's session id and holding only project-relative paths and finding
ids; files older than a week are dropped. Without a session id nothing is remembered, and every edit speaks.

The project root is the git top level above the host's current directory (`cwd`, or the first of Cursor's
`workspace_roots` and Antigravity's `workspacePaths`), or that directory itself; a plugin's hook in Antigravity runs
in the plugin's own directory, which is never taken for the project. `keika hook --repo PATH` pins it, and editing
the installed command that way makes the entry yours, so `update` leaves it alone. An error never stands in the host's way: a broken configuration, unreadable input or an
unexpected failure is one line on stderr and exit 1, which both hosts show and move past.

## Trust

The hosts guard project hooks. Claude Code holds every hook back until the folder's trust dialog is accepted
(a non-interactive run skips the dialog, so review a repository's `.claude/` before scripting over it), and
`/hooks` lists them with their source. Codex loads a project's `.codex/` layer only once the project is trusted,
and asks you to trust each hook in `/hooks`, by its hash, so a changed hook has to be trusted again. Copilot runs a
repository's hooks in a trusted folder, and its cloud agent only once the file is on the default branch (and
`keika integration install --agent copilot-setup` writes the workflow that installs Keika there); Cursor runs them in a
trusted workspace and watches its hooks files, so they take effect without a restart; Kiro activates them when a session
starts. The hooks files are ordinary JSON: read the entries before you commit them, as you would any hook.

## Another package can listen

An installed package that declares an entry point in the `keika.hooks` group hears every event the hook was run for,
after the hook's own answer is settled: one object with the host, the kind of event (`edit`, `stop`, `invocation`,
`compact`, or none for any other), the host's session, its directory, the project's root, the project-relative files
an edit touched, the path of the session's transcript exactly as the host sent it (`transcript_path`; none when the
host sends none, and Keika never opens it), and the time. Nothing is read for it unless such a package is installed, a
listener cannot change what the host gets back, and one that fails is passed over in silence. keika-desk uses it to
know which project a session works in.

Claude Code's, Codex's and Copilot's hooks files, and the plugin's for those three, also run `keika hook` before the
host compacts the conversation (`PreCompact`). Keika has nothing to say there and prints nothing; the moment is for a
listening package, which hears it while the transcript is still whole.

## By hand

`keika hook` reads one event on stdin, so it is easy to try in a repository (`--host cursor`, `--host kiro` and so
on for another host's fields and JSON):

```bash
printf '{"hook_event_name":"PostToolUse","session_id":"try","cwd":"%s","tool_input":{"file_path":"%s/keika/since.py"}}' "$PWD" "$PWD" | keika hook
```

The answer is the host's JSON (`hookSpecificOutput.additionalContext` after an edit; `systemMessage`, or
`decision` and `reason`, at a stop) or nothing (`{}` for Cursor and Antigravity, which would log an empty answer
as a failure). The same session id twice gives nothing the second time.
