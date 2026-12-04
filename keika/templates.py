"""Text written into a repository by `keika integration install`. Kept as strings so the tool works from a zipapp too.
The three workflows pin the Keika that installed them, so `integration status` says `installed-outdated` after an
upgrade and `integration update` refreshes the pin."""

import json

from . import __version__

CONFIG = """\
# Keika configuration. Every option is optional; see `keika scan --help`.

# A file touched within this many days is ACTIVE.
# active_days = 90

# A file untouched this long that few others use is DORMANT.
# dormant_days = 365

# Files that look unused but must stay: public API of a library, plugin entry
# points, anything loaded by name from outside the repository. Globs, `*` crosses `/`.
# keep = ["src/mypkg/api/*", "plugins/*"]

# Files to leave out of the analysis entirely.
# exclude = ["vendor/*", "**/generated/*"]

# Extra entry points: a module name or a file path.
# entry = ["mypkg.cli", "scripts/release.py"]

# Ownership: an author with no commit anywhere in the repository for this many days
# no longer counts as someone who maintains the code.
# owner_inactive_days = 180

# Review load: how much code changed in this many days, against the same number of days before.
# 0 turns it off.
# review_days = 30

# Commit authors that never own code, matched against name or email, ignoring case.
# Bots such as dependabot are ignored already. A .mailmap merges one person's addresses.
# ignore_authors = ["release-script*", "*@ci.example.com"]

# Agent hooks (the plugin, or `keika integration install --agent claude-hooks`, `codex-hooks`,
# `copilot-hooks`): where the findings of `check` on the uncommitted work go when the agent stops.
# "inform" shows them to you; "block" hands them to the agent first, once, and to you after that.
# In Cursor, Kiro and Antigravity the stop hook can speak only to the agent, and does either way.
# stop_hook = "inform"

# Between runs, what the analyzers read from each file is kept in your cache directory, keyed by
# the file's content, so a second run parses only what changed. It changes no result. false reads
# everything every time; `--no-cache` does so once.
# cache = true
"""

