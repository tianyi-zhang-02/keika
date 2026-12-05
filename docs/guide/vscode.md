# In the editor: VS Code, Cursor and Windsurf

Use the Tasks view to inspect real workspace executions, their process trees, CPU and memory. Ollama's loaded models appear as shared inventory on the workspace host. Open a file or the review panel to inspect code and Git evidence.

## Install the extension

Download the [Keika desktop extension](https://tianyi-zhang-02.github.io/keika/downloads/keika.vsix). VS Code, Cursor and Windsurf (Devin Desktop) use the same file. In your editor's command palette choose **Extensions: Install from VSIX**, then select the download. Open a project folder, choose **Tasks: Run Task**, and click the running task under **Keika → Tasks**. This view starts sampling without the Python CLI.

Keika follows workspace task executions that the editor reports. Commands typed in a terminal and a chat agent's background jobs appear here only when the host exposes them as tasks. For the review and agent tools, install the CLI from the same open-source repository with Python 3.11 or newer:

```bash
uv tool install git+https://github.com/tianyi-zhang-02/keika.git
```

## Finish and hand off a task

Open **Keika → Tasks**, select a run, and let it finish. Its end page keeps the exit code, elapsed time and peak sampled RSS. The sample count and first and last observation show how much of the run the monitor saw. Each execution has a distinct run ID, including concurrent executions of the same named task.

1. Choose **Attach Git snapshot**, then the commit to inspect and the comparison base. Keika resolves both references and reads a temporary isolated checkout. Later edits in your workspace do not change the attached brief.
2. Use **Attach JUnit XML** for a test report, **Open attached brief** for findings and candidate tests, and **Read finding file at commit** to inspect the first available finding file. A chosen report records the tests it contains. The tested revision remains unknown unless independently verified.
3. Optionally attach a Claude Code result generated with `claude -p --output-format json`. Keika retains the session and result IDs, reported input/output tokens, cost and count of host permission denials. Missing values stay unknown. A result can be linked to one task at a time in the window.
4. Choose **Copy handoff** or **Save Markdown**. The recipient can read the record in an editor or give it to their coding agent. Save the handoff before closing the window to keep a permanent copy.

## What you see

| Where | What | From |
|---|---|---|
| over each Python, JavaScript or TypeScript file | `Keika: 8 dependents (5 direct) · 24 candidate tests · maintained by Tianyi Zhang 100% · last commit 2026-11-23` | `keika impact <file>`, `keika why <file>` |
| over the name of a function, class or method | which reaching tests name the definition, or that none does, or that its name was not searched; then the file's status and reachability, who maintains it and since when, how many code files depend on it and how many tests reach it, two links | `why`'s `definitions`, and the same two objects |
| in the Problems panel, on the files the change concerns | what the uncommitted work did to the structure: a deleted file still imported (an error, at the import), a new file nothing reaches, the import that closes a new cycle, a document or config still naming a deleted file, changed code nobody active maintains; the status bar counts them (`Keika: 1 block · 2 warn`) and opens the page | `keika check --since <base>`, again after each save |
| the Keika panel, in the activity bar | one card per moment: *This change* (files changed since the base, the file to read first, who can look, the findings, the candidate tests), *Landed* (the changes of the last 30 days, how many a fix followed) and *The system* (files with no active owner, files nothing reaches, the bus factor); each names its command and when it was asked, opens the page, and *Hand to the agent* copies the card as a prompt | `keika brief`, `keika landed --days 30`, `keika scan`, again after a save and when the panel is shown |
| the *Keika* context menu, the command palette | *Why this file*, *What a change here can reach*, *Triage the change*, *What the change did to the structure*, *Review brief*, *What landed*, *Scan the repository*, as read-only pages; where keika-desk is installed beside Keika, *Open the workstation*: its page for the folder in the browser, and a *Workstation* link in the panel | `why`, `impact`, `triage`, `check`, `brief`, `landed`, `scan`; `keika app` |
| the chat agent | `#keikaImpact`, `#keikaWhy`, `#keikaTriage`, `#keikaCheck`, `#keikaBrief`, `#keikaScan`, `#keikaGraph` | the [MCP tools](mcp.md), one to one |

A test *names* a definition when the identifier appears in the test's code, strings and comments apart: a mention,
not an assertion, and a test can exercise code without naming it. The rest of the hover is the file's. The same
join, for the definitions a change touched, is on the [triage](triage.md) page and in the brief.

The problems are the [check](check.md) page's findings, one per file they concern, with the check's own severity
(`block` is an error, `warn` a warning, `info` an information) and its words. A finding about a group of files
becomes one entry on each; the entry sits on the first line that names the file that is gone (its path, its dotted
module, its base name), else on the first line. Findings that are good news (an orphan gone, a cycle resolved) and
findings about no file in particular (a new dependency between modules) stay on the page.

## How it works

The extension starts `keika mcp --root <folder>` once per workspace folder and asks it over the Model Context
Protocol's standard-input transport, as an agent would, so the editor and the agent see the same numbers. The first
question analyses the repository; while the checkout is unchanged the server reuses that analysis and the rest cost
milliseconds. A save in the folder asks again, and a second and a half after the last save the structure of the
change is checked again (`keika_check`, which always reads afresh), once per folder. The server stays with the
window; *Keika: Restart the server* starts it afresh and *Keika: Show the log* shows what it said. The panel's three
cards are the brief, `landed` and `scan` of the folder in view (the active editor's, else the window's first), asked
together when the panel is shown and again after a save; its page carries a content security policy and uses the
editor's colour variables only, so it looks native in every theme and in every editor built on VS Code.

## Install and settings

When `keika` is not on the editor's PATH, `keika.command` takes the command as a list:
`["python3", "-m", "keika"]`, `["uvx", "keika"]` or a full path. `keika.codeLens`, `keika.hover` and
`keika.problems` switch the three off; `keika.since` is the base the change commands and the problems compare
with (empty: the default branch). Analysis options
are Keika's own, in the repository's [`.keika.toml`](configuration.md).

An editor that should reach the server without the extension takes the `.mcp.json` entry, which VS Code's Copilot
runtime reads: `keika integration install --agent mcp`, on the [integration](integration.md) page (`--agent vscode`
writes the deprecated Local harness's `.vscode/mcp.json`).

## Developing it

```bash
cd editors/vscode
node --test test/*.test.js                          # against the real server on this checkout; Python 3.11+ and git
npx --yes @vscode/vsce@3 package --no-dependencies  # the .vsix, which also validates the manifest
```

`package.json` declares the tools statically and the tests check that it agrees with `lib/tools.js`. The
extension needs a trusted workspace, runs where the files are, and keeps to VS Code 1.95 or newer.

To try it without installing, open a second VS Code on this checkout with the extension loaded from source:

```bash
code --extensionDevelopmentPath "$PWD/editors/vscode" "$PWD"
```

When `keika` is not a command on that machine, set `keika.command` there to `["python3", "-m", "keika"]`; the
server restarts by itself. Releasing is `npx --yes @vscode/vsce@3 publish --no-dependencies` for the Marketplace and
`npx --yes ovsx publish --no-dependencies` for Open VSX, each with that registry's token and the publisher
`package.json` names; neither runs in CI.
