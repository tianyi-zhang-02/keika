# Changelog

## 0.3.0

- Retain sampled peaks and run outcomes, attach a pinned Git review, JUnit report or Claude Code result, and copy or save a Markdown handoff.

## 0.2.0

- Inspect running VS Code tasks, process trees, CPU, resident memory and the local Ollama inventory in the task monitor.

- *Keika: Open the workstation*, and a *Workstation* link in the panel, where the configured Keika has the `app`
  command (keika-desk installed beside it; asked once with `keika app --help`): `keika app` started for the folder
  (once, kept with the window, restarted with the server) and the browser opened on its page. Without the command
  neither is shown.
- A panel in the activity bar, one card per moment: *This change* (files changed since the base, the file to read
  first, who can look, the findings, the candidate tests), *Landed* (the changes of the last 30 days, how many a fix
  followed) and *The system* (files with no active owner, files nothing reaches, the bus factor), each with its
  command and when it was asked, a link to the page and *Hand to the agent*, which copies the card as a prompt. The
  cards are asked again after a save and when the panel comes back into view. Two commands with it, *What landed*
  and *Scan the repository*, and *Refresh the panel*.
- The extension follows the tool's new name: `tessri.*` commands and settings are `keika.*`, and the chat tools are
  `#keikaScan` ... `#keikaLanded`.

## 0.1.0

- `#keikaLanded` for the chat agent: what landed on the branch in the last N days, change by change, who brought
  it and what followed (a Keika newer than 0.4.0).
- A code lens over each Python, JavaScript and TypeScript file: dependents, candidate tests, maintainers and the
  last commit, from `keika impact` and `keika why`.
- A hover over each definition: which reaching tests name it, or that none does, or that its name was not
  searched (a Keika newer than 0.4.0), then the file's status, reachability, maintainers, history, dependents and tests,
  linking to the two pages.
- What the uncommitted work did to the structure, as problems on the files it concerns: a deleted file still
  imported (an error, at the import), a new file nothing reaches, the import that closes a new cycle, a document or
  config still naming a deleted file, changed code nobody active maintains; from `keika check` since the base,
  checked again after each save. The status bar counts them and opens the page. `keika.problems` turns it off.
- Commands for `why`, `impact`, `triage`, `check` and `brief`, as read-only pages; the Markdown ones open in the
  preview.
- Keika's seven questions as tools for the chat agent (`#keikaImpact` and the rest).
- One `keika mcp` server per workspace folder, started on the first question and kept with the window.
