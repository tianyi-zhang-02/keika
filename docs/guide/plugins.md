# Plugins: Landed in Claude Code and Codex

The repository is a plugin for both hosts: one install brings the [skill](integration.md), the questions as
[MCP tools](mcp.md) and the [hooks](hooks.md) to every project you open, and writes nothing into any of them. The
plugin carries its own copy of Landed and runs it with `python3` (3.11 or newer), so there is nothing to
`pip install`; a Landed installed elsewhere is neither needed nor touched.

## Install

Claude Code, in a terminal (or `/plugin marketplace add tianyi-zhang-02/landed` in a session, then `/plugin`):

```bash
claude plugin marketplace add tianyi-zhang-02/landed
```

```bash
claude plugin install landed@landed
```

Codex, in a terminal (or `/plugins` in a session once the marketplace is added):

```bash
codex plugin marketplace add tianyi-zhang-02/landed
```

```bash
codex plugin add landed@landed
```

Either host sees the plugin from its next session. `claude plugin update landed@landed` and
`codex plugin marketplace upgrade landed` bring a new release: the plugin's `version` is Landed's, so an update
arrives when a release does, not with every commit.

## What arrives

| | Claude Code | Codex |
|---|---|---|
| the skill, `skills/landed/SKILL.md` | `/landed:landed`, and the agent reads it when a task matches its description | discovered from `skills/`, like a skill under `.agents/skills` |
| the tools, one `landed mcp` server | started as `python3 <plugin>/bin/landed mcp --root <project>` | started as `./bin/landed mcp` in the plugin's directory; the server takes the project from the workspace Codex names in each call ([how](mcp.md)) |
| the hooks, `hooks/hooks.json` | run with the plugin: after `Edit` and `Write`, and at `Stop` | listed under `/hooks`, where you trust them; a plugin's hooks are not trusted by being installed |

The nine tools, their arguments and what each returns are on the [MCP page](mcp.md); what the hooks say, once
each per session, is on the [hooks page](hooks.md). `landed_repos` tells you which checkout the server is reading.

## Alongside the project integration

`landed integration install` writes the same skill, hooks and server entry into one project, with a receipt, for a
team that wants them in the repository; the plugin is yours, for every project, and leaves the repository alone.
Having both in a project is harmless: the hook remembers what a session was told, so two sets of hooks still say
each thing once, and the agent reads two copies of one skill.

## Removing

```bash
claude plugin uninstall landed && claude plugin marketplace remove landed
```

```bash
codex plugin remove landed@landed && codex plugin marketplace remove landed
```

## Trying a checkout

`claude --plugin-dir <checkout>` loads the checkout as a session-only plugin; `claude --plugin-dir . mcp list`,
run in the checkout, shows the server connected. `claude plugin validate .claude-plugin/plugin.json --strict`
and the same for `.claude-plugin/marketplace.json` validate the manifests, which CI does on every push. For Codex,
`codex plugin marketplace add <checkout>` then `codex plugin add landed@landed` installs a copy of the checkout
into Codex's cache; a change needs a remove and an add. `tests/test_plugins.py` holds the manifests, the
marketplace files, the hooks and the launcher to what the hosts expect.

## The files

| File | Read by |
|---|---|
| `.claude-plugin/plugin.json` | Claude Code: name, version, the server (inline) |
| `.claude-plugin/marketplace.json` | Claude Code: the marketplace, with the plugin at `./` |
| `plugin.json`, `mcp.json` | Codex: the portable manifest and the server, in the Agent Plugins format |
| `.agents/plugins/marketplace.json` | Codex: the marketplace, with the plugin at `./` |
| `hooks/hooks.json` | both: the same two hooks `integration` installs, through the launcher |
| `skills/landed/SKILL.md` | both: the skill, the same text `integration` installs |
| `bin/landed` | both: `landed` from this checkout, without installing it |

The manifests name `python3`. Where that is not a command (most Windows installs of Python answer to `python`),
the hooks and the server do not start; a `python3` alias or the Store's Python puts that right.
