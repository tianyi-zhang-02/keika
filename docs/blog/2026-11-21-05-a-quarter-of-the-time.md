# What a warm cache saves

On one checkout, a scan fell from 3.7 seconds to 2.6 seconds after a parser change, then to 0.6 seconds with a warm cache. Here is what Keika can safely reuse.

## Why the second scan is faster

The first run parses each file. The next run can reuse that work when the file’s contents match. A changed file gets a fresh cache entry. The dependency graph still resolves references against the current repository inventory.

![One pass over the files and the history: inventory, textrefs and the analyzers feed the graph and the analysis; gitlog and ownership join it; every command is a view of the one Analysis, and the cache sits beside the analyzers.](figures/pipeline.svg)

[Open the full pipeline diagram](../guide/figures/pipeline.svg)

## Where the time went

The first measurement was crude and enough: eight queries on a repository of 2,034 records and 1,429 commits took 30.8 seconds, so every query paid about 3.3 seconds before it did anything of its own. Reading git took a tenth of a second of that. The rest was the analysis, and most of the analysis was the Python analyzer walking the syntax tree of every file.

It walked everything because it was looking for three kinds of things: import statements, docstrings, and names in strings or dynamic imports (`importlib.import_module("pkg.mod")`, a module name in a configuration dictionary). The first two live in statements. The third lives in expressions, and expressions are most of a tree. Visiting every expression of every statement of every file is what cost the time, and the strings it found were rare.

## The one pass

Every string literal holds a quote character. That sounds too obvious to be useful, but it is the whole trick. Before walking a file, the analyzer counts, line by line, how many of the lines up to that point hold a quote. A statement spans lines `first` to `end`; if the count does not change across them, no string literal can be inside, and the statement's expressions are never visited. Import statements and docstrings are read from the statements themselves, as before. The walk that was most of a scan now visits the expressions of the few statements that can hold a string, and finds the same things: before it shipped, the old and the new reading were run over the repositories we had on hand and the edges they found compared.

On the repository of 1,900 files, 730 of them Python, `scan` went from 3.7 seconds to 2.6. That was the pass.

## The cache

The second cut is the one with rules. What an analyzer reads from a file is now kept between runs, and a second run parses only what changed: `scan` on the same repository takes 0.6 seconds warm, `impact` 2.5 cold and 0.6 warm, `brief` 4.7 and 1.8.

| Command | Before | Cold | Warm |
|---|---|---|---|
| `scan` | 3.7 s | 2.6 s | 0.6 s |
| `impact` | | 2.5 s | 0.6 s |
| `brief` | | 4.7 s | 1.8 s |

These are recorded timings from one local run, not a portable benchmark. The machine and interpreter were not
captured with this table, so the exact speedup is not reproducible from the post alone. Cache behavior and unchanged
output are the claims checked by the tests; timing the same commands on another checkout is a separate measurement.

The rules matter more than the numbers, because a cache is the easiest way to make a tool lie.

**An entry is keyed by content, never by place.** The key is the analyzer, the format of what it keeps, and a digest of the file's text. A file that moved is found again under its new name; a file that changed is read again; nothing in an entry depends on what else the repository holds, so no entry can go stale because a neighbour changed.

**One file per repository, shared by everything that reads it.** The store is a JSON file in the user's cache directory, named after the repository's git directory. Every worktree of the repository shares it, and so does the scratch copy of the base commit that `check` extracts, which is why a `check` against a base that was analysed last week costs little. Nothing is ever written into the repository being read.

**Replaced whole, atomically.** The file is written to a temporary name and renamed over the old one, so a run that stops halfway leaves the previous cache intact. Entries no run has used for thirty days go at the next write.

**It changes no number.** The same tree and history give the same output with the cache, without it (`--no-cache` on any command, `keika mcp --no-cache`, or `cache = false` in the configuration) and after the directory is deleted. The suite checks that: a warm run gives the cold run back byte for byte, a changed file is read again and only it, and `check` shares the store with the scratch copy of its base. If the cache ever changed a result, that would be a bug in the analyzer's idea of what it depends on, and those tests are there to catch it.

## What it changed

A second review of the same tree can reuse per-file parse results. Changing one file invalidates its entry. Keika still resolves relationships against the current inventory, so adding a module can change the graph even when the importing file has identical contents.

The table measures review commands. The editor’s live task view reads fresh process counters on the workspace host. To compare review timings on your repository, keep the revision and command fixed, use a fresh cache directory for the first invocation, then repeat with the same directory.

[Configuration](../guide/configuration.html) says where the cache lives on each system and how to turn it off; [Architecture](../guide/architecture.html) has the pipeline the cache sits in.
