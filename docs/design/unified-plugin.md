# Keika: one open-source plugin

Decision: 2026-12-04. This scope replaces the earlier private product family and IDE roadmap for the consolidated
plugin. It joins Keika's own modules; the independent Scope project is unrelated and is not imported.

## Purpose

Keika is a local-first, open-source plugin for developers who run coding agents, builds and tests side by side.
Its entry point is one execution of a task. While it runs, help the developer decide whether to leave it alone
or inspect it. When it ends, help the developer decide what to check before accepting the result or handing it over.

The existing VS Code monitor answers the first question. The existing review brief answers questions about a
selected repository change. **The proposed differentiator is connecting a specific run to a specific change and
its validation**, with the evidence for each connection visible. A developer should be able to follow that record
in the editor or give it to another agent without reconstructing the session from a terminal and a chat.

## The experience to build

| Moment | What appears first | What the developer can do |
|---|---|---|
| Return to the workspace | Running tasks, requests for attention reported by the host, and recently ended runs. Two executions with the same name have separate rows. | Pick the run that needs a decision. Open its host approval or error when a link exists. |
| Inspect a live task | The current step or latest observed event, elapsed time, process tree and sampled CPU and RSS. Show a model request under the task only when the host identifies it. | See which child process accounts for the load. Open the native terminal or host session when available. |
| Review an ended task | Exit outcome, linked changes, checks that ran against the identified snapshot, and any unresolved finding. A build or test run can finish without producing a diff. | Open a finding at its source line, inspect a check, or copy a short handoff. |
| Resume the work elsewhere | A portable summary containing the run, its evidence, the remaining question and the next file or check. | Pass the summary to another person or agent. Save a reusable decision to project memory when appropriate. |

**Task details own the navigation.** Show process measurements under the run, reported tokens and costs under the
identified request, and a Guard verdict beside the proposed tool call. Put shared Ollama inventory and repository
health at workspace scope. Project memory supplies relevant decisions during review or handoff. Execution,
scheduling, permissions, model serving and the editor stay with the host.

### What can be attributed

| Observation | Evidence needed to attach it to a run | If the link is missing |
|---|---|---|
| CPU and resident memory | Host-reported root PID, process lifetime and sampled descendants | Show unavailable counters. Record the observation window alongside any peak. |
| Model activity and cost | A reported request associated with this execution or an explicitly linked session that identifies this run | Keep the loaded model at host scope. Leave task usage unknown. |
| Changed files | A change reference supplied by the host or attached by the developer, with a base and an identified snapshot | Offer to inspect the workspace diff separately. A shared worktree alone cannot establish authorship. |
| Validation | A reported check with its result, plus a snapshot match for the claim that it covers the reviewed code | Show what ran and label the snapshot association unknown. Candidate tests remain suggestions. |

For example, a developer runs the billing tests while an agent moves a money helper. Both tests pass. The
repository brief finds that the untouched reporting module still imports the deleted file. The proposed handoff
shows the two results side by side, links to the import, and says which revision was tested if known. Passing tests
and an exit code of zero answer different questions from whether the reporting path still works.
[Reproducible review example](review-experience.md)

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

Live-host verification is not implied by protocol fixtures or manifest validation. This repository owns maintenance of the consolidated modules.

## Delivery order and product test

1. **Available in the VS Code 0.2.0 implementation.** Select a host task to see its processes and live resources.
   Ollama reports the shared loaded-model inventory. Review, usage, memory and rules are available through their
   existing entry points. The monitor keeps a bounded window-local list. Terminal commands typed outside the Tasks
   API and arbitrary agent sessions need their own adapters.
2. **Available in the VS Code 0.3.0 implementation.** Retain the run outcome, duration and sampled peak and window. Attach a Git comparison by commit, inspect a finding file at that commit, import a JUnit report, and copy or save a Markdown handoff.
3. **Claude Code result import.** Explicitly attach a result with its session and event IDs. The summary carries reported tokens, cost and host permission denials. Further native adapters require host-provided evidence and their own live acceptance checks.

Test with two concurrent runs on the same checkout and a shared model service. Ask a developer to identify
the resource-heavy process, tell which checks ran against the proposed change, and hand the unresolved import
to a second developer or agent. Compare with their ordinary terminal, editor and Git workflow. Measure time to
the correct file, how often they reopen another tool, and incorrect attributions. A handoff that assigns a
shared model or a concurrent edit to the wrong task fails even if it is faster.
