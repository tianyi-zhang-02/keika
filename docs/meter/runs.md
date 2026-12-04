# Runs: the seam other parts read and write

> Imported component reference. The [unified plugin scope](../design/unified-plugin.md) defines the supported release; historical desktop, model gateway and agent-host integrations below are not required or shipped.

What a change cost is told in one place, [usage.md](usage.md), and reaches every other surface through two seams:
one that says where a call came from, and one that answers what was spent. This page is both, for whoever builds a
part that shows a cost or makes a call. Nothing here needs an import of this package.

```text
   writes the join                              keeps it                              reads it
 ┌────────────────────────┐  each call     ┌──────────────┐  one report   ┌────────────┐   ┌──────────────────────────┐
 │ a host starts an agent │ ─────────────▶ │ the model    │ ────────────▶ │ usage.db   │ ─▶│ keika usage --by change  │
 │ in a change, and gives │  says project, │ door         │  a call       │ (this      │   │ /usage.json?by=change    │
 │ it the door's address  │  change,       │ keika-door   │               │  package)  │   │ a change's row, its page │
 │ for that session       │  session       └──────────────┘               └────────────┘   └──────────────────────────┘
 └────────────────────────┘
```

## Writing it: what a hosted session passes to the door

A session that should be joined to its change makes its model calls through the door of keika-door, and says
three things with each call. The door reports them; nothing else is needed, and this package is not called.

| Say | With | For a hosted session of keika-agents |
|---|---|---|
| the project | the directory of the repository's **main checkout**, by its whole path, as git prints it: the first line of `git worktree list`. Not the change's own worktree | `Change.repository` |
| the change | its id in the project's list of changes | `"branch/" + Change.name` |
| the session | the name the host gives the session | the name of its record, `20261202T175120Z-0afbef` |

Two ways to say them, which the door reads alike:

| The agent | Is given |
|---|---|
| takes its model's address from its host (an environment variable, a line of configuration) | the address `http://127.0.0.1:8766/from/TAG/v1` in place of `http://127.0.0.1:8766/v1`. Every path under it is answered as under `/v1` |
| is the host's own code | the same address, or three headers on each request: `Keika-Project`, `Keika-Change`, `Keika-Session`, each percent-encoded UTF-8 |
| calls its vendor's service and not the door | nothing: its calls do not pass the door, so they are in no run. What such an agent says of its own cost is its own to report |

TAG is the three as a JSON object, in UTF-8, in the base64 that is safe in an address, with or without padding:

```python
import base64, json

said = {"project": str(change.repository), "change": f"branch/{change.name}", "session": name}
base = f"http://127.0.0.1:8766/from/{base64.urlsafe_b64encode(json.dumps(said).encode()).decode().rstrip('=')}/v1"
```

`keika models door address --project PATH --change branch/NAME --session ID` prints the same address, for a person.

| Worth knowing | |
|---|---|
| A value the door cannot keep whole | is refused with a 400 and one sentence, before the model is reached: longer than 1,024 characters, more than one line, a project that is no whole path, a TAG that cannot be read. The agent then sees its model fail, with that sentence |
| One or two of the three | are reported as said. A call with the project and no change is in the project, under *no change named* |
| Nothing said | the call is answered and reported like any other, and is in no project. The door counts it: `keika models door` says how many calls did not say where they came from |
| Where the reports go | to the address the door was started with (`--report-to`, by default the `keika app` on port 8765). They are kept only while that service runs and `keika usage on` was said. `keika models door` shows how many reports were not taken |

Checked on 2026-12-02 with the reference agent of keika-agents as it is, given the address through
`KEIKA_AGENTS_MODEL_URL`: its one call a session arrived joined to its change, with the token counts the agent
itself printed. Not checked with any agent written by another party: for the open agent keika-agents hosts, the
address would go where its line now has the door's (`OPENAI_BASE_URL`, and `from/TAG/v1/chat/completions` as its
base path), which nobody has run.

