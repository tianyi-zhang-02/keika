# Changelog

## Unreleased

- The extension follows the tool's new name: `tessri.*` commands and settings are `landed.*`, the chat tools are
  `#landedScan` ... `#landedBrief`, and `#tessriLanded` is `#landedAfter`.

## 0.1.0

- `#landedAfter` for the chat agent: what landed on the branch in the last N days, change by change, who brought
  it and what followed (a Landed newer than 0.4.0).
- A code lens over each Python, JavaScript and TypeScript file: dependents, candidate tests, maintainers and the
  last commit, from `landed impact` and `landed why`.
- A hover over each definition: which reaching tests name it, or that none does, or that its name was not
  searched (a Landed newer than 0.4.0), then the file's status, reachability, maintainers, history, dependents and tests,
  linking to the two pages.
- What the uncommitted work did to the structure, as problems on the files it concerns: a deleted file still
  imported (an error, at the import), a new file nothing reaches, the import that closes a new cycle, a document or
  config still naming a deleted file, changed code nobody active maintains; from `landed check` since the base,
  checked again after each save. The status bar counts them and opens the page. `landed.problems` turns it off.
- Commands for `why`, `impact`, `triage`, `check` and `brief`, as read-only pages; the Markdown ones open in the
  preview.
- Landed's seven questions as tools for the chat agent (`#landedImpact` and the rest).
- One `landed mcp` server per workspace folder, started on the first question and kept with the window.
