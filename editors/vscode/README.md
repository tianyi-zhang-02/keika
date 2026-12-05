# Keika for VS Code, Cursor and Windsurf

Who maintains this file, what a change to it can reach and which tests get there, in the editor, from the code
and the git history. The same questions are tools for the chat agent. Keika never edits code and never writes
into the repository.

## Inspect a running task

Run a workspace task with **Tasks: Run Task**, then select its name under **Keika → Tasks**.
**Keika: Open task monitor** opens the same editor tab and lets you switch between executions.
The monitor works independently of the Python CLI.

- Each VS Code task execution gets its own entry, including concurrent runs of the same task. The monitor keeps up to 30 recent ended tasks plus the selected task in this window.
- The process table follows the PID reported by VS Code and its current descendants on the workspace host. CPU is measured between samples (100% is one core). RSS sums resident memory and may count shared pages more than once. The first CPU sample and unavailable counters show a dash. Closing or hiding the monitor pauses sampling.
- Tasks already running when the extension activates are listed. If VS Code never supplies their PID, resource usage is unavailable. Commands typed directly into a terminal are outside the VS Code Tasks API.
- The local models section reads Ollama’s loaded-model inventory from loopback on the workspace host. Set `keika.ollamaPort` for a different port. It shows model size and VRAM as reported by the service. These figures are shared; there is no per-task model attribution or token-rate estimate. In a remote workspace, loopback refers to the remote machine.

## Finish and hand off a task

Open **Keika → Tasks**, select a run, and let it finish. Its end page keeps the exit code, elapsed time and peak sampled RSS. The sample count and first and last observation show how much of the run the monitor saw. Each execution has a distinct run ID, including concurrent executions of the same named task.

1. Choose **Attach Git snapshot**, then the commit to inspect and the comparison base. Keika resolves both references and reads a temporary isolated checkout. Later edits in your workspace do not change the attached brief.
2. Use **Attach JUnit XML** for a test report, **Open attached brief** for findings and candidate tests, and **Read finding file at commit** to inspect the first available finding file. A chosen report records the tests it contains. The tested revision remains unknown unless independently verified.
3. Optionally attach a Claude Code result generated with `claude -p --output-format json`. Keika retains the session and result IDs, reported input/output tokens, cost and count of host permission denials. Missing values stay unknown. A result can be linked to one task at a time in the window.
4. Choose **Copy handoff** or **Save Markdown**. The recipient can read the record in an editor or give it to their coding agent. Save the handoff before closing the window to keep a permanent copy.

## What you see

- **A line over each file** (Python, JavaScript, TypeScript): dependents, candidate tests, maintainers and the last
  commit. Click it for the evidence.

  `Keika: 8 dependents (5 direct) · 24 candidate tests · maintained by Tianyi Zhang 100% · last commit 2026-11-23`

- **A hover over each definition** (function, class, method): which of the tests that reach the file name it, or
  that none does, or that its name was not searched (too short, private or too common); then the file's status and
  reachability, who maintains it and since when, how many code files depend on it and how many tests reach it, with
  links to the two pages below. *Named* means the identifier appears in the test's code, strings and comments apart:
  a mention, not an assertion.

- **Problems on the files a change concerns**: what the uncommitted work did to the structure, from `keika check`
  since the base: a deleted file still imported (an error, at the import), a new file nothing reaches, the import
  that closes a new cycle, a document or config still naming a deleted file, changed code nobody active maintains.
  Checked again after each save; the status bar counts them (`Keika: 1 block · 2 warn`) and opens the page.

- **A panel** in the activity bar, one card per moment: *This change* (files changed since the base, the file to
  read first, who can look, the findings, the candidate tests), *Landed* (the changes of the last 30 days, how
  many a fix followed) and *The system* (files with no active owner, files nothing reaches, the bus factor). Each
  card names its command and when it was asked, opens the page, and *Hand to the agent* copies the card as a
  prompt. The cards are asked again after a save and when the panel comes back into view; the panel wears the
  editor's own colours.

- **Commands**, from the editor's or the explorer's context menu under *Keika*, or the command palette:
  *Why this file* (the evidence, as text), *What a change here can reach* (dependents, candidate tests, maintainers),
  *Triage the change*, *What the change did to the structure*, *Review brief* (the change since the base, as
  Markdown preview), *What landed* (the last 30 days) and *Scan the repository*. Where keika-desk is installed
  beside Keika (the extension asks `keika app --help` once), also *Open the workstation*: `keika app` started for the
  folder, kept with the window, and its page opened in the browser; the panel then carries a *Workstation* link.

- **Tools for the chat agent**: `#keikaImpact`, `#keikaWhy`, `#keikaTriage`, `#keikaCheck`, `#keikaBrief`,
  `#keikaLanded`, `#keikaScan` and `#keikaGraph`. Agent mode picks them up by itself; a prompt can name one. Each returns the
  command's text, the same the terminal prints.

Every number comes from `keika why <file>` and `keika impact <file>`, every problem from `keika check`; the
editor adds no judgement of its own.
The hover's first paragraph needs a Keika newer than 0.4.0, whose `why` JSON carries `definitions`; an older one gives the file's facts alone.

## Install

1. Download the [Keika VSIX](https://tianyi-zhang-02.github.io/keika/downloads/keika.vsix). In VS Code, Cursor or Windsurf (Devin Desktop), open **Extensions: Install from VSIX** and select the download. Open a workspace and run **Tasks: Run Task** to inspect a task.
2. For review and agent tools, install the Python 3.11+ CLI with `uv tool install git+https://github.com/tianyi-zhang-02/keika.git`. If the editor cannot find it on PATH, set `keika.command` to a JSON array containing the absolute path to the installed executable.

To verify a new editor build, run `python tools/test_editor_host.py /path/to/editor-cli /path/to/keika.vsix` from the repository with Node.js on PATH. The test uses a temporary profile and workspace, opens the monitor and checks a real process through completion.

## How it works

The extension starts `keika mcp --root <folder>` once per workspace folder and asks it the way an agent would,
over the Model Context Protocol's standard-input transport. The first question analyses the repository, which
takes a second or a few on a large one; while the checkout is unchanged the server reuses that analysis, so the
rest cost milliseconds. A save in the folder asks again.

The server stays with the window. *Keika: Restart the server* starts it afresh; *Keika: Show the log* shows
what it said.

## Settings

| Setting | Default | What it does |
|---|---|---|
| `keika.command` | `["keika"]` | the command that runs Keika, as a list |
| `keika.codeLens` | `true` | the line over each file |
| `keika.hover` | `true` | the hover over each definition |
| `keika.problems` | `true` | the problems on the files a change concerns, and the status bar count |
| `keika.since` | `""` | the base for triage, check, brief and the problems; empty is the default branch |

Analysis options (what counts as active, who counts as an owner, which paths are ignored) are Keika's own, in the
repository's `.keika.toml`: `keika integration install --agent config` writes one with every option explained.

## Limits

Static analysis of one repository: registries, dependency injection and consumers outside the repository are not
seen, and a file nothing reaches is a candidate, not a verdict. A candidate test is a path that reaches the file,
never a run. A test that names a definition mentions it; whether it asserts anything about it is for the test to
say. The extension needs a trusted workspace and runs where the files are.

## Also

- [Keika](https://github.com/tianyi-zhang-02/keika): the command line, the review brief, the hooks for coding
  agents and the MCP server this extension talks to.
- `keika integration install --agent vscode` writes `.vscode/mcp.json` instead, for an editor that should reach
  the server without this extension.