## Reading it: what a change cost

Two ways to the same object, folded from the same sums, so they cannot differ:

| From | Ask |
|---|---|
| a page of the project's own service, or anything that can reach it | `GET /usage.json?by=change` |
| a program beside the command | `keika usage --project PATH --by change --format json` |

| Argument (address / command) | |
|---|---|
| `days=N` / `--days N` | how far back; 7 without it |
| `change=ID` / `--change ID` | one change |
| `session=ID` / `--session ID` | one session |
| `since=WHEN`, `until=WHEN` / `--since`, `--until` | one stretch of time in place of `days`: seconds since 1970, or `2026-12-02T20:15:00Z`. A call belongs to the moment the door received it; `until` is left out |
| `scope=all` / no `--project` | every project; each row then names its `project` |

The answer, shortened to what a reader needs (a real one, from the check above):

```json
{
  "kind": "usage", "by": "change", "recording": true, "asked": "2026-12-02T21:51:00Z",
  "project": "/src/demo", "among": ["/src/demo", "/src/demo-farewell", "/src/demo-typo"],
  "rows": [
    {
      "key": "branch/add-farewell",
      "calls": 4, "errors": 0, "tokens_in": 1579, "tokens_out": 127, "tokens_cache_read": 53, "tokens_cache_write": 0,
      "duration_ms": 737.0, "cost_usd": 0.0, "cost_basis": ["local"], "unpriced": 0, "sessions": 2,
      "updated": "2026-12-02T21:48:35Z", "text": {"cost": "nothing", "time": "737 ms"},
      "runs": [
        {
          "agent": "keika-models", "session": "hosted-farewell",
          "calls": 1, "tokens_in": 1506, "tokens_out": 22, "tokens_cache_read": 5, "duration_ms": 236.0,
          "cost_usd": 0.0, "cost_basis": ["local"], "unpriced": 0,
          "updated": "2026-12-02T21:48:35Z", "text": {"cost": "nothing", "time": "236 ms"},
          "models": [{"model": "qwen2.5-coder-0.5b", "calls": 1, "tokens_in": 1506, "tokens_out": 22, "duration_ms": 236.0, "cost_usd": 0.0,
                      "asked_for": [{"model": "default", "calls": 1, "errors": 0}],
                      "text": {"cost": "nothing", "time": "236 ms", "model": "qwen2.5-coder-0.5b (asked for default)"}}]
        }
      ]
    },
    {"key": null, "calls": 1, "runs": [{"agent": "keika-models", "session": null, "calls": 1}]}
  ],
  "total": {"calls": 8, "tokens_in": 2585, "tokens_out": 178, "duration_ms": 1205.0, "cost_usd": 0.0, "updated": "2026-12-02T21:48:37Z", "text": {"cost": "nothing", "time": "1.2 s"}},
  "unattributed": {"calls": 1, "tokens_in": 1, "tokens_out": 10, "updated": "2026-12-02T21:46:44Z"}
}
```

### A cost on a change's row, and under its runs

