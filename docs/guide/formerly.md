# Formerly tessri, and repolife before that

The names this project had before, and what to rename when upgrading from one of them.

## From tessri (0.2.0 to 0.4.x)

Landed was called tessri from 0.2.0 until 0.4.x. Nothing was published under that name on PyPI or in an extension
marketplace, so there is no compatibility layer: the old names are gone, not read and not noticed.

- Run `landed` instead of `tessri`, and `python -m landed` instead of `python -m tessri`; `import tessri` is an
  ImportError.
- Rename `.tessri.toml` to `.landed.toml` and `[tool.tessri]` to `[tool.landed]`; a stale old file is silently not in
  force. `TESSRI_CACHE_DIR` is `LANDED_CACHE_DIR`, and the cache directory under `XDG_CACHE_HOME` or
  `~/Library/Caches` is `landed`.
- Register analyzer plugins under the `landed.analyzers` entry-point group.
- An integration that tessri installed (a `.tessri-integration.json` receipt, `.claude/skills/tessri/SKILL.md` or
  `.agents/skills/tessri/SKILL.md`, `<!-- tessri:begin -->` markers in `AGENTS.md`, a `tessri-review.yml` workflow):
  delete those files and the block by hand and run `landed integration install` again. `landed integration status`
  does not list the old paths.
- The MCP tools are `landed_scan` ... `landed_brief`, and `tessri_landed` is `landed_after`; the VS Code chat tools
  are `#landedScan` ... `#landedAfter`, and the extension's commands and settings are `landed.*`.
- The `tessri landed` command is `landed after`, so that it reads as a sentence. The page it draws is still
  *What landed*, the guide page is still [landed.md](landed.md), and the JSON `kind` is still `landed`.

What changed for readers of the output: `tool.name` is `landed` (the schema version is unchanged), SARIF rule ids are
`landed/<kind>` under the driver `landed` with the base id `LANDED_ROOT`, the scan heading is `# Landed report`, and
stderr lines start with `landed:`.

## From repolife (before 0.2.0)

The project was repolife until 0.2.0. The 0.2.x versions read the 0.1.x files with notices and moved an integration
to the then-current names in one run of `tessri integration update`; 0.3.0 removed that. Upgrading straight from
0.1.x is the list above with `repolife` in place of `tessri`: `.repolife.toml` and `[tool.repolife]`, the
`repolife.analyzers` entry-point group, a `.repolife-integration.json` receipt, `.claude/skills/repolife/SKILL.md`
or `.agents/skills/repolife/SKILL.md`, and `<!-- repolife:begin -->` markers in `AGENTS.md`. `import repolife` is an
ImportError.
