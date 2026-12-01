# Integration: skills, AGENTS.md, MCP, hooks, configuration, workflows

`keika integration` installs the agent skill for Claude Code, Codex or Copilot, one marked block in `AGENTS.md`, the
entry that points a host at the [MCP server](mcp.md), the [hooks](hooks.md) five hosts run, a starter configuration
file, the workflow that installs Keika where Copilot's cloud agent and code review run, a weekly report workflow or
the review brief on every pull request, with a receipt, and takes it out again.

```bash
keika integration install --agent claude --agent codex --dry-run   # show the plan, write nothing
keika integration install --agent claude --agent codex             # project skills for Claude Code and Codex
keika integration install --agent agents                           # one marked block in AGENTS.md
keika integration install --agent copilot                          # the skill where Copilot reads it: CLI, VS Code, cloud agent, code review
keika integration install --agent mcp --agent vscode               # .mcp.json and .vscode/mcp.json entries for the server
keika integration install --agent cursor --agent gemini             # the same entry in Cursor's and Gemini CLI's project files; also junie, roo, kiro, warp, factory
keika integration install --agent claude-hooks --agent codex-hooks # the hooks each host runs: impact after an edit, findings at a stop
keika integration install --agent copilot-hooks --agent cursor-hooks --agent kiro-hooks # the same, in the files Copilot, Cursor and Kiro read
keika integration install --agent config                           # a .keika.toml with every option commented out, to start from
keika integration install --agent copilot-setup                    # the workflow that installs Keika where Copilot's cloud agent and code review run
keika integration install --agent report                           # a weekly scan workflow that keeps the report
keika integration install --agent review                           # the brief as one comment on every pull request
keika integration status                                           # what is installed and whether it changed
keika integration update                                           # refresh files that are still as installed
keika integration remove                                           # take everything out again
```

Every form takes the project root as `--repo PATH` or as its first argument (default: the current directory).

`integration` keeps a receipt, `.keika-integration.json`, at the project root: which profiles are installed
(`claude` writes `.claude/skills/keika/SKILL.md`, `codex` writes `.agents/skills/keika/SKILL.md`, `agents`
inserts one marked block into `AGENTS.md`, `copilot` writes `.github/skills/keika/SKILL.md`, `mcp`
adds the `mcpServers.keika` entry to `.mcp.json`, `vscode` the `servers.keika` entry to `.vscode/mcp.json`, `cursor`,
`gemini`, `junie`, `roo`, `kiro`, `warp` and `factory` the `.mcp.json` entry to the project file each of those hosts
reads (`.cursor/mcp.json`, `.gemini/settings.json`, `.junie/mcp/mcp.json`, `.roo/mcp.json`, `.kiro/settings/mcp.json`,
`.warp/.mcp.json`, `.factory/mcp.json`),
`claude-hooks` adds Keika's two hook groups to `.claude/settings.json`, `codex-hooks` to `.codex/hooks.json` and
`cursor-hooks` to `.cursor/hooks.json`, `copilot-hooks` writes `.github/hooks/keika.json` and `kiro-hooks`
`.kiro/hooks/keika.json`,
`config` writes `.keika.toml`, `copilot-setup` writes `.github/workflows/copilot-setup-steps.yml`, `report` writes
`.github/workflows/keika-report.yml` and `review` writes `.github/workflows/keika-review.yml`),
the hash of every file it wrote, the exact bytes it inserted into `AGENTS.md`, the entry or the hook groups it added
to a JSON file and the directories it created. Only what the receipt records is ever updated or removed. A file that
already exists is a conflict, even when it is byte-identical to the template; a recorded file you edited is yours
and is left alone; text you add outside the block survives `update` and `remove`; a shared file that was there
before is never deleted. Every command plans and checks all its targets first and writes nothing when any of them
conflicts (exit 1, with the plan); `--dry-run` shows the same plan without writing; `--format json` gives it as
data; single files are replaced atomically and an ordinary failure is rolled back, which is not a cross-file
transaction. Installing files does not prove a running host has discovered them: start a new session in the
project afterwards. Nothing else is touched: no `.gitignore` line, no network, no hook you did not ask for. It works
in an empty or non-git project too.