SKILL = """\
---
name: keika
description: Inspect repository structure, static reachability, Git activity and ownership when planning a change, reviewing its impact, investigating unused code or prioritizing maintenance.
---

# Keika

Keika reports five things about a repository: how much code there is, how recently it
changed, whether anything still reaches it, who has been maintaining it, and how its modules depend on
each other. Its analysis queries only read the repository.

Pick the query by the task, and do not start every task with a full scan:

- not sure which moment it is: `keika` alone picks from the state of the repository, the brief of the change in hand or what landed when there is none
- about to edit a file or directory: `keika impact <path>` for possible dependents, candidate tests and maintainers
- preparing or doing a review: `keika triage --since <base>` for which changed files deserve a person first
- finishing a change: `keika check --since <base>` for what it did to the structure
- handing a change to a person: `keika brief --since <base> --ran "<check: result>"` for one page with both
- looking back at a month of changes: `keika landed --days 30` for every change on the branch, who brought it, what it asked of a reviewer and what followed; `--format html` for one page with the figures
- checking a claim about one file: `keika why <path>` (`--format json` gives the same facts as data, with each definition and the reaching tests whose code names it)
- getting to know a repository, or planning a cleanup: `keika scan` and `keika graph`

When Keika is connected as an MCP server (`keika mcp`), the same questions are the tools `keika_scan`,
`keika_why`, `keika_impact`, `keika_graph`, `keika_triage`, `keika_check`, `keika_brief` and `keika_landed`; each returns the command's
JSON as structured content and its text as content, and `keika_repos` lists the checkouts the server reads.

When the hooks are installed (the Keika plugin brings them; `keika integration install --agent claude-hooks`,
`codex-hooks`, `copilot-hooks`, `cursor-hooks` or `kiro-hooks` writes them into the project), what a code file
can reach arrives by itself after you edit it, once per file, and what the uncommitted work did to the structure
when you stop; what arrives that way needs no command. Without them, ask with the commands above.

## Run it

For a repository overview:

```bash
keika scan . --format json
```

The JSON goes to stdout; add `--out <file>` only when a task needs the report as a file. If `keika` is not on
PATH, try `python3 -m keika ...`; if that fails too, the capability is unavailable: say so and follow the
project's policy, and do not install or download anything to make a routine query work.
Use `--format json` for structured query results; default text/Markdown is for reading. `scan` also supports
`--format html --out report.html` for a self-contained overview with the module graph and an impact explorer.

Select the intended repository root with `--repo <root>` (`scan` and `graph` also take it as their first
argument). Before combining saved reports, check `meta.repo`, `meta.git` and, for change queries,
`meta.change`: HEAD, the revision used for history and the comparison base can differ. Missing or skipped
analysis is unavailable evidence, not an empty success.

For a scan, read `summary` (sizes, status counts, orphan share), `cleanup.orphan_files`,
`cleanup.test_only_files`, then `hotspots` and `directories` for where change is concentrated,
and `ownership` for who maintains what.

## Dependencies and blast radius

```bash
keika graph . --format json
keika impact <file-or-directory> --format json
```

`graph` rolls the import graph up into modules (directories, split by size; `--module-depth N` fixes the
depth). Read `cycles` for areas needing joint context; each lists heuristic candidates to cut or invert
(`cut`, with an example reference to inspect), not an approved architecture change.
`modules[].used_by` is how many modules depend on one: a change in a module with a high `used_by` needs
more context. `--level file` gives file pairs; `--format mermaid` or `dot` draws the modules. This legacy graph
excludes Python parent-package and inferred edges, while JS/TS can include resolved string/dynamic references.
Do not assume its edges match either impact policy.

`impact` follows relationships backwards. Its default `all` policy includes recognized imports, Python parent
packages, supported dynamic patterns, string references and unclassified plugin edges. Read `edges.policy` and
`edges.hops` with the counts. `edges.imports_only` gives the narrower code/test counts at the same hop limit;
`edges.references` shows counted, capped examples of inferred or unknown edges. These describe the frontier
visited, not every such edge in the repository.

When a review question needs the import-based view, use `keika impact <path> --edges imports --format json`.
It keeps recognized dependency syntax and Python parent packages: importing `a.b.c` can run `a/__init__.py`.
It excludes string, computed/glob and unknown edges; `edges.excluded` and `edges.unclassified` disclose those
encountered. Evidence labels describe syntax, not execution: Python literal `import_module("pkg.mod")` currently
counts as a string, while JS literal `import("./x")` is recognized dependency syntax. Keep the broad evidence
available when narrowing; fewer dependents do not establish that other files are unaffected.
If an older CLI lacks the flag or evidence fields, state that limitation and use the available broad facts;
do not label them import-only or install another version to complete a routine query.

`dependents.by_distance` counts selected edges; `--hops 1` keeps one-step dependents. `depends_on` is a separate
one-step forward summary, not the reverse walk. `owners` supplies maintenance history for the project's review
process. `tests.paths` and triage's `tests.nearest` are candidate paths, not commands or execution records: map
them to the project's test runner and retain its required checks. Empty, shortened or narrowed lists do not
justify skipping other tests. Record actual test results separately. Runtime wiring and external consumers
can remain invisible under either policy.

## Triage a change

```bash
keika triage --since <base> --format json     # a branch against its base; without --since, against the default branch
```

Run it before you open a change and before you review one. `files` is the changed code, most active first: files
that were committed to most in the last 90 days, then by lines changed. Fix and revert history (`fixes_90`),
`dependents`, `owners` and `flags` are context shown beside the order, not part of it. Each row's `symbols` names
the functions and classes the change touched in that file (`added`, `changed`, `removed`, `module_level`; Python,
JavaScript and TypeScript, other files say `available: false` with the reason), so a reviewer can go to the definition
rather than the file, and `symbols.named_in` maps each of those definitions to the candidate tests whose code uses its
name (a mention, not an assertion; names too short to search are under `unsearched`). `ripple` is code outside the
change that imports the changed files, `tests.nearest` are candidate tests, `reviewers` are the people, other than the
authors, who committed to the changed files in the last year, most commits first, then those who maintain them,
`regulars` are the repository's busiest committers of the last 90 days with their share of its commits (where a few
people review everything, they are the reviewers whatever the files), and `nobody_else_can_look` lists files only the
author maintains. `companions` (and each row's `companions.usually_with`) are the files that changed in half or more
of a changed file's commits in the last year, three at least, but are not in this change, such as the test beside the
module or the changelog: ask whether they should be, and say so where the change is described; a companion is a prompt
to check, not a rule. A flag
`no active owner` means nobody who maintains the file has committed lately: say so where the change is described, so
a person can decide who looks, and do not pick a reviewer from its last maintainers; whether that pauses the work is
the team's policy, not the tool's. History is read up to the base, so the change's own commits do not count. It is a
prompt about where to look, not a verdict.

## Check a change's structure

```bash
keika check --since <base> --format json --fail-on never     # without --since, against the default branch
```

Run it when a task is done and before the change is opened. It compares the base of the change with the working
tree and lists what the change did to the structure, `findings` ordered by `severity`. With `--fail-on never` the
exit code stays 0 and the findings are yours to read; `--fail-on block` exits 1 on certain breakage and is for
projects that have explicitly turned that gate on, not a default. `block` flags a static reference to a deleted file:
`dangling-import` means a file the change deleted is still imported by files it did not touch, so restore it or
update the importers. `warn` needs a decision: `new-cycle` and `cycle-grew` name the new dependency that closed the
loop, `new-orphan` is a new file nothing reaches (`how: stranded` is a file the change cut the last link to, with
`was_reached_from` and the kind of each link), `dangling-reference` is a deleted or moved file that an untouched file
still names: a config or a script (update the name, or restore the file), a string or a dynamic import (a guess that it
is loaded at run time: check the name first), or only documentation (then `info`: update the text), and
`no-active-owner` is changed code nobody active maintains (`needs_human`: a person decides who
looks at it; do not pick a reviewer from its last maintainers, and do not stop on your own unless the team asks for
that). `info` is the rest. Findings are bounded by static analysis and its language coverage; a clean result is not proof.

## Hand a change over

```bash
keika brief --since <base> --ran "<command>: <result, exit code>"     # one page for the person; --format json for the data
keika brief --since <base> --report junit.xml                           # the candidate tests against the report your test run wrote
keika brief --since <base> --coverage coverage.xml                      # the changed lines against the coverage report it wrote
```

Run it when the change is ready for a person. It is triage and check from one analysis, in one page: the base,
HEAD, the commits on the way in their authors' words and the uncommitted files in scope; the changed files to look
at first with the reasons; the findings; the candidate tests kept apart from the checks that ran; who can look;
and what needs a person. Every shortened list carries its count, and the JSON holds the whole `triage` and `check`
objects, so nothing is filtered away. Record what you actually ran with `--ran`, one per check, with its result and
exit code, verbatim, or hand over the JUnit XML your test run wrote with `--report` (pytest `--junitxml`, jest-junit):
it marks each candidate test passed, failed, skipped or not run, and a failed or missing one becomes an item for a
person. Hand over the coverage report the run wrote with `--coverage` (Cobertura or Clover XML, lcov, coverage.py's
JSON): the lines the change added or changed are held against the statements that ran, and the ones no recorded test
executed, or in a changed file the report does not measure, become items too. Without any of them the page says that
no check was recorded, and it never infers an execution from the candidate tests. Put the page in the change's description, or hand the JSON to the reviewer's tools; it is a reading aid, not a
verdict, and the diff is still theirs to read.

## Ownership

`ownership` is inferred from git: each commit credits its author with the files it touched, recent
commits weighing more, so an owner is whoever has maintained a file lately. It says who has been
changing the code, not who is accountable, and git cannot tell who reviewed.

- `directories[].owners` lists the people behind each directory with their share and `idle_days`
  (days since their last commit anywhere in the repository). `ownership` is `owned`,
  `no-active-owner` (the people still active hold under 20% of the maintenance) or `unknown`.
- `ownership.needs_owner_files` is live code nobody active maintains: name it in the change description so a
  person can assign it, and do not pick a reviewer from it; a missing owner is a reason for care, not a rule to
  stop. `ownership.codeowners` compares CODEOWNERS with the commit history (`uncovered_files`, `differing_files`).
- Orphan rows carry `owner` and `owner_idle_days`: that is who to ask before deleting. An owner who
  is gone is a reason to be careful, not permission to delete.
- To find who to ask about a path, use `keika why <path>`: its `owners:` line lists who maintains it
  and marks anyone who has gone silent.
- Authors are matched by name; a `.mailmap` fixes merged or split people. Bots are ignored.

## Review load

`review` counts the lines that changed in code files over the last `review_days` days (30) against the days before,
per area (a directory, split by size). It measures how much review the changes ask for, not who reviewed: git
cannot see that.

- `areas[]` has `lines`, `previous_lines`, `commits`, `authors`, `outside_share` (the share of the people's lines
  written by someone who is not among the area's owners) and `ownership`. Read `outside_share` with `owners`:
  where ownership is spread thin, most changes are by "outsiders".
- `unowned` is the lines that landed where nobody active maintains the code. Raise it with a human; do not pick a
  reviewer there.
- `reviewers[]` are the people who maintain the areas others changed, by `inbound_lines`; `active: false` means
  they have gone quiet. Use it to decide whom to ask or tell, not as an assignment.
- `largest_changes[]` are the biggest single commits: where to start when review time is short. Commits touching
  `totals.bulk.threshold` or more files are reported apart under `totals.bulk`.

## Statuses

- ACTIVE: touched in the last `active_days` (default 90).
- STABLE: not touched recently, but other code depends on it. Normal; leave it alone.
- DORMANT: untouched for `dormant_days` (default 365) and barely used.
- ORPHAN: no entry point, test or config reaches it. A cleanup candidate, not a verdict.

## Cleanup workflow

1. Start with orphan files whose `confidence` is `high`. `medium` and `low` carry a reason in
   `notes` (recently modified, mentioned in docs, lives under `scripts/`); show those to a human first.
2. For each candidate run `keika why <path>`. It shows who depends on the file, what config names
   it, and what else would be stranded by deleting it.
3. Search the repository yourself for the module name and its public symbols: a static scan can miss string
   lookups, registries and entry points, and cannot see consumers outside this repository.
4. If it is really unused, delete it in a small change (one cluster of related files per change)
   and run the tests. If it is intentionally kept, add it to `keep` in `.keika.toml` with a comment.
5. For `test_only_files`, ask whether production code lost its caller. Do not delete tests to make
   the number go down.

## Do not

- Delete anything from a single scan without step 2 and step 3.
- Treat DORMANT or low activity as proof that code is unused. Reachability supplies cleanup candidates within its coverage.
- Remove files a library exports to its users; list them under `keep` instead.

## Shared memory, rules and reported usage

Use `memory_recall` at the start of work, or `keika memory list`; memory is off in a project until the person enables it with `keika memory use` (read) or `keika memory learn` (read and write). Use `memory_write` only for a durable lesson, convention or decision with its source; cross-project personal entries wait for confirmation. No background transcript distillation is registered by the consolidated plugin.

Use `guard_check` to inspect a proposed tool call. It returns a rule verdict; it does not intercept other tools. Do not claim a held or refused action was blocked by the platform unless an enforcing host adapter ran before it. The host owns execution, approvals and the sandbox.

Use `usage_summary` or `keika usage` for reported activity. Reporting is opt-in (`keika usage on`); host OTLP JSON can be ingested with `keika usage import FILE`. Missing costs stay unknown. A report is neither a provider invoice nor proof that a budget was enforced.
"""

