# Plugins: one install for every agent

The repository is a plugin. One install brings the [skill](integration.md), the questions as [MCP tools](mcp.md) and,
in the hosts that run them, the [hooks](hooks.md) to every project you open, and writes nothing into any of them. The
plugin carries its own copy of Keika and runs it with `python3` (3.11 or newer), so there is nothing to
`pip install`; a Keika installed elsewhere is neither needed nor touched.

The root is an [Agent Plugins 1.0](https://agent-plugins.org) plugin: `plugin.json`, `skills/keika/SKILL.md` and
`mcp.json`, which Codex, Copilot, VS Code, Cursor and Kiro read as they are. Claude Code's and Antigravity's own
manifests sit beside them, so the same checkout installs in each.

## Install

| Host | Install | Brings |
|---|---|---|
| Claude Code | `claude plugin marketplace add tianyi-zhang-02/keika`, then `claude plugin install keika@keika` (in a session: `/plugin marketplace add tianyi-zhang-02/keika`, then `/plugin`) | the skill, the tools, the hooks |
| Codex, and ChatGPT's desktop app | `codex plugin marketplace add tianyi-zhang-02/keika`, then `codex plugin add keika@keika` (in a session: `/plugins`); the app lists a marketplace the CLI added under *Plugins* | the skill, the tools, the hooks |
| Copilot CLI | `copilot plugin install tianyi-zhang-02/keika` (in a session: `/plugin install tianyi-zhang-02/keika`) | the skill, the tools, the hooks |
| VS Code, Copilot Chat | *Chat: Install Plugin from Source* with `tianyi-zhang-02/keika`, or `/plugin install tianyi-zhang-02/keika` in the chat | the skill, the tools, the hooks |
| The Copilot app | *Customize*, the marketplace control, add `https://github.com/tianyi-zhang-02/keika`, then *Install* | the skill, the tools, the hooks |
| Cursor | a clone of the repository at `~/.cursor/plugins/local/keika` (with local plugin imports allowed), or the repository imported as a team marketplace and installed from *Customize*; `agent --plugin-dir <checkout>` for one CLI session | the skill, the tools |
| Kiro | *Powers*, *Add Custom Power*, *Import power from a repository URL*, `https://github.com/tianyi-zhang-02/keika`; the CLI installs a clone with `kiro-cli powers install <checkout>` | the skill, the tools |
| Antigravity: the app, `agy`, the IDE | `agy plugin install https://github.com/tianyi-zhang-02/keika` | the skill, the tools, and in the app and `agy` the hooks |

Each host sees the plugin from its next session. `claude plugin update keika@keika`, `codex plugin marketplace upgrade keika`
and `copilot plugin update keika` bring a new release; the plugin's `version` is Keika's, so an update arrives when a
release does, not with every commit.

The hooks reach Claude Code and Codex (`hooks/hooks.json`), Copilot (`com.github.copilot/hooks/hooks.json`, its
own shape under its namespace) and Antigravity's app and CLI (`hooks.json` at the root, its own shape; its IDE runs
no plugin hooks). Cursor runs hooks only from plugins in its own format and Kiro's powers carry none, so for those
two `keika integration install --agent cursor-hooks` or `kiro-hooks` writes the project's file ([hooks](hooks.md)).

## Which checkout the tools read

A host starts a plugin's server in the plugin's own directory, which is no checkout of yours. So the manifests start
it as `keika mcp --plugin`: it serves nothing until the host names the project, through the `roots` a client lists or
the workspaces a Codex call carries, and in a host that does neither the agent names the repository itself, as `root`
with the absolute path, which the server then keeps. Claude Code's manifest passes the project as `--root` instead.
`keika_repos` says at any moment which checkouts the server reads, and lists none until one is named; a call before
that is answered with the sentence that says so, never with the plugin's own files.

## What arrives

