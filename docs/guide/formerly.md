# Formerly tessri, and repolife before that

The names this project had before, and what to rename when upgrading from one of them.

## From tessri (0.2.0 to 0.4.x)

Keika was called tessri from 0.2.0 until 0.4.x. Nothing was published under that name on PyPI or in an extension
marketplace, so there is no compatibility layer: the old names are gone, not read and not noticed.

- Run `keika` instead of `tessri`, and `python -m keika` instead of `python -m tessri`; `import tessri` is an
  ImportError.
- Rename `.tessri.toml` to `.keika.toml` and `[tool.tessri]` to `[tool.keika]`; a stale old file is silently not in
  force. `TESSRI_CACHE_DIR` is `KEIKA_CACHE_DIR`, and the cache directory under `XDG_CACHE_HOME` or
  `~/Library/Caches` is `keika`.
- Register analyzer plugins under the `keika.analyzers` entry-point group.
- An integration that tessri installed (a `.tessri-integration.json` receipt, `.claude/skills/tessri/SKILL.md` or
  `.agents/skills/tessri/SKILL.md`, `<!-- tessri:begin -->` markers in `AGENTS.md`, a `tessri-review.yml` workflow):
  delete those files and the block by hand and run `keika integration install` again. `keika integration status`
  does not list the old paths.
- The MCP tools are `keika_scan` ... `keika_landed`; the VS Code chat tools are `#keikaScan` ... `#keikaLanded`, and
  the extension's commands and settings are `keika.*`.
- The commands keep their words: `tessri landed` is `keika landed`, and so on. The pages, the guide and the JSON
  `kind` values are unchanged.

What changed for readers of the output: `tool.name` is `keika` (the schema version is unchanged), SARIF rule ids are
`keika/<kind>` under the driver `keika` with the base id `KEIKA_ROOT`, the scan heading is `# Keika report`, and
stderr lines start with `keika:`.

## From repolife (before 0.2.0)

The project was repolife until 0.2.0. The 0.2.x versions read the 0.1.x files with notices and moved an integration
to the then-current names in one run of `tessri integration update`; 0.3.0 removed that. Upgrading straight from
0.1.x is the list above with `repolife` in place of `tessri`: `.repolife.toml` and `[tool.repolife]`, the
`repolife.analyzers` entry-point group, a `.repolife-integration.json` receipt, `.claude/skills/repolife/SKILL.md`
or `.agents/skills/repolife/SKILL.md`, and `<!-- repolife:begin -->` markers in `AGENTS.md`. `import repolife` is an
ImportError.