AGENTS_BLOCK = """\
## Repository health (Keika)

Choose repository evidence for the task: `keika impact <path>` for a file or directory change,
`keika triage --since <base>` for review attention, `keika check --since <base>` for structural effects,
`keika brief --since <base> --ran "<check: result>"` for the one page that hands a change to a person,
and `keika scan . --format json` with `keika graph` for orientation or cleanup. Use the project's base
and gate policy; a full scan is not required for every edit.

Impact's default includes imports, parent packages and inferred references. Its `edges` data explains the
sources and compares import-only counts; use `--edges imports` when that narrower view answers the question.
It retains Python parent packages, but excludes string, dynamic and unknown evidence. Keep the broad evidence
and analysis limits visible. Candidate tests are paths to map to the project's runner, not execution records
or a complete test plan; retain required checks and report what actually ran. Maintenance history suggests
review context, not an assignment.

Before deleting a cleanup candidate, use `keika why <path>` and a repository-wide search. Static analysis
can miss runtime wiring and external consumers; activity alone does not establish disuse. Files intentionally
kept can go under `keep` in `.keika.toml`. Delete in small changes and run the project's tests.
"""

# The entry in `.mcp.json`, the project file Claude Code, Copilot's CLI and VS Code's Copilot runtime read (the receipt
# records the entry, not the file); `type` is the standard's name for a command, which all three take.
MCP_SERVER = {"type": "stdio", "command": "keika", "args": ["mcp"]}  # key mcpServers.keika
# The same entry without `type`, for the hosts whose own project file `integration status` tells you to paste it into
# (Cursor, Kiro, Junie, Roo Code, Warp, Factory, Windsurf, a business plan's Gemini CLI); their files take it as it is.
PLAIN_SERVER = {"command": "keika", "args": ["mcp"]}
# The editor-managed file of VS Code's deprecated Local harness, `servers` with a `type`; its Copilot runtime reads
# `.mcp.json` instead.
VSCODE_SERVER = {"type": "stdio", "command": "keika", "args": ["mcp"]}  # `.vscode/mcp.json`, key servers.keika
# Copilot's cloud agent and code review share the repository's MCP settings (Settings, Copilot, MCP servers); this is
# the JSON to paste there (`type` local for a command it runs itself, `tools` required; code review uses only tools
# that declare themselves read-only, which all of Keika's do). docs.github.com, read 2026-11-30.
COPILOT_AGENT_SERVERS = {"mcpServers": {"keika": {"type": "local", "command": "keika", "args": ["mcp"], "tools": ["*"]}}}
CODEX_MCP_COMMAND = "codex mcp add keika -- keika mcp"  # Codex keeps MCP servers in the user's configuration, not the project's