| | Where |
|---|---|
| the skill, `skills/keika/SKILL.md` | Claude Code: `/keika:keika`, and the agent reads it when a task matches its description; the Agent Plugins hosts and Antigravity discover it from `skills/` as the Agent Skills standard says |
| the tools, one `keika mcp` server | Claude Code: `python3 <plugin>/scripts/keika mcp --root <project>`; the others: `./scripts/keika mcp --plugin`, run in the plugin's directory (Antigravity: `python3 ${PLUGIN_ROOT}/scripts/keika mcp --plugin`). Kiro names the server `power-keika-keika` and Antigravity `keika_keika`; the tools keep their names |
| the hooks: `hooks/hooks.json`, `com.github.copilot/hooks/hooks.json`, `hooks.json` | after an edit and at a stop, in each host's JSON, as the [hooks page](hooks.md) lays out per host; Codex lists them under `/hooks`, where you trust them, since a plugin's hooks are not trusted by being installed; Antigravity runs them in the plugin's directory and hears what an edit reached at its next `PreInvocation` |

The nine tools, their arguments and what each returns are on the [MCP page](mcp.md); what the hooks say, once
each per session, is on the [hooks page](hooks.md).

## Alongside the project integration

`keika integration install` writes the same skill, hooks and server entry into one project, with a receipt, for a
team that wants them in the repository; the plugin is yours, for every project, and leaves the repository alone.
Having both in a project is harmless: the hook remembers what a session was told, so two sets of hooks still say
each thing once, and the agent reads two copies of one skill.

## Removing

```bash
claude plugin uninstall keika && claude plugin marketplace remove keika
```

```bash
codex plugin remove keika@keika && codex plugin marketplace remove keika
```

```bash
copilot plugin uninstall keika
```

```bash
agy plugin uninstall keika
```

Kiro and the Copilot app remove a plugin where they installed it (the Powers panel, *Customize*); for Cursor, delete
the clone or uninstall from *Customize*; `kiro-cli powers uninstall keika` for Kiro's CLI.

## Trying a checkout

`claude --plugin-dir <checkout>` loads the checkout as a session-only plugin, and `agent --plugin-dir <checkout>`
does the same in Cursor's CLI; `copilot plugin install <checkout>` and `agy plugin install <checkout>` install a
local directory. For Codex, `codex plugin marketplace add <checkout>` then `codex plugin add keika@keika` installs a
copy of the checkout into Codex's cache; a change needs a remove and an add.

`claude plugin validate .claude-plugin/plugin.json --strict` and the same for `.claude-plugin/marketplace.json`
validate Claude Code's files; `agy plugin validate .` validates Antigravity's, and warns about the files the other
hosts need (`mcp.json`, the root manifest its own one shadows), which is why it does not run with `--strict`. CI
runs both on every push. `tests/test_plugins.py` holds the manifests, the marketplace files, the server files, the
hooks and the launcher to what the hosts expect.

## The files

| File | Read by |
|---|---|
| `plugin.json`, `mcp.json` | Agent Plugins 1.0: Codex, Copilot's CLI, VS Code, the Copilot app, Cursor and Kiro. `extensions.com.openai` carries what ChatGPT shows and names the hooks for Codex |
| `skills/keika/SKILL.md` | every host: the skill, the same text `integration` installs |
| `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | Claude Code: name, version, the server (inline); the marketplace, with the plugin at `./`, which Codex and Copilot read as well |
| `.agents/plugins/marketplace.json` | Codex: the marketplace, with the plugin at `./` |
| `.antigravity-plugin/plugin.json`, `mcp_config.json` | Antigravity: its manifest, the portable one's fields plus a display name, a logo and three suggested prompts, which takes precedence over the root one; and its server file, since `mcp.json` is not read there |
| `assets/logo.svg` | Antigravity: the plugin's icon, Keika's hourglass (one silhouette, two eyes, the grain that passed in the soft accent) in paper white on an ink tile, so it reads on light and on dark; the Agent Plugins 1.1 draft would read `assets/icon.png` instead |
| `hooks/hooks.json` | Claude Code and Codex: the same two hooks `integration` installs, through the launcher |
| `com.github.copilot/hooks/hooks.json` | Copilot: the two hooks in its own shape, through the launcher with `--host copilot`; the standard keeps a host's own components under its reverse-domain directory |
| `hooks.json` | Antigravity: one named group with `PostToolUse`, `PreInvocation` and `Stop`, run in the plugin's directory with `--host antigravity`. The Agent Plugins 1.1 draft reserves this path for a file of another shape; Antigravity reads it as its own because its manifest takes precedence |
| `scripts/keika` | all of them: `keika` from this checkout, without installing it |

The manifests name `python3`. Where that is not a command (most Windows installs of Python answer to `python`),
the hooks and the server do not start; a `python3` alias or the Store's Python puts that right.