| To show | Read |
|---|---|
| the row of a change in the project's list | the row whose `key` equals the change's `id` (`branch/NAME`). No such row: no call named that change, which is not the same as a cost of nothing, and is best shown as no figure at all |
| a change that landed | its runs stay under the `branch/NAME` they were made on: the row to read is the one of the branch it came from |
| its cost | `text.cost`: *nothing* (every cost in it is a model served on this machine), dollars, dollars *+ N calls unpriced*, or *-* when no cost was said. The numbers behind the words are `cost_usd` (null: none said), `cost_basis` and `unpriced`. Showing `text.cost` as it is keeps one figure worded the same on every surface |
| its time | `text.time`, from `duration_ms`: the models' own time, call by call. It is not how long the session took |
| its age | `updated`, the moment of the last call counted, against `asked`. Each row, run and model has its own |
| under a run | `runs[]`: the `session` and the `agent` that reported it (`keika-models`: the door, by the name it reports itself by), then `models[]`, the model that answered with the same figures. A run with two models is a session during which the person changed which model answers |
| the model asked for | `models[].asked_for`: the names the calls asked for, each with its `calls` and `errors`, the most first. They differ from the model that answered when the door's pin, the model served here or a source's own name stands between them. `model: null` counts the calls that did not say, which is every call an agent reported of itself and every call kept before Meter kept this: not known, never the answered model copied over. `text.model` words it as the tables do: *qwen2.5-coder-0.5b (asked for default)*, the names asked for only where they differ |
| what is in no row | `rows[].key` null: calls of this project that named no change. `unattributed`: calls on this machine, in the same time, that named no project; they are in no project's figures and are worth one line |
| nothing recorded | `recording` false and `rows` empty: the switch is off (`keika usage on`). The address answers either way; without this package in the environment there is no such address |

### What the panel gives the shell

The shell of `keika app` knows no panel by name; two of its seams carry these figures without a page reading the
address itself (keika-desk's `docs/panels.md`, *The contract*):

| Seam | What the `usage` panel gives |
|---|---|
| `on_rows(root)` | for each change of the project a call named: `{"text": "cost nothing"` (or `cost $0.0012`, `cost $0.0012 + 1 call unpriced`, `2 calls, no cost said`)`, "title": "keika usage: 2 runs, 4 calls, 737 ms of the models' time; every call recorded for this change; the last 2026-12-02T21:48:35Z"}`. Nothing for a change no call named, and nothing at all while usage is not recorded. The shell puts it on the change's row in `/changes`, on the home page and in `keika review`; a change that landed gets what was said of the branch it came from |
| `per_change = True` | the page of a change asks `data(root, {"change": [ID], "branch": [...], ...})` and draws the change's runs: what it cost, then one row a run with its agent, its models and its figures. A change that landed is asked about as `landed/SHA` and read as `branch/NAME` of the branch the shell names. No section when no call named the change |

A third reading is for the title bar, not for a change: `/usage.json?reading=today`, what was spent today on this
machine and this project's share, with its age ([usage.md](usage.md#today-as-the-title-bar-shows-it)). The engine
(`keika serve`) reads the machine's part for a window's title bar through the entry point `meter` of the group
`keika.window.readings`.

**A change's figures are every call recorded for it.** On its row, on its page, in the table of changes on this
panel's section and in `keika usage --by change`, the window is everything recorded unless `days` or `since` is
given: the cost of a change is all its runs, whenever they were made. What is not one change's (the project by
model, by agent, by day) keeps its seven days.

### The cost of a turn

A turn is a stretch of one session, so its cost is that session's calls between the turn's two moments:

```bash
keika usage --session 20261202T175120Z-0afbef --since 1796248115 --until 1796248131 --format json    # "total" is the turn
```

or `/usage.json?by=change&session=…&since=…&until=…` on the project's service. The door posts its report once a
call has ended, so the last call of a turn is in the record a moment after the turn is handed back: read then, and
`total.updated` says which call was the last one counted. Nothing is kept by turn; a session that passed the door
is all it takes.

## What this does not do

- It joins what was said and nothing else. An agent's own telemetry and the hooks name no change, so a session of
  such an agent is in its project under *no change named*; a way for a host to say which change such a session is
  on is not there.
- It does not tell a call a person started from one that ran with nobody at the window. The door sees the same
  request either way, so a run holds both alike. A host that starts unattended work is the one that knows, and has
  no way to say so yet.
- A session of a host that counts no tokens and reports no cost is in its project, by what the hooks heard, with no
  figures: only its calls that passed the door are in a run.
- No outside source was called to check any of it, since that costs. Costs in dollars were seen from the suite's
  own reports only.
- The address was checked with one agent, the reference agent of keika-agents. A session's name was a name made up
  for the check, since the host does not yet pass its own.