# The lifecycle hooks, one file shape per host, each running `keika hook` with the host named (`--host`) so that the
# answer comes back as that host's JSON, or as nothing. Claude Code (`.claude/settings.json`) and Codex
# (`.codex/hooks.json`) read one shape, one matcher group per event, and Codex sends and takes Claude Code's fields,
# so the command names no host there. `PreCompact` gets no answer: it is run so that a package listening to the hooks
# (`keika.hooks`) hears the conversation before the host shortens it.
HOOKS = {
    "PostToolUse": {"matcher": "Edit|Write", "hooks": [{"type": "command", "command": "keika hook", "timeout": 60}]},
    "Stop": {"hooks": [{"type": "command", "command": "keika hook", "timeout": 120}]},
    "PreCompact": {"hooks": [{"type": "command", "command": "keika hook", "timeout": 30}]},
}
# Copilot (the CLI, VS Code, the cloud agent) reads every `.github/hooks/*.json`, so this file is Keika's own. The
# PascalCase event names ask for the fields Claude Code sends, and `Edit|Write` is read with Claude Code's matcher
# rule (docs.github.com, hooks reference, read 2026-11-30).
COPILOT_HOOKS = {
    "version": 1,
    "hooks": {
        "PostToolUse": [{"type": "command", "matcher": "Edit|Write", "command": "keika hook --host copilot", "timeoutSec": 60}],
        "Stop": [{"type": "command", "command": "keika hook --host copilot", "timeoutSec": 120}],
        "PreCompact": [{"type": "command", "command": "keika hook --host copilot", "timeoutSec": 30}],
    },
}
COPILOT_HOOKS_FILE = json.dumps(COPILOT_HOOKS, indent=2) + "\n"
# Cursor reads `.cursor/hooks.json`, one shared file: `version` 1, then one list per camelCase event, where `Write` is
# every edit of a file. Keika adds one entry per event next to yours (Cursor's documentation, read 2026-11-30).
CURSOR_HOOKS = {
    "postToolUse": {"command": "keika hook --host cursor", "matcher": "Write", "timeout": 60},
    "stop": {"command": "keika hook --host cursor", "timeout": 120},
}
CURSOR_HOOKS_FILE = {"version": 1}  # what the file holds besides the hooks when Keika has to create it
# Kiro (the IDE, the CLI, the Web) reads every `.kiro/hooks/*.json`: `version` "v1" and a list of hooks, `write` being
# the category of its editing tools (Kiro's documentation, read 2026-11-30).
KIRO_HOOKS = {
    "version": "v1",
    "hooks": [
        {"name": "keika-after-edit", "description": "what the edited code file can reach, once per file and session", "trigger": "PostToolUse", "matcher": "write", "action": {"type": "command", "command": "keika hook --host kiro"}, "timeout": 60},
        {"name": "keika-at-stop", "description": "what the uncommitted work did to the structure, once per finding and session", "trigger": "Stop", "action": {"type": "command", "command": "keika hook --host kiro"}, "timeout": 120},
    ],
}
KIRO_HOOKS_FILE = json.dumps(KIRO_HOOKS, indent=2) + "\n"

