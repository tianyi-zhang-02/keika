# Landed for VS Code

Who maintains this file, what a change to it can reach and which tests get there, in the editor, from the code
and the git history. The same questions are tools for the chat agent. Landed never edits code and never writes
into the repository.

## What you see

- **A line over each file** (Python, JavaScript, TypeScript): dependents, candidate tests, maintainers and the last
  commit. Click it for the evidence.

  `Landed: 8 dependents (5 direct) · 24 candidate tests · maintained by Tianyi Zhang 100% · last commit 2026-11-23`

- **A hover over each definition** (function, class, method): which of the tests that reach the file name it, or
  that none does, or that its name was not searched (too short, private or too common); then the file's status and
  reachability, who maintains it and since when, how many code files depend on it and how many tests reach it, with
  links to the two pages below. *Named* means the identifier appears in the test's code, strings and comments apart:
  a mention, not an assertion.

- **Problems on the files a change concerns**: what the uncommitted work did to the structure, from `landed check`
  since the base: a deleted file still imported (an error, at the import), a new file nothing reaches, the import
  that closes a new cycle, a document or config still naming a deleted file, changed code nobody active maintains.
  Checked again after each save; the status bar counts them (`Landed: 1 block · 2 warn`) and opens the page.

- **Commands**, from the editor's or the explorer's context menu under *Landed*, or the command palette:
  *Why this file* (the evidence, as text), *What a change here can reach* (dependents, candidate tests, maintainers),
  *Triage the change*, *What the change did to the structure* and *Review brief* (the change since the base,
  as Markdown preview).

- **Tools for the chat agent**: `#landedImpact`, `#landedWhy`, `#landedTriage`, `#landedCheck`, `#landedBrief`,
  `#landedAfter`, `#landedScan` and `#landedGraph`. Agent mode picks them up by itself; a prompt can name one. Each returns the
  command's text, the same the terminal prints.

Every number comes from `landed why <file>` and `landed impact <file>`, every problem from `landed check`; the
editor adds no judgement of its own.
The hover's first paragraph needs a Landed newer than 0.4.0, whose `why` JSON carries `definitions`; an older one gives the file's facts alone.

## Install

1. Landed itself, Python 3.11 or newer, no dependencies:

   ```
   pip install landed
   ```

   or `uv tool install landed`, or `pipx install landed`. `landed --version` should answer.

2. This extension, from the Marketplace or Open VSX. If `landed` is not on the editor's PATH, set
   `landed.command` to `["python3", "-m", "landed"]`, `["uvx", "landed"]` or the full path.

## How it works

The extension starts `landed mcp --root <folder>` once per workspace folder and asks it the way an agent would,
over the Model Context Protocol's standard-input transport. The first question analyses the repository, which
takes a second or a few on a large one; while the checkout is unchanged the server reuses that analysis, so the
rest cost milliseconds. A save in the folder asks again.

The server stays with the window. *Landed: Restart the server* starts it afresh; *Landed: Show the log* shows
what it said.

## Settings

| Setting | Default | What it does |
|---|---|---|
| `landed.command` | `["landed"]` | the command that runs Landed, as a list |
| `landed.codeLens` | `true` | the line over each file |
| `landed.hover` | `true` | the hover over each definition |
| `landed.problems` | `true` | the problems on the files a change concerns, and the status bar count |
| `landed.since` | `""` | the base for triage, check, brief and the problems; empty is the default branch |

Analysis options (what counts as active, who counts as an owner, which paths are ignored) are Landed's own, in the
repository's `.landed.toml`: `landed integration install --agent config` writes one with every option explained.

## Limits

Static analysis of one repository: registries, dependency injection and consumers outside the repository are not
seen, and a file nothing reaches is a candidate, not a verdict. A candidate test is a path that reaches the file,
never a run. A test that names a definition mentions it; whether it asserts anything about it is for the test to
say. The extension needs a trusted workspace and runs where the files are.

## Also

- [Landed](https://github.com/tianyi-zhang-02/landed): the command line, the review brief, the hooks for coding
  agents and the MCP server this extension talks to.
- `landed integration install --agent vscode` writes `.vscode/mcp.json` instead, for an editor that should reach
  the server without this extension.
