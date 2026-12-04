# What it cost: `keika usage`

> Imported component reference. The [unified plugin scope](../design/unified-plugin.md) defines the supported release; historical desktop, model gateway and agent-host integrations below are not required or shipped.

What each project, change, agent and model spent: model calls, tokens, time and, where one was said, cost. Off
until switched on. Counts only: never a prompt, an output or a tool's arguments. This is keika-meter (Meter, called
keika-observe until 2026-12-02); the page of `keika app` (keika-desk) shows the same for its project, in the panel
this package declares.

```bash
keika usage on                       # start recording, and print what each agent needs
keika usage on --port 9001           # the same lines, for a model door that listens on another port
keika usage                          # the last 7 days, by project
keika usage --project . --by day     # one project, by day (or model, the default for one project, or agent)
keika usage --project . --by change  # what each change of the project cost, with its runs under it
keika usage --by change              # the same across every project
keika usage --project . --change branch/NAME            # one change
keika usage --session ID --since 2026-12-02T20:15:00Z --until 2026-12-02T20:16:30Z   # one stretch of one session: a turn
keika usage --days 30 --format json
keika usage status                   # on or off, since when, where the file is, how much is in it
keika usage today --project .        # what was spent today, as the title bar shows it
keika usage budget set --day 5       # hold calls through the model door once $5 is spent in a day
keika usage budget                   # where each limit stands
keika usage off
```

## Two sources

```text
  an agent's hooks ──▶ keika hook ──▶ keika.hooks entry point ──▶ usage.heard ──────────────┐
                                                                                           ├──▶ usage.db ──▶ keika usage
  an agent's OpenTelemetry logs ──▶ the model door, POST /v1/logs ──▶ usage.take, in the door ┤         /usage.json, the panel
  the door's own calls ──────────▶ the model door, as each ends ───▶ usage.take, in the door ┘
```

