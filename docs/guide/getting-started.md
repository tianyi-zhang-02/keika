# Getting started

Start with [a worked review](https://tianyi-zhang-02.github.io/landed/example/): expand the import that points at
a deleted module, see which tests passed, and inspect what remains unknown. It uses a teaching repository, not a
production incident.

On your own branch, open the same kind of evidence:

```bash
uvx landed brief --since main --format html --out brief.html
```

Open `brief.html` in a browser. Start at *Look first*, expand a finding under *Structure*, then compare candidate
tests with the host's recorded checks under *Validation*. Use `--since HEAD` to inspect only uncommitted work.
With no recorded results, validation says so.

Install Landed, run one command in any repository, and build a single-file copy when installing is not an option.

```bash
pip install landed            # or run it once without installing: uvx landed scan .
landed                        # by the state of the repository: the brief of the change in hand, or what landed when there is none
landed scan .                 # markdown report
landed scan . --format json   # machine-readable
landed scan . --format html --out report.html   # one page to open or share
landed why path/to/file.py    # the evidence behind one verdict
landed graph .                # how modules depend on each other, and the cycles
landed impact path/to/file.py # what a change can reach, the tests that reach it, who to tell
landed triage --since main    # the files of a change to look at first, and who can look
landed check --since main     # what a change did to the structure, with an exit code for CI
landed brief --since main     # one page to hand the change over: both of the above, from one analysis, with what you ran
```

`landed` alone, or `landed PATH`, picks the command from the state of the repository and passes `--format`, `--out`
and `--limit` on to it. Every command takes the repository root as `--repo PATH` (`scan` and `graph` also as their first argument). Without
`--since`, a branch is judged against the default branch: the one the remote declares, else `main` or `master`.

No install at all: build a single 300 KB file and drop it into any repository.

```bash
mkdir build && cp -r landed build/       # from a checkout of this repository
python3 -m zipapp build -m landed.cli:main -o landed.pyz
python3 landed.pyz scan /path/to/any/repo
```

Next: [what `scan` tells you](scan.md), or [mount the agent skill](integration.md).
