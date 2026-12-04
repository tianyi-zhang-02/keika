# Keika: one open-source plugin

Decision: 2026-12-04. This scope replaces the earlier private product family and IDE roadmap for the consolidated
plugin. It joins Keika's own modules; the independent Scope project is unrelated and is not imported.

## Purpose

Make a coding agent's changes easier to understand and review, and carry project knowledge across agents.
The change is the unit: before it, read impact and memory; during it, expose facts and rules; at handover, give the
person the brief and the usage that was actually reported; after merge, read what followed.

The editor, agent conversation, execution, model selection and runtime permissions belong to the host.
Keika is a plugin over MCP, a shared skill and small host-specific hook adapters. No Keika IDE, embedded editor,
agent harness, model server or orchestration daemon is required.

## Consolidation

| Earlier repository | Unified destination | Decision |
|---|---|---|
| `keika` | `keika/`, manifests, skill, existing editor extension | retain deterministic analysis, MCP, hooks, integration and CI review |
| `keika-memory` | `keika_memory/`, `tests/memory/`, `docs/memory/` | import project memory, sources, audit, CLI and MCP tools; background distillation is not registered |
| `keika-meter` | `keika_meter/`, `tests/meter/`, `docs/meter/` | import parsing and storage; expose host JSON import and MCP summary; no gateway required |
| Guard in `keika-host` | `keika_guard/`, `docs/guard/` | reuse the rules engine; provide a CLI and advisory MCP check independent of Host |
| `keika-review` | existing core `brief`, `check`, `landed` | retain the review story in the existing plugin; the separate local service, dashboard and personal decision log are deferred |
| `keika-engine`, `keika-desk` | none | exclude service registry, desktop window, tabs and embedded editor |
| Host and Door | none | exclude agent hosting, approval UI, hardware catalog, model downloads, model serving and model routing |
| `keika-site` | none | exclude marketing-site consolidation from this release |

The distribution remains `keika`, MIT and Python 3.11+. Every bundled module is found when running `scripts/keika`
without installing split packages. Bundled names take precedence over legacy split-package entry points, preventing
duplicate commands, tools and hook events. Optional third-party extension points still work.

Existing memory and meter stores stay at their previous locations; nothing migrates or deletes them. Guard
retains the previous rules location unless `KEIKA_GUARD_HOME` selects one. Installation does not enable memory or
usage, change another program's configuration, download models or start a service.

## Supported surfaces

The minimum portable surface is local stdio MCP. The same memory, rule and usage tools are available alongside the
analysis tools. The existing skill describes when to ask each question. Existing post-edit and stop hooks carry
review context, and the usage listener records events only when enabled. [Platform status](../guide/platforms.md)
separates supported configuration shapes from verified live behavior.

Guard remains advisory in this slice. The MCP server cannot control tools called outside it. A platform can claim
enforcement only after a native pre-execution adapter is installed and its refusal tested with that host. No rule
or MCP annotation replaces the host's sandbox or permission system.

Memory recall/write works without an LLM. Model-driven distillation and the old panel APIs are compatibility
internals, not release requirements. Meter records supplied facts; no cost is inferred from an unreported call.
The inherited budget calculation is advisory without a component that can actually hold outgoing calls.

## Release acceptance

1. One checkout and one install provide all four capabilities, without the former private packages installed.
2. MCP discovery and calls, CLI operations and the bundled launcher agree about available features.
3. Writes retain their own MCP annotations. Memory remains off until enabled; usage remains off until enabled.
4. Existing core, Memory and Meter suites pass, plus bundled-discovery and Guard integration tests.
5. A built wheel installs into a clean environment without repository-relative imports.
6. Before calling a host live-verified, run installation, tool discovery, one read, one allowed memory write and
   clean removal there. Before calling Guard enforced, run a refused operation through that host's native hook.

Live-host verification is not implied by protocol fixtures or manifest validation. This branch is a local
integration for review; it has not published the imported private repositories or archived them.

## Next work, in order

- Validate the unified plugin in the main target hosts, starting with MCP discovery and a review handover.
- Add platform-specific pre-execution Guard adapters where the host supplies a real blocking point.
- Add a direct host telemetry adapter only after its actual event stream is verified; keep manual import available.
- Consider bringing the portable change-record schema from Review after the core workflow proves useful.

No new IDE, agent runner, model router, team server or product family is on this roadmap.