COPILOT_SETUP = """\
# Copilot's cloud agent and code review run in GitHub Actions; this job runs there before they start and installs
# Keika, so that the `keika mcp` server of the repository's MCP settings and the hooks of .github/hooks/keika.json
# exist. Installed by `keika integration install --agent copilot-setup`; the job must be called copilot-setup-steps,
# and the file counts once it is on the default branch.
name: Copilot Setup Steps

on:
  workflow_dispatch:
  push:
    paths:
      - .github/workflows/copilot-setup-steps.yml
  pull_request:
    paths:
      - .github/workflows/copilot-setup-steps.yml

jobs:
  copilot-setup-steps:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install keika==__VERSION__
""".replace("__VERSION__", __version__)

REPORT_WORKFLOW = """\
# Keika's weekly report: the scan of the whole repository, as JSON and as one HTML page, kept as a workflow artifact
# and summarised on the run. Installed by `keika integration install --agent report`.
name: keika report

on:
  workflow_dispatch:
  schedule:
    - cron: "0 6 * * 1"

permissions:
  contents: read

jobs:
  report:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0 # activity and ownership need the whole history
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install keika==__VERSION__
      - name: Scan
        run: |
          keika scan . --format json --out keika-report.json
          keika scan . --format html --out keika-report.html
          keika scan . | tee -a "$GITHUB_STEP_SUMMARY" > /dev/null
      - uses: actions/upload-artifact@v4
        with:
          name: keika-report
          path: |
            keika-report.json
            keika-report.html
""".replace("__VERSION__", __version__)

