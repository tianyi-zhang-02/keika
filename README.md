# keika.

[![Tests](https://github.com/tianyi-zhang-02/keika/actions/workflows/tests.yml/badge.svg)](https://github.com/tianyi-zhang-02/keika/actions/workflows/tests.yml) ![Python 3.11 or newer](https://img.shields.io/badge/python-3.11%2B-5a46c2) ![No dependencies](https://img.shields.io/badge/dependencies-none-5a46c2) [![MIT](https://img.shields.io/badge/license-MIT-5a46c2)](LICENSE)

**Keep code understandable.**

Agents write more of the code; people still have to stand behind it. Keika reads code and git, offline, and puts
what a person needs to see on one page: before a change is handed over, on the pull request, and after it landed.

| The moment | Run | One page |
|---|---|---|
| A change in hand | `keika` | the brief: what to look at first, who can look, what it did to the structure, what still needs a person |
| On the pull request | `keika integration install --agent review` | the same brief, posted as a comment and updated on every push |
| After it landed | `keika landed` | every change of the month judged as it landed, who brought it, and what followed |

`keika` alone reads the state of the repository: uncommitted work, or a branch away from the default branch, is a
change in hand; a clean checkout on the default branch gets what landed. `--format html --out page.html` makes any
of them one offline page, the figures first. The system itself is the fourth page, `keika scan .`: what nothing
reaches and who maintains what.

## Try a complete review

A small teaching repository has a refactor, two passing billing tests, and an unchanged reporting file that still
imports the deleted helper. The site and this example use the same generated brief:

```text
demo-brief: 8 code files changed, 22 lines; 1 block, 2 warn, 1 info.

block: util/money.py was deleted but is still imported.
       reports/summary.py is unchanged and still imports it.
Next:  restore the module, or update the importer in this change.

Host recorded: 2 billing tests passed (exit 0).
Association with the current code snapshot: unknown.
```

This is a worked example, not a production incident. From a Keika checkout, reproduce it with
`python tools/review_example.py --out /tmp/keika-example`; the generator runs the two tests, then writes
`index.html`, `brief.json` and `brief.md`. Use a new or empty output directory.
[Explore the worked review](https://tianyi-zhang-02.github.io/keika/example/).

For a change in your own repository:

```bash
uvx keika brief --since main --format html --out brief.html
```

Open `brief.html` offline. Expand each file's reason, owners and definitions, each finding's evidence, and the
complete JSON. Candidate tests stay separate from host-supplied results, and the page says which changed definitions
a candidate test names and which none does; a report is not verified against the current code snapshot. Use
`--since HEAD` for uncommitted work.

Each page has a guide page of its own: [the brief](docs/guide/brief.md), [what landed](docs/guide/landed.md), and for
the system [scan](docs/guide/scan.md), [the modules](docs/guide/graph.md), [who maintains it](docs/guide/ownership.md)
and [what one change can reach](docs/guide/impact.md). What static analysis cannot see stays explicit in
[the limits](docs/guide/limits.md). There is no composite risk score.

## Install

```bash
pip install keika
```

Python 3.11 or newer, no dependencies. To run it once without installing: `uvx keika scan .`

## In an agent's loop

The same questions, where the agent and the reviewer already are. The plugin is one install for every project;
the project files install with a receipt and `keika integration remove` takes them out again. One line per host
on the [plugins](docs/guide/plugins.md) page, every profile on the [integration](docs/guide/integration.md) page.

![Six stations of a change in a loop: arriving in a project with scan, graph and why; before a change, impact; while the agent edits, hooks give impact after each edit and check when it stops; review with triage; done with check; hand over with brief as a pull request comment.](docs/guide/figures/loop.svg)

| Host | One install, for every project | In the project, with a receipt | What arrives |
|---|---|---|---|
| Claude Code | the plugin: `claude plugin marketplace add tianyi-zhang-02/keika`, then `claude plugin install keika@keika` | `keika integration install --agent claude --agent mcp --agent claude-hooks` | the skill, the tools, the hooks |
| Codex, and ChatGPT's app | the plugin: `codex plugin marketplace add tianyi-zhang-02/keika`, then `codex plugin add keika@keika` | `--agent codex --agent codex-hooks`; the server with `codex mcp add keika -- keika mcp` | the skill, the tools, the hooks |
| Copilot: the CLI, VS Code, the app | the plugin: `copilot plugin install tianyi-zhang-02/keika` | `--agent copilot --agent mcp --agent copilot-hooks` | the skill, the tools, the hooks |
| Copilot's cloud agent and code review | | `--agent copilot --agent copilot-setup --agent copilot-hooks`, and the MCP JSON that `keika integration status` prints, in the repository's settings | the skill, the tools (read-only), the hooks |
| Cursor | the plugin, from a clone at `~/.cursor/plugins/local/keika` or a team marketplace | `--agent agents --agent cursor-hooks`; the entry `status` prints, in `.cursor/mcp.json` | the skill, the tools, the hooks |
| Kiro | the plugin: *Powers*, *Import power from a repository URL* | `--agent agents --agent kiro-hooks`; the entry, in `.kiro/settings/mcp.json` | the skill, the tools, the hooks |
| Antigravity | the plugin: `agy plugin install https://github.com/tianyi-zhang-02/keika` | | the skill, the tools, the hooks |
| Any other MCP host: Junie, Roo Code, Warp, Factory, Windsurf, Zed | | `--agent agents`; the entry, in the host's own file, which `status` names | the tools, and the block in AGENTS.md |
| VS Code, Cursor, Kiro, Antigravity's IDE | the [Keika extension](editors/vscode/README.md) | | a line over each file, a hover over each definition, the problems, a panel with one card per moment; see [in the editor](docs/guide/vscode.md) |
| GitHub | | `--agent review`, `--agent report` | the brief below, on every pull request; the weekly report |

## The hand-off

A change is done, by an agent or by a person. `keika brief --since <base>` is the page the reviewer gets; this one
is from [a pull request of this repository](https://github.com/tianyi-zhang-02/keika/pull/13), where the `review`
workflow posted it as a comment, shortened here to the first sections:

```text
`origin/release-0.3.0` (base 922381dac) to HEAD 788f979b5. 6 code files changed (0 added, 6 modified, 0 deleted), **186** lines; 5 other files (122 lines of config, docs and the like).

1 commit on the way, by Tianyi Zhang, in their words:

- `788f979b5` The review brief on every pull request: `keika integration install --agent review` (Tianyi Zhang)

## Look first

| # | File | Why | This change | Owners | Flags |
|---:|---|---|---|---|---|
| 1 | `keika/cli.py` | 15 commits in 90 days | +2 -2 | Tianyi Zhang 100% | - |
| 2 | `keika/templates.py` | 12 commits in 90 days | +81 -3 | Tianyi Zhang 100% | - |
| 3 | `tests/test_integration.py` | 5 commits in 90 days | +83 -1 | Tianyi Zhang 100% | test file |
| 4 | `keika/integration.py` | 5 commits in 90 days | +3 -2 | Tianyi Zhang 100% | - |

Nobody other than the authors maintains the changed files, as far as history shows.

## What it did to the structure

No structural findings: the change adds no orphan, cycle, dangling import or unowned code that this analysis can see.

Code outside the change that imports it: **1 file** directly, 0 files through one more step (by area: `keika` 1).

## Validation

Candidate tests, nearest first: `tests/test_brief.py`, `tests/test_htmlreport.py`, `tests/test_integration.py`, `tests/test_mcp.py`, `tests/test_meta.py` and 3 more (15 in all). They reach the changed files; they are paths, not results.

Checks the host ran: none recorded. Record each with `--ran "<command>: <result, exit code>"`, or hand over a test report with `--report` or a coverage report with `--coverage`.
```

The page goes on with what is open for a person and what to read with care; the JSON carries the whole `triage`
and `check` objects, so a list shortened on the page hides nothing there.

## A complete example

What can a change to one file affect? On this repository:

```text
$ keika impact keika/graph.py
Changing keika/graph.py  (1 file, 113 code lines) can affect:

- **23 code files** in **2 modules** (47.9% of the code), 1 of them directly (one followed edge away)
- **30 test files** reaching it (candidates to run, not runs), 1 directly
- code files by number of followed edges away: 1: 1, 2: 14, 3: 8
- edges followed, any number of steps: recognized dependency syntax, package files, and 3 references found in strings, dynamic loading or unclassified evidence (for example `tests/test_site.py` → `keika/cli.py`, string); syntax and package files alone reach 23 code files and 30 test files

| Affected module | Files | Direct | Owners | State |
|---|---:|---:|---|---|
| `keika` | 18 | 1 | Tianyi Zhang 100% | owned |
| `tools` | 5 | 0 | Tianyi Zhang 100% | owned |

People who maintain the affected code (tell them, or ask them to review): Tianyi Zhang 100%

Tests that reach it, nearest first: `tests/test_site.py`, `tests/test_cache.py`, `tests/test_htmlreport.py`, `tests/test_javascript.py`, `tests/test_markup.py`, `tests/test_meta.py`, `tests/test_modules.py`, `tests/test_moves.py`, `tests/test_ownership.py`, `tests/test_provenance.py` and 20 more

It depends on: `keika` (2), `keika/analyzers` (1)

Static analysis of this repository under the selected edge policy and hop limit: registries, dependency injection and consumers outside the repository are not counted, and a file outside this set is not shown to be unaffected.
```

That's it. `keika why keika/graph.py` shows the evidence behind any line of it, and `--edges imports` keeps to
the recognized imports and leaves the string references at the frontier.

## How does it work?

![One pass over the files and the history: inventory, the analyzers for Python and JavaScript with the names found in configs and docs, and the graph go into one analysis; gitlog and ownership join it; scan, why, graph, impact, triage, check and brief are views of that one picture.](docs/guide/figures/pipeline.svg)

Keika lists the files, parses Python with Python's own parser and JavaScript/TypeScript with its own scanner,
builds the import graph, reads who changed what from git, and answers every question from that one picture. No
model, no network, no service, and it never edits your code. What it read from each file it keeps in your cache
directory, keyed by the file's content, so the next run parses only what changed and answers the same. The order `triage` puts files in was
[backtested on real history](docs/guide/backtest.md), and the composite risk score we tried did not beat its parts,
so there is none.

## Getting started

`keika` in any repository picks by its state: the brief of the change in hand, or what landed when there is none.
`keika scan .` is the system itself, and `--format html --out page.html` makes any of them one page to open. Then,
by the question; without `--since`, a branch is judged against the default branch.

| The question | The command | Read |
|---|---|---|
| What can a change to this file affect, which tests reach it, who maintains that? | `keika impact <path>` | [impact](docs/guide/impact.md) |
| Which of the changed files deserve a person first, and what usually changes with them but did not? | `keika triage --since <base>` | [triage](docs/guide/triage.md) |
| What did the change do to the structure? | `keika check --since <base>` | [check](docs/guide/check.md) |
| Hand the change over, on one page | `keika brief --since <base>` | [brief](docs/guide/brief.md) |
| What landed this month, who brought it, what asked for a reviewer's attention, and what followed? | `keika landed --days 30` | [landed](docs/guide/landed.md) |
| What is the evidence behind what it said about this file? | `keika why <path>` | [scan](docs/guide/scan.md) |
| How do the modules depend on each other? | `keika graph .` | [graph](docs/guide/graph.md) |
| What does nothing reach, and what does nobody maintain? | `keika scan .` | [scan](docs/guide/scan.md), [ownership](docs/guide/ownership.md) |

[Which command, when](docs/guide/when.md) has the rest, and `keika integration install --agent config` writes a
starter `.keika.toml` with every option commented out.

## Read more

- [Guide](docs/guide/README.md): every question Keika answers, one page each, with real output, and
  [which command, when](docs/guide/when.md).
- [Demo](https://tianyi-zhang-02.github.io/keika/demo/): Keika on itself, rebuilt on every push.
- [Blog](https://tianyi-zhang-02.github.io/keika/blog/): notes from building it, with the drawings: how the numbers were
  tested, what the pages are for, how the code is put together.
- [Integration](docs/guide/integration.md): skills, AGENTS.md, [hooks](docs/guide/hooks.md) and CI, with copyable recipes in
  [workflow-recipes.md](docs/workflow-recipes.md); [MCP](docs/guide/mcp.md): the questions as tools for any agent
  that speaks the protocol; [plugins](docs/guide/plugins.md): one install for every agent;
  [in the editor](docs/guide/vscode.md): the VS Code extension.
- [Configuration](docs/guide/configuration.md), [JSON output](docs/guide/json.md),
  [Architecture](docs/guide/architecture.md), [Limits](docs/guide/limits.md).
- [Changelog](CHANGELOG.md). Keika was called repolife until 0.2.0 and tessri until 0.4.x;
  [the names before](docs/guide/formerly.md) say what to rename when upgrading from either.
- [Contributing](CONTRIBUTING.md): what the code keeps, where things live, and how to tell us what Keika got wrong.

## Development

```bash
python3 -m unittest discover -s tests
```

The JavaScript scanner is checked against the TypeScript compiler rather than trusted. Given any directory of real
code (a `node_modules` works) and an installed `typescript` package, this compares the module specifiers both find
and lists every disagreement (needs `node`):

```bash
python3 tools/diff_js_scanner.py path/to/node_modules --typescript path/to/node_modules/typescript --sample 5000
```

The site is built from this README and `docs/guide/` by a script with no dependencies either; `site/` holds the
landing page, the stylesheet, the type and the icons with their notices, and the mark's shader, and
`.github/workflows/site.yml` deploys it to GitHub Pages:

```bash
python3 tools/build_site.py --out _site --demo && python3 -m http.server --directory _site
```

`--demo` adds the pages that run Keika on this checkout: the HTML report, and the brief of the latest commit
against its first parent.

The order `triage` uses and the import graph's claim to predict what changes together are tested on history, not
assumed. The test runs on any repository, and [the backtest](docs/guide/backtest.md) in the guide is its output on three:

```bash
python3 tools/backtest.py path/to/repository --months 12
```

The warning `check` gives about a name a deletion left behind is tried the same way, on every deletion in a
repository's history, with what later commits did about each name:

```bash
python3 tools/deletions.py path/to/repository --days 365
```

The brief's *who can look* is held against who actually reviewed, on a repository's own pull requests through the
GitHub command line, and [the reviewer match](docs/guide/reviewer-match.md) in the guide is its output on two, and the
third repository on which it had nothing to judge:

```bash
python3 tools/reviewer_match.py collect owner/name path/to/checkout --out pulls.json && python3 tools/reviewer_match.py score pulls.json path/to/checkout
```

A release is a tag. Bump `version` in `pyproject.toml` and `keika/__init__.py`, head the changelog section with the
version and the day, then `git tag v0.4.0 && git push origin v0.4.0`: `.github/workflows/release.yml` checks that the
tag is the version the code states, builds the sdist and the wheel, installs the wheel on 3.11 and 3.12 and runs it,
publishes to PyPI through trusted publishing (nothing secret in the repository; once, on PyPI, the project's trusted
publisher is set to this repository's `release.yml` with environment `pypi`), and creates the GitHub release with the
changelog section and the files.

## License

MIT
