# Unified plugin verification

Checked locally on 2026-12-04, macOS, Python 3.12.2.

| Check | Result |
|---|---|
| `python tools/test_all.py`: core | 748 tests, passed |
| Same runner: Memory | 79 tests, passed with 3 skipped (optional legacy Review-service integration) |
| Same runner: Meter | 68 tests, passed |
| `node --test editors/vscode/test/*.test.js` | 30 tests, passed; Python 3.12 on PATH |
| Wheel build | passed, no build isolation, dependencies or package-index access |
| Wheel install into a fresh temporary virtual environment | passed, no split packages installed |
| Installed MCP server | 13 tools discovered; memory write/recall, Guard network verdict and usage summary passed |
| Write annotations | `memory_write` is a write; `memory_recall` is read-only |
| Shared skill and its installation template | identical |
| New component documentation links and `git diff --check` | passed |

The wheel smoke test ran outside the checkout and checked that all four Python packages loaded from the temporary
environment. Memory, usage, Guard and cache homes were temporary too. Test HTTP endpoints were local stand-ins;
there was no model inference, model download, external model API call or host configuration change.

These results establish source, packaging, protocol and editor-extension behavior. They do not establish a native
plugin installation in Claude Code, Codex or Cursor, platform telemetry coverage, Guard enforcement by a host,
or Windows/Linux execution. Those remain the explicit acceptance work in [the scope](unified-plugin.md).

This branch has not changed GitHub visibility, archived the original repositories or published a package.