`keika integration status .` also says, per host (Claude Code, Codex, Copilot, editors reading
`.vscode/mcp.json`), which installed file carries its instructions, which one points it at the server, which one
holds its hooks (for the hosts that run them), and what is left to do; for a host whose server configuration is not in the project it prints the line to run or the JSON
to paste. The MCP guide has the [profiles and what each host reads](mcp.md#pointing-each-agent-at-it).

Updating Keika itself does not rewrite installed instructions. For receipt-managed integrations,
`keika integration status .` reports `installed-outdated` when the bundled instructions have changed.
Preview with `keika integration update . --dry-run`, then run `keika integration update .` to refresh
unchanged managed files and blocks. User-modified content remains a conflict; review and reconcile it yourself.
The updated skill explains impact's evidence sources and `--edges imports`, while candidate tests remain
subject to the project's runner and required checks.

Five profiles put Keika into the agent's own loop. `claude-hooks`, `codex-hooks` and `cursor-hooks` add one entry
per event (after an edit, and at a stop) to the hooks file each host reads, next to whatever hooks and settings are
there already, and `remove` takes exactly those entries out again; `copilot-hooks` and `kiro-hooks` write a file of
Keika's own among the ones those hosts read. Each entry runs `keika hook` with the host named, so that the answer
comes back in the host's JSON. What the hooks say, when they are silent, what they cost and how the hosts guard
them is on the [hooks page](hooks.md).

Four profiles are not an agent's. `config` seeds `.keika.toml` with every option commented out, and the file is
yours from the moment it is written: `status` reports it `installed-current` whatever it says, `update` never
rewrites it, a deleted one is forgotten rather than recreated, and `remove` deletes it only while it is untouched
and otherwise just stops recording it. An existing `.keika.toml` is a conflict for `install` and is never listed as
unmanaged.

`report` writes a workflow that scans the repository every Monday and on demand, summarises the report on the run
and keeps the JSON and the HTML page as an artifact. `review` writes a workflow that runs on every push to a pull
request: it checks out the branch as pushed with the whole history, runs `keika brief --since origin/<base>` with
the pull request's own base (never an assumed branch name), posts the page as one comment that it finds again by
its marker and updates in place, puts the same page in the run's summary, and keeps it with
`check --format sarif --locationless omit` as an artifact. From a fork, whose token cannot comment, the summary and
the artifact are all there is. The gate (`--fail-on block`) and the upload of the SARIF to code scanning are
commented lines in the file; turning either on is the team's choice, and makes the file yours. Both workflows pin
the Keika that installed them (`pip install keika==<version>`), so after an upgrade `status` says
`installed-outdated` and `update` refreshes the pin; like a skill, an edited workflow is yours and `update` leaves
it alone. This repository runs the review workflow on its own pull requests, installing Keika from the checkout.
The repository is also a [plugin](plugins.md) for Claude Code, Codex, Copilot, VS Code, Cursor, Kiro and Antigravity:
the same skill and server, and in Claude Code, Codex, Copilot and Antigravity the hooks, for every project in one
install, with nothing written
into the project.

`copilot-setup` writes `.github/workflows/copilot-setup-steps.yml`, the job Copilot's cloud agent and code review run
before they start (it has to be called `copilot-setup-steps`, and the file counts once it is on the default branch).
It installs the Keika that wrote it, so that the `keika mcp` server pasted into the repository's MCP settings and the
hooks of `copilot-hooks` exist there; like the other workflows it is pinned, refreshed by `update` and yours once
edited. A repository that has the file already keeps it, as with every file: add `pip install keika` to its steps by
hand.

Copyable recipes for CI artifacts, SARIF uploads, gates and test selection are in
[workflow-recipes.md](../workflow-recipes.md).
