# Which command, when

Every command is one view of the same picture of the code and its history, so the question is only which moment
you are at. The MCP tool is the same question for an agent that speaks the protocol; it returns the command's JSON
and its text from one analysis.

Not sure which moment this is? `landed` alone reads the state of the repository and picks: uncommitted work, or
commits since the default branch, is a change in hand and gets the brief; a clean checkout on the default branch gets
what landed in the last 30 days. `landed PATH` does the same for another checkout, and `--format`, `--out` and
`--limit` reach whichever it picked. At a terminal it says on stderr what it picked and why.

![Six stations of a change in a loop, each with its command: arriving (scan, graph, why), before a change (impact), while it is made (the hooks: impact after an edit, check on stop), review (triage), done (check), hand over (brief, as a pull request comment).](figures/loop.svg)

| Moment | Command | MCP tool | Read first |
| --- | --- | --- | --- |
| Not sure which | `landed` | | the line on stderr that says what it picked, then that page |
| Getting to know a repository | `landed scan .`, or `--format html --out report.html` for the explorer | `landed_scan` | the summary, the per-directory table, then `caveats` |
| About to change a file or directory | `landed impact <path>` | `landed_impact` | the dependents and the tests that reach it, then the owners |
| Checking a claim about one file | `landed why <path>` | `landed_why` | the verdict and the evidence lines under it |
| Planning a cleanup, or reading the structure | `landed graph .` | `landed_graph` | the cycles, then the few dependencies to cut |
| Reviewing a change | `landed triage --since <base>` | `landed_triage` | the first rows and why they are first, then who can look |
| When a change is done | `landed check --since <base>` | `landed_check` | the findings by severity; `--fail-on` turns a severity into an exit code |
| Handing a change to a person | `landed brief --since <base> --ran "<check: result>"` | `landed_brief` | the scope line, then the look-first table, then what is open for a person |
| Looking back at a month of changes | `landed after --days 30` | `landed_after` | who brought them and what asked for attention, then what each finding kind foretold ([landed](landed.md)) |
| On every pull request | `landed integration install --agent review` | | the comment on the pull request, updated on every push |
| Weekly | `landed integration install --agent report` | | the run's summary; the JSON and the HTML page are its artifact |
| Giving it to an agent | `landed integration install --agent claude` (or `codex`, `agents`, `copilot`, `mcp`, `vscode`) | | `landed integration status`, which says per host what it has and what is left |
| While an agent edits | `landed integration install --agent claude-hooks` (or `codex-hooks`) | | what the edited file reaches, after each edit; what the uncommitted work did to the structure, when the agent stops ([hooks](hooks.md)) |

Three things hold across the table. Without `--since`, a branch is judged against the default branch (the one the
remote declares, else `main` or `master`); on the default branch itself the change is the uncommitted work, and
`--since HEAD` means that anywhere. Every command takes the repository root as `--repo PATH`, and `scan` and `graph`
also as their first argument. And the command line, the MCP tool and the JSON say the same thing in the same words:
`--format json` is the same facts as data, with the [`meta` block](json.md) that says exactly what was analysed.

Ownership and review load have no command of their own: they are sections of `scan` (the [ownership](ownership.md)
and [review load](review-load.md) pages), and `why` shows one file's maintainers with the rest of its evidence.