| Source | Says | Set up |
|---|---|---|
| The hooks | which project a session works in; which files an edit touched; when a turn ended | they come with the plugin or `keika integration install --agent claude-hooks` (and the other hosts'); keika hands each event to this package through its `keika.hooks` entry point |
| The agent's own OpenTelemetry logs | each model call with its model, tokens in and out, tokens read from and written to the cache, and its cost where the agent estimates one; each tool that ran; that a prompt was sent | the agent posts them to the model door at `/v1/logs` (`http://127.0.0.1:8766`), as JSON; the door hands them to this package in its own process. `keika usage on` prints the lines to paste |

Two agents are read by the names their documentation and source give their events, and anything else by
OpenTelemetry's conventions for generative AI:

| Who reports | A model call | Its session | Its cost |
|---|---|---|---|
| Claude Code | `api_request`: `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_creation_tokens` | `session.id` | `cost_usd`, on each call |
| Codex | `codex.sse_event` of kind `response.completed`: `input_token_count`, `output_token_count`, `cached_token_count` | `conversation.id` | `codex.turn_cost`, once a turn |
| Whatever follows the conventions, the model door of keika-door among them | a record with `gen_ai.operation.name` of `chat`, `text_completion`, `generate_content`, `embeddings` or `realtime_inference`: `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_write.input_tokens`; the model is `gen_ai.response.model`, the one that answered, else `gen_ai.request.model`; the model asked for is `gen_ai.request.model`, kept beside it | `gen_ai.conversation.id` | `keika.cost_usd`, with `keika.cost.basis`, when the reporter said one; else none is shown |

The third row is how a call to a model served on this machine, or to an outside API behind the same address, becomes
a row like any other: the door reports each call that passes it (below, *Where the door's reports land*), and its agent is the name its resource gives,
`keika-models` (the name the door kept when its package was renamed keika-door), shown as *Keika's model door*.
Neither package imports the other; the conventions are the contract.
An `error.type` on such a record makes it an error and not a call, and `keika.duration_ms` is the call's time.
Such a record may also say where the call came from, in two attributes that are Keika's own, `keika.project` (the
project's directory) and `keika.change` (the change's id): with the session, that is the join [below](#runs-what-a-change-cost).

Tokens in are those not read from the cache. Codex and the conventions count the cached tokens inside the input
count, so they are taken out to match.

**Where the door's reports land.** The model door hands each report to this package in its own process, through the
entry point `usage = "keika_meter.usage:take"` of its group `keika.door.reports`, as soon as the call has been
answered. So every call through the door is recorded whether or not a Keika window is open or `keika app` runs, as
long as usage is recorded; and a budget is asked about the next call with this one counted. The door also posts the
same report to its `--report-to` address, for anything else that reads the conventions, and keeps a report that
nobody took to send again (keika-door `docs/models.md`). Each report carries `keika.report.id`, kept in the column
`report` with a unique index: a report taken here and also posted to `/v1/logs`, or sent again, is kept once. While
usage is not recorded the receiver takes the report and keeps nothing, as the switch says; a store that cannot be
written makes it raise, and the door keeps the report and sends it again.

**The model asked for is kept beside the one that answered.** A caller of the door names a model; the door's pin, the
model served on this machine or a source's own name for it may answer under another name. Where the report says
both, both are kept, and every model in an answer carries `asked_for`: the names asked for, with their calls. The
tables say it only where it differs (*`qwen3.5-9b-mlx-4bit` (asked for `default`)*). Claude Code and Codex report
one model a call without saying which it is, and rows kept before this was kept have none: their model asked for
is not known (`model: null`), never the answered one copied over.

**A cost is what was said with the call, kept with how it is known.** Nothing is computed here from a price list:
this package keeps no price and applies none.

| `cost_basis` | Who said the cost | Shown as |
|---|---|---|
| `estimated` | the agent, as its own estimate (Claude Code on each call, Codex once a turn) | dollars |
| `declared` | the model door: the tokens times a price the person declared for that source's model (`keika models price`) | dollars |
| `local` | the model door: the model was served on this machine | *nothing* |
| `reported` | whoever reported, without saying how it is known | dollars |
| none | nobody: a source's model with no declared price, an agent that estimates none | a dash, and the call is counted in `unpriced` |

A sum of dollars is over the calls a cost was said for, and says beside it how many calls it leaves out
(*$0.04 + 3 calls unpriced*). *Nothing* is shown only where every cost in the row is a model served here.

**Where agents' telemetry lands: the model door.** Claude Code and Codex are pointed at the door's address, and the
door hands what they post to `usage.take` in its own process, as it does its own reports (keika-door `docs/models.md`,
*What agents report of themselves*). So their calls are recorded whether or not a Keika window is open and whether
or not `keika app` runs, while the door runs. The door is the one process that runs anyway for a call through it,
already holds this package's receiver and is already the address agents are given; a receiver of this package's
own would be a second always-on process, a second port and a second thing to keep at login.

| | |
|---|---|
| what starts the door | `keika models door start`, or `keika models use NAME`, by hand; or the system at login, and again when it fails, once `keika models door keep` has written its launch agent (macOS) |
| while it is down | an agent's export is refused at the address; the agent's exporter tries again for a short while, then drops it. Nothing on this machine keeps it, so those calls are not recorded |
| while the record cannot be written | the door answers the export `503` with `Retry-After`, and the agent sends it again |
| what the door keeps of an export | nothing: no log line, no outbox, no post onward. This package keeps counts and names, and nothing of a prompt, a tool's arguments or an account |
| the hooks | write to the store by themselves, with or without the door |

`keika usage on` asks the door whether it answers now and says so beside the lines.

## Runs: what a change cost

```text
  a session, on one change ── its calls ──▶ the model door ──▶ one report a call: the model, the tokens, the time,
                                                                 the cost, and what the call said of where it came
                                                                 from: project, change, session
                                                                        │
                                                                        ▼
        keika usage --by change   ◀──  the same rows  ──▶   /usage.json?by=change        usage.db
```

A **run** is the calls of one session on one change. A change's cost is the sum of its runs, a project's the sum of
its changes and of the calls that named none.

| | |
|---|---|
| What joins a call to a change | what the call said of itself: its project, its change, its session. The model door of keika-door takes the three from its caller, in headers or in the address the caller was given, and reports them with the call. Any other reporter may say the first two in `keika.project` and `keika.change` |
| A call that named a project and no change | counted in the project, under *no change named* |
| A call that named no project | counted in no project: it is the row *not known* of `keika usage`, and `unattributed` in every answer |
| What is never done | filling in what was not said: not from the time, not from the model, not from what the directory has checked out |
| The project | a directory. Every checkout git lists for its repository counts as the project (`among` in the answer): the door's caller names the main checkout, and a session the hooks heard names the worktree it ran in |

Every row carries the same figures, whatever the grouping, and one number is the same wherever it is shown, because
every answer is folded from the same sums:

| Figure | |
|---|---|
| `calls`, `errors` | model calls that were answered, and those that failed |
| `tokens_in`, `tokens_out`, `tokens_cache_read`, `tokens_cache_write` | as reported; tokens in without those read from the cache |
| `duration_ms` | the models' own time: the sum of each call's, as reported |
| `cost_usd`, `cost_basis`, `unpriced` | the dollars that were said, how they are known, and the calls no cost was said for |
| `sessions` | the sessions that made them |
| `updated` | the moment of the last call counted in the row. `asked`, once in the answer, is when the answer was made: the difference is the figure's age |
| `text` | the row's cost and time in words, as the tables print them (`cost`: *nothing*, *$0.0012 + 1 call unpriced*, *-*; `time`: *1.2 s*), and for a model its names (`model`: *qwen3.5-9b-mlx-4bit (asked for default)*): whatever shows the figure shows these words, so it reads the same on every surface |
| `asked_for` | on a model only (by model, and under each run): the names its calls asked for, each with `calls` and `errors`; `model: null` for calls that did not say |

What a change cost is all its runs: `--by change`, one change, and the table of changes on the page read everything
recorded unless `--days` or `--since` narrows it, so the figure on a change's row is the one on its page.

`--by change`, and `/usage.json?by=change`, give under each change its `runs`, and under each run its `models`: the
model that answered, with the same figures. The page shows one row a change. [runs.md](runs.md) is the seam for
whatever else shows a cost or makes a call: what a hosted session passes to the door, and the shape a list of
changes reads.

## Today, as the title bar shows it

```text
  ┌────────────────────────────────────────────────────────────┐
  │ project · Pages │ Editor   today: 972 tokens, $0.0012 + 2 calls unpriced · 3 min ago │   the chip, its age,
  └────────────────────────────────────────────────────────────┘
   and its hover: keika usage: since 00:00, this machine's own time, every project: 4 calls, 917 tokens in, 55 out,
   1.4 s of the models' time, $0.0012 + 2 calls unpriced; this project: $0.0012 in 2 calls; the last call …Z
```

One reading of what was spent: since midnight in this machine's own time, every project on this machine together,
the calls that named no project among them, and the share of the project the window is on. It is what a person
spending against an allowance looks at, so it is the machine's; the project's share is in the hover.

| From | Ask |
|---|---|
| a Keika window's title bar | the engine (`keika serve`) reads the entry point `meter` of the group `keika.window.readings`: `{"label": text, "title": title, "at": updated, "state"}`, every project together; `warn` while usage is no longer recorded, nothing at all while nothing is recorded |
| the project's own service | `GET /usage.json?reading=today` |
| the command line | `keika usage today [--project PATH] [--format json]`: the same object |

| Field | |
|---|---|
| `text` | the reading in a few words, as the title bar shows it: the tokens in and out, then the cost: *today: 2.8k tokens, cost nothing* (every call was a model served here), *today: 972 tokens, $0.0012 + 2 calls unpriced*, *today: 10 tokens, no cost said*, *today: no model call*. None while nothing is recorded, with `why` |
| `title` | the hover: every project's calls, tokens, the models' time and cost, this project's share, the moment of the last call |
| `all`, `mine` | every project's figures and this project's, the same figures as every row of `keika usage` (with `text.cost` and `text.time`); `mine` is None without a project |
| `from`, `asked` | midnight in this machine's own time, and the moment the reading was made |
| `updated`, `age_seconds` | the moment of the last call counted, and how long before `asked` that was: the figure's age, which the bar shows as *2 min ago* and must not leave out. It is also the reading's `at` on the title bar: a figure no call has changed for an hour reads as an hour old, and one whose reports stopped arriving shows it |

The reading is made from the same sums as `keika usage`: `keika usage --since` that midnight, by project, gives
the same figures, row by row. No allowance, nothing left of one and no reset date are read: no agent reports them
to this package, so none is shown.

## A budget: a call held before it is made

```bash
keika usage budget                           # where each limit stands, and how many calls were held today
keika usage budget set --day 5               # hold calls through the model door once $5 is spent today
keika usage budget set --change 1            # ... and on a change once it has cost $1
keika usage budget set --day 2 --project .   # one project's own day, beside the machine's
keika usage budget off --day                 # or --change; both when neither is named; --project for a project's
keika usage budget --format json
```

```text
  an agent ──▶ the model door ──▶ asks keika.door.holds: budget.hold(call) ──▶ under every limit: sent on, answered
                                        │ reads settings.json and usage.db             and reported as a call
                                        │
                                        └──▶ a limit reached: held, sent nowhere, answered 402, reported as
                                             keika.door.held ──▶ usage.db: a held call, counted apart from errors
```

A person sets limits in dollars; the model door of keika-door holds a call once what was spent has reached a limit
that applies to it. Every limit that applies is checked; the first one reached holds the call.

| Limit | Compared with | Applies to |
|---|---|---|
| `--day` | what was spent since midnight in this machine's own time, every project together: the figure on the title bar | every call through the door |
| `--change` | what the change has cost, all its runs: the figure on its row | a call that names a change |
| `--day --project PATH` | the project's share since midnight | a call that names the project, from any of its checkouts |
| `--change --project PATH` | what the change has cost | a call that names a change of the project |

What was spent is what this package recorded, the same sums as `keika usage`, the title bar and a change's row: the
costs said with the calls, the door's arithmetic on a declared price and an agent's own estimate alike. A limit of
`0` holds every call that costs anything.

| A call through the door | |
|---|---|
| to the model served on this machine | never held for its cost: it costs nothing |
| to a source's model with a declared price, under every limit that applies | sent on |
| the same, once a limit is reached | held: `402`, rule `day`, `change`, `project-day` or `project-change`, and a sentence with the limit and what was spent |
| to a model with no declared price, while a limit applies to it | held: rule `unpriced`, with the command that declares its price |
| any but the model served here, while usage is not recorded | held: rule `unrecorded` |
| the same, while the door's reports do not reach the record: this package's receiver in the door could not write the last one; or, where the door has no such receiver (a door from before), it reports nowhere or its last post did not arrive | held: rule `unreported` |
| any, while no limit applies to it | sent on |

**A call whose price is not known is held.** A budget is the promise that money is not spent past a limit without
the person knowing. A model with no declared price could cost anything; letting it through and counting it as
unpriced would let it run without bound while the limit looked kept. One command lets it through, by saying what it
costs: `keika models price SOURCE/MODEL IN OUT`. For the same reason a call is held while what was spent cannot be
known: usage not recorded, or the door's reports going nowhere or not arriving.

**When it holds.** What a call will cost is known only once it is answered. So a limit is checked before each call
against what was spent before it: the call that crosses the limit is let through, and the next is held. Calls running
at the same moment are counted when they end and are reported, so several calls at once may each be let through just
under the limit.

**How the door asks.** keika-door must not import this package, so the door asks through an entry point of its own
group: `keika.door.holds`, `budget = "keika_meter.budget:hold"`. The door shows the call as plain data before it
sends it anywhere (where it would go, the model asked for, whether it is served here, its declared price, where it
came from, whether the door's reports arrive), and the hold answers nothing or holds it; there is no answer that lets
a call through. An entry point and not a file that this package writes for the door: the hold answers from the
record itself at the moment of the call, where a file would be a second copy of what was spent, as fresh as its last
rewrite and only while something rewrites it. It is the shape keika-host gives another package's guard. The door
answers a held call in the shape of the API it called, `402` with `insufficient_quota` (OpenAI) or `billing_error`
(Anthropic) and `x-should-retry: false`, which no client retries; keika-door's `docs/models.md` has the details.

| Where it shows | |
|---|---|
| `keika usage budget` | each limit, what was spent against it, what is left, and `under`, `near` (80% or more) or `over`; for a change's limit, the change that cost most; how many calls were held today. With `--project`, the machine's limits and that project's |
| the panel | one line under the project's figures: each limit and where it stands, and the calls held today |
| the title bar | the machine's day limit: near or reached, the words are the cost against it (*today: $4.10 of $5.00 a day (82%)*, *today: $5.20 of $5.00 a day, calls held*) and the reading is `warn`; under it, the words are as before and the hover says the limit |
| `keika usage today`, `/usage.json?reading=today` | the same, with `budget`: the limit, what was spent, its share and its state |
| every table and row | `held`: the calls the door held, beside `calls` and `errors`; the tables print *1 (2 held)*. A held call was answered by no model, so it is in no model's row |

The limits are kept in `settings.json`, under `budget`, beside the switch, and written whole: the door reads them on
every call.

## What is kept, and what is not

One SQLite file, `usage.db`, and the switch, `settings.json`, in keika-meter's own directory, which keeps the name it had before the package was renamed:

| System | Directory |
|---|---|
| macOS | `~/Library/Application Support/keika-observe` |
| Linux | `$XDG_DATA_HOME/keika-observe`, or `~/.local/share/keika-observe` |
| Windows | `%LOCALAPPDATA%\keika-observe` |

`KEIKA_OBSERVE_HOME` moves it. A row is one event with these fields and no others: when, from which source, which
agent, which session, which project, which change, what kind (a call, a tool, a prompt, an edit, an ended turn, a
cost, an error), the model that answered and the model asked for, the tool's name, whether it succeeded, how long it took, the four token counts, the
cost and how it is known, and for an edit the file's path in the project. A change is kept by its id, which holds
its branch's name. A store made before changes were kept gains the two columns the first time it is opened; what it
held stays, and names no change. A store made before the model asked for was kept (schema 2) gains its column the
same way; its rows say no model asked for, which reads as not known. A store of schema 3 gains `report`, the id of
the report an event came from, and its unique index; its rows have none.

Whatever else an agent sends along is never looked at: the prompt's text, the tool's arguments and output, the
account, the address. `keika usage off` stops the writing; what was recorded stays until the file is deleted, and
`keika usage status` says where it is.

## The panel, and the addresses it takes

The package declares one panel in the `keika.panels` group, `usage`. The shell that hosts it, `keika app`, gives it a
section of the page, `/usage.json` and its three routes; the panel imports nothing of the shell.

| Address | What |
|---|---|
| `POST /v1/logs` | an OpenTelemetry logs export as JSON (gzip accepted): read into the store while recording is on, accepted and dropped while it is off |
| `POST /v1/metrics`, `/v1/traces` | accepted and not kept, so that an exporter set for every signal has nothing to retry |
| `GET /usage.json?reading=today` | what was spent today, as the title bar shows it ([above](#today-as-the-title-bar-shows-it)) |
| `GET /usage.json` | this project's usage (seven days, or everything recorded for what is one change's or by change): `days=N`, `by=model|agent|day|project|change`, `scope=all` for every project; `change=ID` and `session=ID` for the calls of one change or one session; `since=WHEN` and `until=WHEN` (seconds since 1970, or `2026-12-02T20:15:00Z`) for one stretch of time in place of `days`. Without `by`, as the page asks, the object also carries `changes`: the rows `by=change` gives |

An export in the binary encoding is answered 415 with the setting that makes it JSON; one that is not JSON, 400. The
shell keeps the door in front of the routes: a request that carries an `Origin` is refused (an exporter has none, a
web page does), and so is a body without a stated length or larger than 8 MB. The page shows the section only while
recording is on; `/usage.json` answers either way.

These routes stay for a reporter pointed at `keika app` itself. Agents are given the model door's address instead,
which `keika usage on` prints: port 8766 unless told otherwise. This package keeps that number itself, because it
imports nothing of the door; for a door on another port, `keika usage on --port N`.

## Checked against the real thing

On 2026-12-02, on an Apple M5 Pro with 48 GB: a scratch repository with two changes, each in a worktree of its own;
its own service (`keika app`, keika-desk as installed); the model door of keika-door (then keika-models) on a port of its own, with a
store of its own, reporting to that service; and behind it `qwen2.5-coder-0.5b`, served on this machine by MLX. The
record was a scratch one too, so the person's own door and record were not touched. Nothing was downloaded and
nothing was spent.

| What was done | What the record said |
|---|---|
| Three calls of one session on `branch/add-farewell`, each with the three headers; one of them streamed | one run of 3 calls: 121 tokens in (48 of them from the cache), 105 out, 501 ms, as the door's own log has them call by call |
| Two calls of another session on `branch/fix-typo`, to the address `keika models door address` printed and with no header; one of them streamed | one run of 2 calls: 77 tokens in, 15 out, 95 ms |
| The reference agent of keika-agents hosted once in each change's worktree, as that package is, given the address in the variable it reads its model's address from | two more runs, one a change. The record's tokens are the agent's own count: 1,511 in and 22 out; 1,506 in and 26 out |
| A call that named the project and no change | in the project, under *no change named* |
| A call that said nothing | in no project: the row *not known* of `keika usage`, `unattributed` in the project's answers, and counted by the door (*1 did not say where it came from*) |
| A call with a project that is no whole path, and one to an address whose piece cannot be read | each refused by the door with a 400 and one sentence; neither reached the model or the record |
| `keika usage --project … --by change --format json` held against `/usage.json?by=change` of the project's service | the same object, but for the moment each was asked |
| The page | one row a change with its runs, calls, tokens, time and *nothing* for the cost; *cost nothing: the model was served on this machine* in the sentence |

Every cost in that run was *nothing*, since the one model was served here. A cost in dollars was seen from the
suite's own reports only.

### A budget, on 2026-12-03

On 2026-12-03, with nothing paid and nothing installed: a scratch service and store; a scratch door with this code,
whose serving record pointed at the 9B model already served on this machine; and a stand-in for a priced API on
127.0.0.1, answering every call with 1,000 tokens in and 500 out, named as a source with a declared price of $10 in
and $30 out a million tokens: $0.025 a call. The budget: $0.06 a day, $1 a change. The person's own door and record
were not touched.

| What was done | What happened |
|---|---|
| a call to a model of the stand-in with no declared price | held: `402`, rule `unpriced`, with the command that declares its price; it never reached the stand-in |
| three calls to the priced model, on `branch/add-budget` | sent on and answered; the third took the day from $0.05 to $0.075, past the limit |
| a fourth, then the same call to `/v1/messages` | held: `402` with `insufficient_quota` (OpenAI's shape) and `billing_error` (Anthropic's), `x-should-retry: false`; the stand-in saw neither |
| a call to the 9B served here, past the limit | answered: a model served here is never held |
| what was recorded | `branch/add-budget`: *6 (3 held)* calls, $0.075; `keika usage budget`: *over*, 3 calls held today; the title bar *today: $0.07 of $0.06 a day, calls held* as `warn`; the page's line *reached: calls are held*; `keika models door`: *Asked before a call is sent on: `budget`; 3 calls held* |
| the day lifted, $0.05 a change | a call on `branch/add-budget` held (`change`: *has cost $0.07*); one on `branch/other` sent on |
| the service the door reports to stopped | the next call was sent on and its report failed; the one after was held (`unreported`); the 9B still answered |

### The door's reports land, on 2026-12-03

On 2026-12-03, with nothing paid and nothing installed: fresh scratch homes; a scratch door with this code on its
own port, whose serving record pointed at the 9B model already served on this machine; usage recorded in a scratch
store; and no `keika app`, no engine and nothing at all listening at the door's `--report-to`. The person's own door
and record were not touched.

| What was done | What happened |
|---|---|
| two calls to the 9B, one whole and one streamed, with Meter's receiver in the door and nobody at the address | both in the record at once (`branch/land-reports`, 2 calls); the door: *2 reported, taken in its own process by `usage`*; nothing kept in the outbox. Both answers named the model `qwen3.5-9b-mlx-4bit`, every event of the stream too, where the runtime had said `default_model` |
| the door started without the receiver, two calls, nobody at the address | *2 taken by none when made; 2 kept* in `outbox.jsonl`; nothing in the record |
| `keika app` started at the address | 22 seconds later the outbox was empty, *2 sent again*, and the two calls were in the record |
| the receiver back and `keika app` up, three calls | each taken in the door's process and posted to `/v1/logs` as well: three events in the store, three report ids, not six |

### Agents' telemetry through the door, on 2026-12-03

On 2026-12-03, with nothing paid and nothing installed, and no live agent: fresh scratch homes; a scratch door with
this code on its own port, started by hand, reporting nowhere; Meter's receiver in it. The exports were stand-ins
built from keika-meter's own test fixtures, shaped as Claude Code's (`api_request`, a `tool_result` whose arguments
were `rm -rf secret`, a `user_prompt` with its text, an email and an account id) and Codex's (`response.completed` and
`codex.turn_cost`). No launch agent was loaded: the one `keep` would write was written to scratch and checked with
`plutil -lint` (OK); `launchctl` itself is stood in for in the suite.

| What was done | What happened |
|---|---|
| `keika usage on --port 8796` before and after the door opened | *Nothing answers at http://127.0.0.1:8796 now: `keika models door start` opens the door, `keika models door keep` …*, then *The door answers at http://127.0.0.1:8796 now.* |
| Claude Code's export, as JSON, to `/v1/logs` | `200 {"partialSuccess": {}}`; `keika usage --by agent`: Claude Code, 1 call, 1,200 tokens in, 300 out, 50,000 read from the cache, $0.04 |
| Codex's export, gzipped | `200`; Codex, 1 call, 2,000 tokens in (7,000 read from the cache taken out), 400 out, $0.03 from its turn cost |
| metrics; the binary encoding; a request with an `Origin` | `200` and not kept; `415` with the setting; `403` |
| the scratch folders searched for the tool's arguments, the prompt's text, the email and the account id | in no file but the stand-ins themselves: not in the door's log, not in an outbox (there is none), not in the store |
| recording off | `200`, nothing kept |
| the store made read-only | `503`, `Retry-After: 30`; writable again, `200` and kept. `keika models door`: *4 exports taken, 1 not taken when they came* |
| the door stopped | the connection refused: what an agent's exporter sees while the door is down |

## Not yet

- Checked against the agents' documentation and source, read on 2026-12-01, and against exports made to that shape,
  posted to the door; not yet against a live agent, so whether Claude Code's and Codex's exporters state a body's
  length (the door refuses one that does not) and how long they retry are as their documentation says, not seen.
- Copilot and VS Code export spans, which are not read yet; Copilot's CLI refuses a cleartext address and writes a
  file instead.
- A call is joined to a change only when its caller said so to the model door. An agent's own telemetry (Claude
  Code, Codex) names no change, and the hooks say which directory a session works in, not which change: such a
  session is in its project, under *no change named*.
- Nothing says whether a person asked for a call. Work that ran with nobody at the window, a scheduled job or an
  agent's background work, is counted with the rest of its session and its change: the model door sees the same
  request either way and cannot say which it was, and no other reporter says it. A figure for what was spent
  unattended, apart from what the person started, is not there.
- A host that counts nothing has no figures. Some hand their hooks a session's id, its model and its directory, and
  keep no count of tokens and no cost anywhere. The hooks place such a session in its project; what it spent is
  known only for the calls it made through the model door.
- A worktree that was removed is no longer listed by git, so a session the hooks heard in it drops out of its
  project's figures and shows as a project of its own. A call through the door names the main checkout and stays.
- A change that landed is listed elsewhere by its commit; its runs stay under the `branch/NAME` they were made on.
- The conventions' records of a tool run or an agent's turn are passed over.
- Checked with the model served on this machine only. No outside API was called, since that costs: a cost with the
  basis `declared` was seen from the suite's own reports, never from a real bill.
- Whether Codex's hook session and its telemetry's `conversation.id` are the same identifier is assumed, not checked.
- A budget holds only calls through the model door. An agent that calls its provider by itself is counted when it
  reports, and its spending counts against the day, but none of its calls can be held. An agent's own estimate
  counts as spent: on a plan that is not billed by the call, that is not money that left.
