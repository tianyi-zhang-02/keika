# Platform integration

Keika has one implementation. Hosts reach it through local stdio MCP; native plugin packaging, skills and hooks
are additional surfaces, not separate feature implementations. Python 3.11+ must be the interpreter the host runs.

| Host | Entry point | What this branch verifies |
|---|---|---|
| Claude Code | existing plugin manifest, shared skill, MCP and hook files | manifest/launcher fixtures and protocol tests; unified live-host installation pending |
| Codex | existing portable plugin manifest, MCP and hook files | manifest/launcher fixtures and protocol tests; unified live-host installation pending |
| VS Code / Copilot | MCP; optional existing Keika extension | protocol and extension tests; unified live-host installation pending |
| Cursor | MCP and existing integration profile | protocol/configuration fixtures; unified live-host installation pending |
| Other MCP hosts | start the same local stdio server | common protocol tests; each host's installer and hooks need their own verification |

For a local checkout, start the server with an absolute launcher and repository path:

```text
command: /absolute/path/to/python3.12
args: [/absolute/path/to/keika/scripts/keika, mcp, --root, /absolute/path/to/project]
```

Use the host's MCP settings or plugin installer to supply that command. `--plugin` instead of `--root` lets a host
supply workspace roots; until it does, each tool call must name the repository by its absolute `root` argument.
This is one server per host installation, not a requirement to run a Keika engine.

Every host can discover the analysis tools plus `memory_recall`, `memory_write`, `guard_check` and `usage_summary`
through MCP. Memory writes are declared writes. Memory and usage stay off until the person enables them.
`guard_check` judges a proposed call only; there is no general tool interception in MCP. Existing post-edit/stop
hooks provide review context, not pre-execution enforcement. Host-native enforcement remains pending.

Configuration and plugin references checked 2026-12-04:

- [Claude Code plugin overview](https://code.claude.com/docs/en/plugins/overview)
- [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)
- [VS Code MCP servers](https://code.visualstudio.com/docs/agent-customization/mcp-servers)
- [Cursor MCP documentation entry](https://cursor.com/docs/context/mcp)

A documented integration surface is not evidence that this unified branch was installed and exercised in that host.
