# Getting started

Start with [a worked review](https://tianyi-zhang-02.github.io/keika/example/): expand the import that points at
a deleted module, see which tests passed, and inspect what remains unknown. It uses a teaching repository, not a
production incident.

On your own branch, open the same kind of evidence:

```bash
uvx keika brief --since main --format html --out brief.html
```

Open `brief.html` in a browser. Start at *Look first*, expand a finding under *Structure*, then compare candidate
tests with the host's recorded checks under *Validation*. Use `--since HEAD` to inspect only uncommitted work.
With no recorded results, validation says so.

Install Keika, run one command in any repository, and build a single-file copy when installing is not an option.

```bash
pip install keika            # or run it once without installing: uvx keika scan .
keika                        # by the state of the repository: the brief of the change in hand, or what landed when there is none
keika scan .                 # markdown report
keika scan . --format json   # machine-readable
keika scan . --format html --out report.html   # one page to open or share
keika why path/to/file.py    # the evidence behind one verdict
keika graph .                # how modules depend on each other, and the cycles
keika impact path/to/file.py # what a change can reach, the tests that reach it, who to tell
keika triage --since main    # the files of a change to look at first, and who can look
keika check --since main     # what a change did to the structure, with an exit code for CI
keika brief --since main     # one page to hand the change over: both of the above, from one analysis, with what you ran
```

`keika` alone, or `keika PATH`, picks the command from the state of the repository and passes `--format`, `--out`
and `--limit` on to it. Every command takes the repository root as `--repo PATH` (`scan` and `graph` also as their first argument). Without
`--since`, a branch is judged against the default branch: the one the remote declares, else `main` or `master`.

No install at all: build a single 300 KB file and drop it into any repository.

```bash
mkdir build && cp -r keika build/       # from a checkout of this repository
python3 -m zipapp build -m keika.cli:main -o keika.pyz
python3 keika.pyz scan /path/to/any/repo
```

Next: [what `scan` tells you](scan.md), or [mount the agent skill](integration.md).