REVIEW_WORKFLOW = """\
# Keika's review brief on every pull request: the page that hands the change over, as one comment that is updated in
# place on every push (from a fork, whose token cannot comment, the page is in the run's summary instead), and the
# structural findings as a SARIF file kept with the page as an artifact. The base is the pull request's own, never an
# assumed branch name. Installed by `keika integration install --agent review`; the file is yours once edited.
name: keika review

on:
  pull_request:

permissions:
  contents: read
  pull-requests: write # the comment

concurrency:
  group: keika-review-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  brief:
    runs-on: ubuntu-latest
    env:
      BASE: ${{ github.base_ref }}
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ github.event.pull_request.head.sha }} # the branch as pushed, not the merge commit the event carries
          fetch-depth: 0 # the base, and the history up to it
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install keika==__VERSION__
      - name: Brief
        run: |
          keika brief --since "origin/$BASE" --out keika-brief.md
          cat keika-brief.md >> "$GITHUB_STEP_SUMMARY"
      - name: Comment
        if: github.event.pull_request.head.repo.full_name == github.repository # a fork's token cannot comment
        env:
          GH_TOKEN: ${{ github.token }}
          REPO: ${{ github.repository }}
          NUMBER: ${{ github.event.pull_request.number }}
          HEAD_SHA: ${{ github.event.pull_request.head.sha }}
          RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}
        run: |
          marker='<!-- keika:review -->'
          {
            printf '%s\\n' "$marker"
            cat keika-brief.md
            printf '\\n_`keika brief --since origin/%s` at %s, by [this run](%s); updated on every push._\\n' "$BASE" "${HEAD_SHA:0:9}" "$RUN_URL"
          } > keika-comment.md
          existing=$(gh api "repos/$REPO/issues/$NUMBER/comments" --paginate --jq ".[] | select(.body | startswith(\\"$marker\\")) | .id" | head -n 1)
          if [ -n "$existing" ]; then
            gh api --method PATCH "repos/$REPO/issues/comments/$existing" -F body=@keika-comment.md --silent
          else
            gh api --method POST "repos/$REPO/issues/$NUMBER/comments" -F body=@keika-comment.md --silent
          fi
      - name: Check
        # --fail-on block fails the job when a deleted file is still imported; turning that gate on is the team's choice
        run: keika check --since "origin/$BASE" --format sarif --locationless omit --fail-on never --out keika-check.sarif
      - uses: actions/upload-artifact@v4
        with:
          name: keika-review
          path: |
            keika-brief.md
            keika-check.sarif
      # For the findings as code-scanning alerts, on a repository where code scanning is on: add
      # `security-events: write` to the permissions above and this step.
      # - uses: github/codeql-action/upload-sarif@v3
      #   with:
      #     sarif_file: keika-check.sarif
      #     category: keika
""".replace("__VERSION__", __version__)
