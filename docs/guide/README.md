# Keika guide

Keika reads a codebase and its git history and answers the questions a maintainer asks of a system that grows
faster than anyone can read it. One page per question, each with real output and with what the analysis cannot see. Not sure where to start: `keika` alone picks by the state of the repository; the
page *Which command, when* says how.

## Start

- [Platforms and the unified plugin](platforms.md): MCP, native packaging, hooks and verification boundaries.

- [Getting started](getting-started.md): install, run, or build a single-file copy.
- [Which command, when](when.md): the moment, the command, the MCP tool, and the first thing to read in the output.

## A change in hand

- [Hand a change over: the review brief](brief.md): triage and check on one page, from one analysis, with the
  state the evidence describes and what the host ran kept apart from candidate tests.
- [Triage a change](triage.md): which changed files deserve a person first, and who can look.
- [Check what a change did to the structure](check.md): findings, the exit code for CI, and SARIF.
- [What a change can reach](impact.md): dependents, the tests that reach a file, the evidence behind each edge.

## What landed

- [What landed](landed.md): the changes of the last month, each judged as it landed, with who brought it and what
  followed; per person, and per finding kind what the evaluation foretold.
- [Review load](review-load.md): how much review the recent changes ask for, where, and from whom.
- [Who maintains it](ownership.md): owners from git history, who went quiet, and `CODEOWNERS` against reality.

## The system

- [What is unused: scan and reachability](scan.md): every file's status, and how reachability is decided.
- [How the modules fit together](graph.md): the module graph, the cycles, and the few dependencies to cut.
- [The HTML report](html-report.md): one offline page with the explorer.

## Set up

- [Integration: skills, AGENTS.md, MCP, hooks, configuration, CI](integration.md): every profile installed with a
  receipt, and taken out again.
- [Hooks: Keika while the agent works](hooks.md): what the agent hears after an edit and what you hear when it
  stops, once each, and how the hosts guard it.
- [MCP: Keika as tools](mcp.md): `keika mcp`, the nine tools, their arguments and errors, and the profiles that
  point each agent at the server.
- [In the editor: the VS Code extension](vscode.md): a line over each file, a hover over each definition, the
  commands, and the questions as tools for the chat agent, from one `keika mcp` per workspace folder.
- [Plugins: one install for every agent](plugins.md): the repository is the plugin, for Claude Code, Codex, Copilot,
  VS Code, Cursor, Kiro and Antigravity: the skill, the tools and the hooks, with their own copy of Keika.
- [Configuration](configuration.md): `.keika.toml` and `[tool.keika]`.
- [JSON output](json.md): the objects, `schema_version` and the `meta` block.

## Reference

- [Architecture](architecture.md): the pipeline, one view per command, and how to add a language.
- [The backtest](backtest.md): how the order `triage` uses and the one-import review set were tested, the script that
  runs the test on any repository, and its output on three.
- [The reviewer match](reviewer-match.md): how *who can look* was tested against who actually reviewed, on two
  repositories' pull requests, what that says about the list, and why a third gave the test nothing to judge.
- [Limits](limits.md): what is static, what is invisible, and what to read with care.
- [Formerly tessri, and repolife](formerly.md): what to rename when upgrading from an old name.

Design contracts and acceptance records are in [docs/design](../design/); copyable CI and agent recipes are in
[workflow-recipes.md](../workflow-recipes.md); the examples of a review brief are in [docs/examples](../examples/).
