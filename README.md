# keika.

**Review evidence and project memory for the coding agent you already use.**

Keika reads code and git, carries what a project learned between agent sessions, checks proposed tool calls against
rules, and records the activity a host reports. One open-source plugin, one Python distribution, no runtime
dependencies. Python 3.11 or newer and git.

```text
Your editor or agent ── MCP tools / skill / host hooks ── Keika
                                                        ├─ review evidence
                                                        ├─ project memory
                                                        ├─ tool-call rules
                                                        └─ reported usage
```

The host keeps the editor, the conversation, the model, execution, approvals and the sandbox. Keika adds facts and
state to that workflow. [Scope and consolidation](docs/design/unified-plugin.md) records what ships and what was
left out; [platforms](docs/guide/platforms.md) distinguishes protocol support from a live-host check.

## Try this checkout

```bash
python3 scripts/keika --help
python3 scripts/keika brief --since main
python3 scripts/keika mcp --root /absolute/path/to/your/repository
```

`python3` must be Python 3.11 or newer. Replace it with `python3.12` or your environment's interpreter if needed.
The plugin launcher uses the code beside it: no separate Memory, Meter or Guard installation is needed.

To install this checkout as one distribution:

```bash
python3 -m pip install .
keika brief --since main
```

This consolidation is on a development branch; the published package and default branch may still have the earlier
feature set. The existing manifests at the root package the same source for agent plugin hosts. A host without a
native plugin format can start `keika mcp --root /absolute/path/to/repository` as a local stdio MCP server.

## Four capabilities

| Need | CLI | MCP | Boundary |
|---|---|---|---|
| Review a change with evidence | `impact`, `triage`, `check`, `brief`, `landed`, `why` | `keika_impact`, `keika_triage`, `keika_check`, `keika_brief`, `keika_landed`, `keika_why` | static reachability and git evidence; a clean result is not proof |
| Carry knowledge between agents | `memory list`, `memory add`, `memory use`, `memory learn` | `memory_recall`, `memory_write` | off per project until enabled; source attached; personal entries from agents wait for confirmation |
| Check a proposed tool call | `guard list`, `guard check` | `guard_check` | advisory until a host calls it before execution and enforces the verdict |
| Read reported usage | `usage`, `usage on`, `usage import FILE` | `usage_summary` | opt-in; only reported activity; missing cost stays unknown |

`scan` and `graph` explain the repository itself. Each analysis command can write JSON; `brief` can write a
self-contained HTML page. The existing [guide](docs/guide/README.md) explains the analysis, its sources and limits.

## Memory

```bash
keika memory --project /path/to/project use       # agents may recall
keika memory --project /path/to/project learn     # agents may recall and write durable entries
keika memory --project /path/to/project off
```

Memory keeps sources, code spans, corrections and an audit in a local store outside repositories. Worktrees share
their project's identity. A project works without a project registry or a running service. The old registry can
still supply optional module groups; project and personal memory need none.

The plugin does not register background transcript distillation: enabling memory does not start a model or submit
transcripts. The imported manual distillation and panel APIs remain internal compatibility code, outside the
supported plugin workflow. [Memory API and storage](docs/memory/memory.md).

## Rules and usage

```bash
printf '%s\n' '{"kind":"execute","commands":["git push origin main"]}' | keika guard check
keika usage on
keika usage import /path/to/host-otlp-export.json
keika usage --project /path/to/project --format json
```

Guard's exit code is 0 for no matching rule, 1 for hold/refuse, and 2 for invalid input or rules. A result always
says `enforced: false`: merely installing an MCP server cannot intercept another tool. Native pre-execution
adapters are follow-up work. The imported [rules specification](docs/guard/rules.md) describes the rule format;
its historical Host UI and runner sections are not shipped here.

Hooks record edit/stop events while usage is enabled. Token and cost reports require actual host data: importing a
JSON export does not infer missing calls. No telemetry receiver or model gateway starts, and usage limits do not
enforce a platform's spend. [Meter's storage and parsing](docs/meter/usage.md) includes historical gateway/panel
integration; the CLI import and MCP summary above are the supported paths in this plugin.

## Develop

```bash
python3 tools/test_all.py
node --test editors/vscode/test/*.test.js
```

The suites isolate their stores in temporary directories. Model-facing tests use stand-ins; no model inference,
model download, paid API call or platform configuration is needed. The VS Code extension is an optional view in an
existing editor, not an editor maintained by Keika.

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
keika brief --since main --format html --out brief.html
```

Open `brief.html` offline. Expand each file's reason, owners and definitions, each finding's evidence, and the
complete JSON. Candidate tests stay separate from host-supplied results, and the page says which changed definitions
a candidate test names and which none does; a report is not verified against the current code snapshot. Use
`--since HEAD` for uncommitted work.

Each page has a guide page of its own: [the brief](docs/guide/brief.md), [what landed](docs/guide/landed.md), and for
the system [scan](docs/guide/scan.md), [the modules](docs/guide/graph.md), [who maintains it](docs/guide/ownership.md)
and [what one change can reach](docs/guide/impact.md). What static analysis cannot see stays explicit in
[the limits](docs/guide/limits.md). There is no composite risk score.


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


## Project

MIT, including the consolidated modules. [Contributing](CONTRIBUTING.md), [changelog](CHANGELOG.md),
[source revisions](docs/design/unified-plugin-sources.json), [security](SECURITY.md).

The earlier desktop, engine, embedded editor, agent runner, model gateway and marketing site are not part of this
release. The original repositories and their history remain intact while the unified branch is reviewed. No
separate product family or private-core dependency is needed to run this plugin.
