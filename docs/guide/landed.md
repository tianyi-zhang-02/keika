# What landed: the changes of the last month, judged as they landed

`keika landed` reads the branch backwards, one change at a time: who brought each change, what it touched, what
`check` would have found when it landed, which files it usually comes with and left alone, and what happened to its
files afterwards. Summed per person it is how much review work each one brought and how much of it asked for
attention; summed per finding kind it is how often the changes carrying that kind were followed by a fix, against
the changes that did not: the record of what the evaluation foretold on this repository.

```bash
keika landed                      # the last 30 days of the current branch
keika landed --branch origin/main --days 90 --window 14
keika landed --format json --out landed.json
keika landed --format html --out landed.html   # one offline page, the figures first
```

A change is one commit on the first-parent line: where pull requests are squashed or rebased that is every commit,
and where they are merged it is the merge commit, which counts as the whole pull request (`#47` from its subject, its
title from the merge's body). Each change is compared with its first parent exactly as `check` compares a change with
its base, with history read up to that parent, so the author does not count as having maintained what they changed;
the [companions](triage.md) and the touched definitions follow the same rule. Then history is read forward: a commit
whose subject says fix or revert and touches one of the change's code files within the window (30 days) is its
outcome, a commit whose message names the change is its revert, and a companion left untouched that was touched
within the window is a companion the change should have brought. The window has to close before an outcome counts,
so the latest changes have none yet.

## The page

The test fixture: Alice built `pkg` over months, always changing `core.py` with its test and the CHANGELOG. In the
last 60 days Bob's squashed pull request #12 edited `core.py` alone and Alice fixed it five days later; Carol's #13
deleted `util.py`, which `app.py` still imported and the notes still named, and added a file nothing reaches; Alice
merged it and reverted it; a bot bumped the CHANGELOG; Alice's #14 added `greet.py` with its test. As it ran on
2026-11-28 (the dates and commit ids are the fixture's that day):

```text
$ keika landed --days 60
# What landed on HEAD in the last 60 days

- **6** changes landed between 2026-10-14 and 2026-11-25: 3 pull requests and 3 other commits, 22 lines in 10 code files, by 3 people and 1 bot
- **1** carried a finding when they landed (1 block, 1 warn); **3** changed code and touched no test file; **2** lines changed code outside the areas their author had maintained
- **4** are old enough for their outcome to be known: 2 were followed by a fix touching their files within 30 days, 1 reverted; the other 2 are too recent

## Who brought them

| Person | Changes | Lines | Mostly in | With findings | No test touched | Outside own areas |
|---|---:|---:|---|---:|---:|---:|
| Alice Adams | 3 | 17 | `pkg` 10, `tests` 7 | 0 | 1 | 0 (0%) |
| Carol Chen | 1 | 3 | `pkg` 3 | 1 | 1 | 0 (0%) |
| Bob Brown | 1 | 2 | `pkg` 2 | 0 | 1 | 2 (100%) |
| dependabot[bot] (bot) | 1 | 0 | - | 0 | 0 | unknown |

## What each finding kind foretold

Over the 4 changes that touched code and whose 30-day window has closed, counting a fix or revert commit touching the changed files as the outcome:

| Finding | Changes carrying it | Followed by a fix | Changes without it | Followed by a fix |
|---|---:|---:|---:|---:|
| `dangling-import` (block) | 1 (few) | 1 (100%) | 3 | 1 (33%) |
| `new-orphan` (warn) | 1 (few) | 1 (100%) | 3 | 1 (33%) |
| `dangling-reference` (info) | 1 (few) | 1 (100%) | 3 | 1 (33%) |
| `orphan-resolved` (info) | 1 (few) | 0 (0%) | 3 | 2 (67%) |
| any block or warn | 1 (few) | 1 (100%) | 3 | 1 (33%) |

- Of the 3 companions that 2 changes left untouched, 2 were touched within 30 days after.
- Fewer than 5 changes carry any one kind: the counts say little yet.

## The changes

| Landed | Change | By | What | Findings | Afterwards |
|---|---|---|---|---|---|
| 2026-11-25 | #14 Add greeting | Alice Adams | 3 code files +9 −1, 3 definitions | none | too recent |
| 2026-11-16 | `217376760` chore: bump | dependabot[bot] (bot) | 1 file, no code | - | too recent |
| 2026-10-28 | `b7339fb27` Revert "Merge pull request #13 from carol/feature" | Alice Adams | 2 code files +2 −1, 1 definition, no test | none | nothing in the window |
| 2026-10-23 | #13 Remove util | Carol Chen | 2 code files +1 −2, 1 definition, no test | block: dangling-import; warn: new-orphan | reverted 2026-10-28; fixed 2026-10-28: `pkg/new_orphan.py` |
| 2026-10-19 | `e16978fad` fix: run returned the wrong value | Alice Adams | 2 code files +2 −2, 2 definitions | 1 companion untouched | 1 companion touched after |
| 2026-10-14 | #12 Speed up run | Bob Brown | 1 code file +1 −1, 1 definition, no test | 2 companions untouched | fixed 2026-10-19: `pkg/core.py`; 1 companion touched after |

## Read this with care

- A change is one commit on the first-parent line of the branch: every commit where pull requests are squashed or rebased, and where they are merged the merge commit, which counts as the whole pull request. A merge is credited to the person with most commits in it; who merged it is listed apart.
- Each change is judged as `check` would have judged it when it landed: the tree at the commit against the tree at its first parent, with history read up to that parent, so the author does not count as having maintained what they changed. The companions and the definitions follow the same rule.
- Afterwards is read from history: a commit whose subject says fix, bugfix, hotfix or revert and touches a changed code file within the window, by its commit date, under the name the file had then; a revert is a commit whose message names the change. The window has to close before an outcome is known, so the latest changes have none yet.
- Git records who changed code, not who reviewed it: the people here are those who brought the changes, and the numbers are how much of what they brought asked for attention, not a judgement of their work. A `Reviewed-by` trailer is listed when the project writes one; reviews kept on a forge are invisible.
- What a finding kind foretold is a count over the changes whose window has closed, carrying the kind against not carrying it; fewer than 5 changes carrying it say little, and no kind is weighted or scored.
- A change's record apart from its outcome is kept in the cache, keyed by the commit, its base, the version and the settings; a later run evaluates only what landed since.
```

Bob's row says what the per-person table is for: one change, two lines, no test touched, all of it in code he had
never maintained, and a fix five days later that brought the test the change should have brought. Carol's #13 is the
block finding of the month and the one reverted. The bot is listed because its change still landed, and never as a
person. The *foretold* table is honest about its size: with one change per kind it says `(few)` and the counts say
little; on a branch with many changes a month it fills in, and a kind that is followed by a fix no more often than
the changes without it is a kind to read with less weight on that repository.

**Open it as a page.** `--format html --out landed.html` renders the same result as one offline file. It opens with
one sentence that carries the headline numbers (`56 changes landed on HEAD in 30 days, 2 followed by a fix`), and
so does each section; the headline figures follow as a strip; changes and lines of code per day as columns, per week over a range longer than 92 days; the
per-person table with a bar per count; each finding kind as a pair of bars, the changes carrying it over the changes
without it, with the part followed by a fix in the darker step; the companions left untouched as a meter; and the
changes newest first, each one's findings, definitions, companions and people folded away under *Evidence*, the rest
beyond `--limit` under a counted disclosure. A column or bar names its numbers on hover and on keyboard focus, and
every figure keeps them in text beside it or in a table under *As a table*, so nothing depends on a pointer; the whole
JSON is escaped text at the end. Under every figure a line in the mono face names the command, the branch, the range
and the window it comes from, and hairlines part the sections. The page fetches no font, script or image; its one
script positions the tooltips and remembers the theme.

## What it reads, and what it costs

Two trees are written out of git objects and analysed per change, as `check` does once, plus two `git log` calls
for the companions and one diff for the definitions; what the analyzers read from each file is shared through the
[cache](configuration.md#the-cache), and each change's record apart from its outcome is kept there too, keyed by the
commit, its base, the version and the settings that shape the analysis, so a daily run evaluates only what landed
since the last one. On Keika's own repository on 2026-11-28, `keika landed --days 30` on `main` at `179609d`
evaluated 53 changes in 28 s (two were already kept) and read them all back in 0.1 s; the page counted 55 changes,
46 of them pull requests, 30,457 lines in 410 code files, none carrying a finding when it landed, 4 touching no
test, and none old enough for an outcome. On a 13-commit repository read with `--days 400` the same day, 10 changes
touched code with their window closed, none carried a finding or was followed by a fix, and of the 52 companions
those changes left untouched 19 were touched within 30 days after. `--days` is the lever on a first run over a busy
branch; the progress goes to stderr when it is a terminal.

The JSON (`--format json`, `kind: "landed"`) carries `settings` (`branch`, `days`, `window_days`, `fix_subject`),
`range`, `summary`, `people` (per person: `changes`, `pulls`, `lines`, `files`, `with_findings`, `findings` by
severity, `no_tests`, `outside` with `available`, `areas`), `foretold` (`known_changes`, `kinds` with `changes`,
`fixed`, `others`, `others_fixed` and `enough`, `any_finding`, `companions`), `changes` newest first (each with
`sha`, `when`, `merge`, `pull`, `from`, `title`, `subject`, `by` with `bot`, `people` and `merged_by` for a merge,
`reviewers`, `files`, `changed_files`, `outside`, `eval` with `structure`, `findings`, `summary`, `modules`,
`companions` and `definitions`, and `outcome` with `known`, `fixed`, `fixed_files`, `fixes`, `reverted_by`,
`companions_untouched` and `companions_touched`) and `notes`. `meta.analysis` says how many changes were evaluated
in this run and how many came from the cache. The MCP tool is `keika_landed` (`root`, `branch`, `days`, `window`).

## What it is not

It is not a leaderboard. The per-person numbers are review demand and where attention went, in the words of the
[review load](review-load.md) page, and the order is by changes brought, nothing else. It does not know who reviewed:
git records a `Reviewed-by` trailer when a project writes one, and nothing else; the pull request reviews a forge
keeps are read by [tools/reviewer_match.py](reviewer-match.md), not here. A fix is a commit whose subject says so,
the same rule `triage` uses for fix history, so a repository that writes `bug:` or nothing is read as having fewer
fixes than it had; `settings.fix_subject` prints the rule. And a first-parent line is a convention: a branch that
merges pull requests with fast-forward merges shows every commit as its own change.
