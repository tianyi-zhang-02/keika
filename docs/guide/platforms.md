# Platform integration

Keika has one implementation. The desktop extension samples workspace tasks. Agents reach the analysis tools through local stdio MCP. The review engine requires Python 3.11+.

| Host | Entry point | What this branch verifies |
|---|---|---|
| Claude Code | existing plugin manifest, shared skill, MCP and hook files | manifest/launcher fixtures and protocol tests; unified live-host installation pending |
| Codex | existing portable plugin manifest, MCP and hook files | manifest/launcher fixtures and protocol tests; unified live-host installation pending |
| VS Code | [Desktop extension](vscode.md) and MCP | live macOS extension host, concurrent tasks, resource samples, Git and JUnit handoff |
| Cursor | Same desktop extension; optional MCP and Cursor hooks | Cursor 3.32.25 on macOS arm64: VSIX installation, task panel, PID, multiple resource samples and exit status |
| Windsurf (Devin Desktop) | Same desktop extension; optional MCP | Devin Desktop 3.16.16 on macOS arm64: the same installation and task checks |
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
