# Changelog

Dates are the day a version was tagged.

## Unreleased

- Install the same task monitor VSIX in VS Code, Cursor and Windsurf (Devin Desktop). A desktop host check verifies installation, the task panel, process sampling and exit status.

- Consolidate review evidence, project memory, tool-call rules and reported usage into one MIT plugin and one
  dependency-free Python distribution. Bundled features run from the plugin checkout without split installations.
- Add advisory `guard_check` and reported `usage_summary` MCP tools, and `keika usage import FILE` for host OTLP
  exports. Keep memory writes opt-in and marked as writes. No IDE, agent runner or model gateway is required.
- Document the consolidated scope, source revisions and the difference between protocol tests and live-host
  verification. Guard does not claim enforcement without a native pre-execution adapter.

- **A listening package hears the transcript and the compaction.** The object a `keika.hooks` listener is handed carries
  the path of the session's transcript as the host sent it (`transcript_path`), and a new kind, `compact`: Claude
  Code's, Codex's and Copilot's hooks files, and the plugin's, now also run `keika hook` before the host compacts the
  conversation (`PreCompact`), where Keika says nothing and the listener hears the transcript while it is still whole.
  `keika integration update` adds the event to a hooks file installed before.
- **Another package can add MCP tools.** An installed package that declares an entry point in the `keika.tools` group
  adds tools to `keika mcp`, after Keika's own: each a dict with a name, a description, the arguments' schema and a
  `run(arguments, call)`, where `call` holds the checkout resolved as for Keika's own tools, the client as it named
  itself and the call's `_meta`. Keika's tools keep their names; a package's tool is not declared read-only unless it
  says so; one that does not fit, or a package that cannot be loaded, is left out with one line on standard error.
- **Another package can hear the hooks.** An installed package that declares an entry point in the `keika.hooks` group is
  handed each event `keika hook` was run for, after the hook's own answer is settled: the host, the kind of event, the
  session, the directory, the project's root and the files an edit touched. Nothing is read for it unless such a
  package is installed; a listener cannot change the answer, and one that fails is passed over in silence.
- **Another package can add a command to `keika`.** An installed package that declares an entry point in the
  `keika.commands` group has its function called with the command line's subparsers, and adds the command of the entry
  point's name; `keika --help` lists it and a refused word names it. The lookup happens only when the line names a word
  `keika` does not have itself, so its own commands, the hooks and the server pay nothing for it; its own names win, and
  a package that cannot be loaded is named on standard error and left out. `keika.cli` gives such a package `add_root`,
  `root_given`, `root_of`, `positive` and `non_negative`. The first is keika-desk, the workstation built on Keika, which
  adds `keika app`: one local page for the browser with what is in hand, a card per moment and the machine.
- The plugin has an icon, `assets/logo.svg`, which Antigravity's manifest names: Keika's hourglass, one silhouette with two
  eyes and the grain that passed as a dot in the soft accent, in paper white on an ink tile, flat, so it reads on light and
  on dark; Antigravity showed a generic icon before. The editor panel's activity-bar icon is the same hourglass, in one
  colour.
- **The landed page says its numbers in sentences.** `keika landed --format html` opens with one sentence that carries
  the headline numbers (`56 changes landed on HEAD in 30 days, 2 followed by a fix`), each section opens with one too
  (the busiest day, who brought the most, what the findings foretold, the changes), and under every figure a line in
  the mono face names the command, the branch, the range and the window it comes from. The headline figures are a
  strip rather than tiles and hairlines part the sections; the figures, the tables and the JSON are unchanged.
- **One project file for the server, and the plugin for the rest.** `.mcp.json` carries `"type": "stdio"` now, the
  standard's name for a command, which Claude Code, Copilot's CLI and VS Code's Copilot runtime all read. The seven
  profiles that copied the entry into a host's own file (`cursor`, `gemini`, `junie`, `roo`, `kiro`, `warp`, `factory`)
  are gone: Cursor, Kiro and Antigravity take the plugin, and for every other host `keika integration status` prints the
  entry and the file to paste it into; a receipt that records one of them has to be removed with the previous version.
  `vscode` stays, as the deprecated Local harness's `.vscode/mcp.json`; Gemini CLI, retired for individual use, is
  listed as old, with Antigravity in its place. The README's table is one row per host.
- **The VS Code extension has a panel.** In the activity bar, one card per moment: this change (files changed since
  the base, the file to read first, who can look, the findings, the candidate tests), what landed in the last 30 days
  (and how many changes a fix followed) and the system (files with no active owner, files nothing reaches, the bus
  factor). Each card names its command and when it was asked, opens the page, and *Hand to the agent* copies the card
  as a prompt; the cards are asked again after a save. The panel wears the editor's colours and reads the same
  server as the lens and the hover. Two commands come with it, *What landed* and *Scan the repository*.
- **Copilot reads the skill, and its cloud agent and code review get the tools.** `keika integration install --agent
  copilot` now writes `.github/skills/keika/SKILL.md`, the skill Claude Code and Codex get, where Copilot's CLI, VS
  Code, app, cloud agent and code review read it; the path-scoped instructions file it wrote before
  (`.github/instructions/keika.instructions.md`, the whole skill in every request) is gone, and a receipt that still
  records it has to be removed with the previous version first. The install's note and `integration status` print the
  JSON to paste into the repository's MCP settings (Settings, Copilot, MCP servers), which the cloud agent and code
  review share; code review uses only tools that declare themselves read-only, which all of Keika's do.
  `--agent copilot-setup` writes `.github/workflows/copilot-setup-steps.yml`, the job both run before they start,
  which installs the Keika that wrote it, so that the server and the hooks of `copilot-hooks` exist there.
- **The hooks reach Copilot, Cursor, Kiro and Antigravity.** `keika integration install --agent copilot-hooks` writes
  `.github/hooks/keika.json`, which Copilot's CLI, VS Code and its cloud agent read; `cursor-hooks` adds one entry per
  event to `.cursor/hooks.json` and `kiro-hooks` writes `.kiro/hooks/keika.json`. The plugin carries Copilot's hooks in
  `com.github.copilot/hooks/hooks.json` and Antigravity's in a root `hooks.json`, each in the host's own shape. One
  command answers them all: `keika hook --host <host>` reads the event whatever the host calls its fields and answers
  in the host's JSON. After an edit the agent gets what the file reaches, as before (Antigravity's edit hook carries
  nothing back, so there the sentences go out at its next `PreInvocation`, as a system message); at a stop the
  findings go to you (Claude Code's and Codex's system message, Copilot's warning) or, with `stop_hook = "block"`, to
  the agent first, and in Cursor, Kiro and Antigravity, whose stop hooks speak only to the agent, to the agent either
  way. `integration status` names the hooks file of each of these hosts; its Copilot row is called Copilot now. The
  [hooks page](docs/guide/hooks.md) has the table of hosts.
- **The plugin installs in every agent that reads Agent Plugins 1.0, and in Antigravity.** The repository root was
  already the manifest Codex reads; Copilot's CLI (`copilot plugin install tianyi-zhang-02/keika`), VS Code, the Copilot
  app, Cursor and Kiro read the same `plugin.json`, `skills/` and `mcp.json`, and Antigravity gets its own manifest,
  `.antigravity-plugin/plugin.json`, and server file, `mcp_config.json` (`agy plugin install
  https://github.com/tianyi-zhang-02/keika`); the [plugins page](docs/guide/plugins.md) has each host's line. A
  plugin's server now starts as `keika mcp --plugin`: a host starts it in the plugin's own directory, which is never
  taken for the checkout, so until the host names one (the roots a client lists, the workspaces a Codex call carries)
  the tools answer that none is named, `keika_repos` lists none, and a call may pass `root` as the absolute path of the
  repository, which the server keeps. Claude Code's manifest is unchanged (it passes the project as `--root`). The
  hooks still reach Claude Code and Codex only; CI validates Antigravity's files with `agy plugin validate`.
- **Keika is the new name of tessri.** The project, the Python package, the command, the configuration
  (`.keika.toml`, `[tool.keika]`), the cache directory and `KEIKA_CACHE_DIR`, the `keika.analyzers` entry-point
  group, the integration receipt, the bundled skill and plugin, the MCP tools (`keika_scan` ... `keika_landed`), the
  VS Code extension and the repository are all called `keika` now. The commands keep their words (`keika landed`,
  `keika brief`), and the pages, the guide and the JSON `kind` values are unchanged. Nothing was published under the
  old name, so there is no compatibility layer: [formerly.md](docs/guide/formerly.md) lists what to rename. For
  readers of the output, `tool.name` is `keika` (the schema version is unchanged), SARIF rule ids are `keika/<kind>`
  under the driver `keika` with the base id `KEIKA_ROOT`, the scan heading is `# Keika report`, and stderr lines
  start with `keika:`.
- `keika` with no command picks by the state of the repository: a change in hand (uncommitted work, or commits since
  the default branch) gets the brief; a clean checkout on the default branch gets what landed. `keika PATH` does the
  same for another checkout, and `--format`, `--out` and `--limit` reach whichever it picked. The README opens with
  the three moments, and the guide's index and the site's navigation are grouped by them: a change in hand, what
  landed, the system.
- `keika landed --format html` renders the result as one offline page, the figures first: the headline numbers as
  tiles, changes and lines of code per day as columns, the per-person table with a bar per count, a pair of bars per
  finding kind (the changes carrying it over the changes without it, the part followed by a fix in the darker step),
  the companions left untouched as a meter, and the changes with their evidence folded away. Every figure keeps its
  numbers in text and the whole JSON is at the end; no font, script or image is fetched.
- `keika landed` reads the branch backwards, one change at a time: every commit on the first-parent line of the
  last N days (a merge counts as the whole pull request, `#N` and the title read from the subject GitHub writes),
  who brought it, what it touched, what `check` would have found when it landed (the tree at the commit against its
  first parent, with history read up to that parent), the companions it left untouched, the definitions it touched,
  and what followed: a fix or revert commit touching its code files within the window (30 days), a revert naming it,
  the companions touched after. The page sums it per person (changes, lines, areas, findings, no test touched, code
  outside the areas the author had maintained; never a leaderboard, and a bot stays a bot) and per finding kind
  (changes carrying it against changes without it, followed by a fix or not, `(few)` under five), so the evaluation
  shows what it foretold on this repository, as counts. Each change's record apart from its outcome is kept in the
  cache, so a daily run evaluates only what landed since; 55 changes of this repository took 28 s once and 0.1 s
  after. The MCP tool is `keika_landed`; the guide has [a page](docs/guide/landed.md). `analyze` reads the history
  of one checkout for a tree written elsewhere (`history`), `gitlog.diff` compares two commits, and `symbols` reads
  the new side of a change from a commit.
- `triage` and the brief name the files that usually change with the changed files and are not in this change: for
  each changed code file, the commits that touched it in the last 365 days up to the base (the latest 50, under the
  name each file has now; merges, bulk commits and ignored authors apart), and the other files in at least half of
  them, three at least, that still exist and the change leaves untouched. Each row carries `companions` (`commits`,
  `window_days`, `usually_with` with `together`), the triage JSON a `companions` list grouped by companion
  (`with`: changed file, `together`, `of`) and `summary.companions`; the page prints one sentence ("Usually changed
  together, not in this change: `docs/guide/brief.md` (with `keika/brief.py` 9 of 10 commits) ..."), the brief
  repeats it under *Look first* and opens an item for a person (`companions-untouched`). On this repository the
  sentence named the guide pages, the skill and the README that an edit to `brief.py` and `triage.py` usually comes
  with; on a 13-commit repository it named the test files beside the code. A companion is a prompt to check, not a
  rule, and the notes say so. `gitlog.co_changes` reads the history in two `git log` calls.
- The repository is an installable plugin for Claude Code and for Codex: `claude plugin marketplace add
  tianyi-zhang-02/keika` and `claude plugin install keika@keika`, or `codex plugin marketplace add
  tianyi-zhang-02/keika` and `codex plugin add keika@keika`, bring the skill, the nine tools and the two hooks to
  every project, with nothing written into any of them. (Since 0.3.0 the root had a bare Claude Code manifest with
  the skill alone and no marketplace to install it from.) `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` are Claude
  Code's; `plugin.json`, `mcp.json` and `.agents/plugins/marketplace.json` are Codex's, in the Agent Plugins format;
  `hooks/hooks.json` is shared, and `scripts/keika` runs the Keika of the checkout with `python3` (3.11 or newer), so
  the plugin needs no `pip install`. CI validates the Claude Code manifests; `tests/test_plugins.py` holds the
  files to what the hosts expect. The guide has [a page](docs/guide/plugins.md).
- `keika mcp` without `--root` takes the checkout from the host instead of assuming the current directory: a
  client whose `initialize` offers `roots` is asked `roots/list` once it is ready (and again on
  `notifications/roots/list_changed`), and its `file:` roots that are directories become the checkouts; a Codex call,
  which carries the turn's `workspaces` in its `_meta`, names them the same way; until a host has spoken the current
  directory serves, as before. A plugin's server is started in the plugin's own directory, so this is what points it
  at the project. `--root` still settles the matter by itself.
- `why` holds every definition of a code file against the tests that reach it. The JSON gets `definitions`: each
  function, class and method with its lines and `named_in`, the reaching tests whose code uses its name (the same
  rule as the triage join: identifiers only, the last segment of a dotted name, three characters or more, not
  private, not `default`, `constructor` or a dunder, else `null`), with `tests` (the set `impact` counts), `unread`
  and the counts `named`, `unnamed` and `unsearched`; a test file or a language without a definitions reader says
  so under `available`. The text gets one `definitions:` line. The VS Code extension's hover now opens with what the
  reaching tests say about the definition under the cursor: named in which, named in none, or not searched.
- A VS Code extension, `editors/vscode`, with no dependency of its own: a code lens over each Python, JavaScript
  and TypeScript file (dependents, candidate tests, maintainers, last commit) and a hover over each definition with
  the file's status, reachability, maintainers, history, dependents and tests, both from `keika why` and
  `keika impact`; `why`, `impact`, `triage`, `check` and `brief` as commands that open read-only pages; the seven
  questions as tools for the chat agent (`#keikaImpact` and the rest); one `keika mcp` server per workspace
  folder, spoken to over the protocol's stdio transport, so the editor and the agent see the same numbers. What the
  uncommitted work did to the structure appears as problems on the files it concerns (a deleted file still imported,
  at the import; a new file nothing reaches; the import that closes a new cycle; a document or config still naming a
  deleted file; changed code nobody active maintains), with the check's severity and words, checked again after each
  save; the status bar counts them and opens the check page, and `keika.problems` turns it off. Its tests
  run with `node --test` against the real server on the checkout, and CI packages it. Publishing to the Marketplace
  and Open VSX (which Cursor, Windsurf and Kiro read) is a release step; the guide has [a page](docs/guide/vscode.md).
- The brief and `triage` say which of the definitions a change touched are named by a test that reaches the file,
  and which by none. `mentions.py` joins *What changed in them, by definition* with the candidate tests: each test's
  code is read with the language's own token reader (Python's `tokenize`, the JavaScript reader), so a name counts
  when it appears as an identifier in code, not in a string or a comment, and only the last segment of a name is
  searched (`Shape.area` -> `area`), when it is three characters or more, not private by convention (`_helper`) and
  not `default`, `constructor` or a dunder; the rest are listed as not searched. Each row's `symbols` carries `named_in` (definition -> tests, nearest first) and
  `unsearched`, the summary counts `definitions`, the pages print one sentence ("By name, in the tests that reach their
  file: ..."), and the brief opens two items for a person: definitions no reaching test names, and a removed
  definition a test still names. The note says what a mention is and is not. The brief's word budget rose from 800 to
  900 to hold it.
- A change can be handed over as one offline HTML brief: `brief --format html --out brief.html` renders the same
  evidence as Markdown and JSON, with expandable file reasons, finding details, validation reports and full JSON.
  Host-supplied validation is explicitly not verified against the current code snapshot. The landing page and README
  now start with one reproducible teaching review, drawn as changed, deleted and unchanged files with their import
  relationships; its generator runs two real billing tests in a temporary fixture
  whose unchanged reporting importer still names a deleted module. The site preserves the three looks and themes,
  adds the worked example even without `--demo`, and leads with tasks, evidence and engineering posts.
- *What changed in them, by definition* now names JavaScript and TypeScript as well as Python. `analyzers/jsdefs.py`
  reads a file without a parser: tokens, with strings, templates, comments and regex literals told apart from code,
  then braces matched to find each body. It names function declarations, classes and their methods, a variable, an
  export or a member (`Foo.prototype.bar`, `exports.run`, `this.handle`) assigned a function, a class or, at module
  level, an object literal and that object's methods (`nodeOps.insert`), and interfaces, type aliases, enums and
  namespaces, nested ones through their holder; a callback has no name, so what it holds is named by the definition
  around it, except a test's callback (`describe`, `it`, `test` and their `.only`/`.skip`), which its title names, so
  a change inside a spec file is named by the test rather than left at module level. Statements without semicolons end at a line break that nothing continues across, overloads and abstract
  methods are not definitions, and two JSX ambiguities are told apart by what precedes them: an apostrophe in text
  (`Don't`) opens no string, and a slash after `}` or `>` divides no regex. A file whose braces or literals never
  close is reported as unread rather than guessed at. Read on 620 files of a TypeScript monorepo and a React front
  end: all of them read, in about a second. Other languages still say so.
- The site has three looks, and the visitor picks. A control in the top bar, beside the theme switch, chooses
  *Editorial*, *Panel* or *Swiss*; the choice is kept in the browser and read before the page paints. Editorial, the
  default, puts the violet band away, sets the headings in Newsreader, a serif served from `fonts/` beside its
  notice, and keeps the violet for links and for Keika in the drawings; Panel is the band, the glass panel and the
  cards as they were; Swiss keeps the sans, trades fills and radii for rules and draws the figures in ink. All three
  take their colours from the same light and dark values, and the looks are token overrides on one stylesheet. The
  landing page now restores the theme before it paints, as the other pages did. The README opens with the drawing
  and the four answers.
- The blog's posts are engineering stories now. The four posts were rewritten around what happened and what the
  numbers were: the risk score that lost its own backtest and the test that replaced it, with the large
  repository's table; the reviewer match on both repositories, the rerank it caused and the two things that had to
  change to measure it; a real brief walked through section by section with the rule behind each; and the map of
  the code with the analyzer interface and the suite's style. Two posts are new: the one-pass analyzer and the cache,
  with the numbers and the rules the cache keeps; and the first run of the suite on Windows and macOS, the eleven
  failures by cause and the two that were the code's.
- The site has a blog and a board. `docs/blog/` holds posts as Markdown, `YYYY-MM-DD-slug.md` with an optional
  order for a day's posts; the build renders each with the guide's chrome and the drawings inline, lists them newest
  first with the post's first drawing as its card, indexes them for the search and adds them to the sitemap. Four
  posts open it: why there is no risk score, who can look held against who reviewed, one page to hand a change over,
  and how the code is put together for whoever wants to change it. A sixth drawing, the reviewer match on two
  repositories, joins the five. With `--demo`, the board at `board/` is Keika on its own history, for fun: who
  committed in the last 90 days, all time, and the code files each person maintains most, from the same reading of
  the history the demo uses, names as git has them and never an address; the footer links it, and *Blog* sits in the
  top bar.
- Faster, and a cache. The Python analyzer reads a tree in one pass: the statements for imports and docstrings, and
  the expressions of a statement only when one of its lines holds a quote, which every string literal does, so the
  walk that was most of a scan now takes a fifth of the time and finds the same things. What the analyzers read from
  each file is then kept between runs in the user's cache directory, keyed by the file's content, so a second run
  parses only what changed: `check` shares it with the scratch copy of the base, worktrees share it with their
  repository, and the hooks and the server, which run at every edit and every call, run warm. On a repository of
  1,900 files (730 of them Python) `scan` went from 3.7 seconds to 2.6 cold and 0.6 warm; `impact` takes 2.5 and
  0.6, `brief` 4.7 and 1.8. The output is the same with the cache, without it (`--no-cache`, `keika mcp --no-cache`,
  `cache = false` in the configuration) and after the directory is deleted, and nothing is written into the
  repository. [Configuration](docs/guide/configuration.md) says where it lives.
- The front doors do more. The site searches the guide: `/` or Ctrl K (⌘K) opens a search over every page and
  section, with the matching words marked and the keyboard moving through the places found. Guide pages carry the
  page before and after in reading order, an edit link to their Markdown, and a skip link to the content; every page
  has a canonical address and the card a link to it shows elsewhere; a wrong address gets a page that says so and
  searches; a sitemap and robots.txt. The README leads with its badges, a table of where Keika goes in an agent's
  loop and a table of the questions and their commands; the repository gains a contributing guide, a security policy,
  two issue forms (something broke; Keika said something wrong, with the evidence it gave) and a pull request
  template.
- The backtest and the reviewer match ran on a second repository: `pytest`, small, old, maintained by a few core
  developers and merged with merge commits, where `nemo-rl` is large, young and squashed. The order `triage` uses
  holds there, by less: 0.64 against 0.54 for the size of the change over twelve months, 0.66 against 0.53 with
  pytest's own bug-fix changelog fragments as the label, 0.69 against 0.57 over 36 months; fix history and dependents
  add nothing on either repository; files one import apart still change together far more often than files that
  merely share a directory, though the multiplier is not comparable between repositories. *Who can look* on its pull
  requests: the ownership list and a plain count of recent committers to the same files are about even again, two
  people again take half the review slots, and naming the repository's busiest people, which lost on the large
  repository, wins on the small one, where four people write and review most of the code.
  [The backtest](docs/guide/backtest.md) and [the reviewer match](docs/guide/reviewer-match.md) carry both outputs,
  and the brief's note on the order now says two repositories.
- *Who can look* is ranked by recent commits, and the page names the repository's regulars. The people `triage` and
  the brief offer, the authors apart, are now those who committed to the changed files in the last year, most commits
  first, then those who hold a share of the files' history without a commit this year; the share used to rank alone.
  The reviewer match on two repositories had found that the share did not beat a plain count of recent committers; on
  the list as it ships the large repository's recall went from 0.33 to 0.39 and its first name hit on 29% of the pull
  requests instead of 18%, the small one's recall from 0.46 to 0.48, with precision within a point of the plain
  count's (0.28 against 0.27). Below that line the page names *the repository's regulars*, the busiest committers of
  the last 90 days with their share of its commits, merges included, when they are not already offered, because on
  the small repository they beat every file-level list: where a few people review everything they are the reviewers
  whatever the files. Each reviewer row carries `commits`; `triage` and the brief's `people` carry `regulars`
  (`window_days`, `commits`, `committers`, `people` with `commits` and `share`); `tools/reviewer_match.py` scores
  both lists beside the baselines. On the way the service account that commits most to the large repository turned
  up first among its regulars, so a name or address ending in `-ci` or `-bot` now counts as automation, like `[bot]`,
  dependabot, renovate, github-actions and pre-commit-ci, wherever Keika reads history: such an account owns nothing
  and is offered to nobody. [The reviewer match](docs/guide/reviewer-match.md) has the numbers.
- The backtest ran on a third repository, `vuejs/core`: TypeScript, a monorepo of 13 packages, squashed pull requests,
  a small core team. The order `triage` uses holds there too: 0.66 against 0.57 for the size of the change over
  twelve months, ahead in eight of twelve, 0.71 against 0.53 over 36; fix history is a point ahead for the first
  time (0.67 against 0.66) and still does not rank; dependents trail again (0.56). Files one import apart co-changed
  28 times as often as unrelated pairs, so the one-hop claim survives a change of language, while same-directory
  pairs are too few in a monorepo of small packages to say much. The reviewer match found nothing to judge there:
  15 of its 300 merged pull requests carry a review by someone other than the authors, so that page records the limit
  rather than a table. The notes in the brief and in `triage` now say three repositories.
  [The backtest](docs/guide/backtest.md) has the output.
- The landing page says less and shows more. Each idea has one drawing and a caption: the layer Keika is, between
  whoever writes the code and whoever answers for it; the pipeline, one pass and one view per question; the backtest
  on three repositories as a chart; the six stations of a change and their commands. The five questions are one row
  of icon, question and command; the example shows the opening of the real output and folds the rest under a
  summary; the three cards about how it works, the three quotes and the three long steps are gone. The hand-off brief
  in the hero and the drawing of the example's reach stay as they were.
- The drawings have one source and reach the README and the guide. `tools/figures.py` holds the five figures (the
  layer, the pipeline, the backtest chart, the six stations, the anatomy of the brief) and gives each as an inline
  SVG for the site, where the stylesheet colours it and the theme toggle applies, and as a standalone file under
  `docs/guide/figures/`, styled for light and for dark on an opaque card, for Markdown viewers that show an SVG as
  an image; `--check` says whether the files are current, and a test keeps them so. A guide page places a figure
  with an ordinary image line, which the site inlines and GitHub shows as the file; the README shows the layer, the
  six stations and the pipeline, and the architecture, backtest, when and brief pages each show theirs.
- `triage` and the brief name the functions and classes a change touched. Under the *Look first* table, one line per
  file says which definitions the change added, changed or removed, and whether it touched module-level code, named
  the way a reader names them (`Shape.area`): the diff's hunks say which lines moved, Python's own parser says which
  `def` or `class` holds each line, in the working tree and at the base. Each row carries it as `symbols`. Definitions
  are read for Python only; a file in another language, or one the parser cannot read, says so instead of guessing.
- The command line writes UTF-8 whatever its stream was opened with. A pipe or a file on Windows takes the legacy
  code page, which has no arrow, no middle dot and none of the scripts a path can hold, and Python would have
  stopped at the first such character; the pages and the JSON are UTF-8 wherever they go now. The test suite runs
  on Windows and macOS in CI beside Linux, and the package says it is operating-system independent. The first run
  on Windows found two things in the code: an Astro file with CRLF line endings lost its frontmatter imports, and
  `integration install` noticed a file standing where a directory is needed only after writing, since Windows reports
  that path as missing rather than as not a directory; both are fixed, and the rest was the suite's own fixtures.
- The server goes into more hosts' project files. `keika integration install --agent cursor`, `gemini`, `junie`, `roo`,
  `kiro`, `warp` or `factory` puts the `.mcp.json` entry into the file that host reads for the project (`.cursor/mcp.json`,
  `.gemini/settings.json` beside whatever else the settings hold, `.junie/mcp/mcp.json`, `.roo/mcp.json`,
  `.kiro/settings/mcp.json`, `.warp/.mcp.json`, `.factory/mcp.json`), with the receipt and the removal the other profiles
  have; `status` lists those hosts and Windsurf, whose configuration is yours alone, with what is left to do; the
  Copilot coding agent's entry to paste carries its `type`. Each path is the host's documentation as read on 2026-11-20.

## 0.4.0 (2026-11-14)

- `keika integration install --agent claude-hooks` (or `codex-hooks`) puts Keika into the agent's own loop. Two
  hook groups go into `.claude/settings.json` or `.codex/hooks.json`, next to whatever is there, and run
  `keika hook`, a new command that reads the host's event on stdin and answers with the host's JSON or with
  nothing: after an edit, what the edited code file can reach (the files that depend on it, the tests that reach
  it, who maintains the code it reaches), once per file and session; when the agent stops, the warn and block
  findings of `check --since HEAD` on the uncommitted work, once each, to the person as a message or, with
  `stop_hook = "block"` in the configuration, to the agent first. A new receipt kind, `hooks`, finds the groups
  again by their exact content, so `update` and `remove` never touch your own hooks; `integration status` names
  the hooks file per host.
- `brief --report FILE` and `impact --report FILE` (and `report` on the MCP tools) read a test report the host wrote,
  JUnit XML as pytest `--junitxml`, jest-junit and most CI systems produce it, and hold the candidate tests against
  it: each is passed, failed, skipped or not run, the page says how many of the candidates ran, and a failed or
  missing candidate is an item for a person. Nothing is inferred: a candidate the report does not mention did not
  run, as far as the report says. Triage's JSON carries every candidate path under `tests.paths`.
- `brief --coverage FILE` (and `coverage` on the MCP tool) reads a coverage report the host wrote, Cobertura or Clover
  XML, lcov or coverage.py's JSON, and holds the lines the change added or changed against it: of the changed lines in
  the code files the analyzers read, tests left out, how many the report has a statement on, how many of those ran
  under the recorded tests and which did not, line by line, and which changed files the report does not measure at
  all. The ones that did not run, and the files not measured, are items for a person. A test report's case now also
  finds its file through the suite it is in when the suite is named after the file, as jest-junit's `{filepath}` is.
- `check` reads the names of files outside import statements for one finding and says so: a file the change deleted
  or moved that an untouched file still names is a `dangling-reference`, with the kind of every name: in a config or a
  script (a warning: wiring that now points at nothing), in a string or a dynamic import (a warning for a person, since
  such a name is a guess that the file is loaded at run time), or in documentation (a note; changelogs and release
  notes are left alone, since they name deleted files on purpose). `dangling_references` in the JSON, a rule in the
  SARIF. A stranded file now lists every link the change cut, with its kind. The report's caveat about names that fit
  several files now covers the names the analyzers found in code, not only those in configs and scripts.
- A module turned into a package (`x.py` moved into `x/`, with an `x/__init__.py` in its place), or the reverse, keeps
  its import name, so `check` no longer reports its importers as dangling; and a package `__init__.py` deleted while a
  module the name names stays (or goes with it, in which case the module's own row names the referrer) is no longer a
  `dangling-reference`, since Python only ran it on the way. A file name in a string of Python code,
  `"setup.py"`, is a path, not the dotted name `setup.py`, so it no longer links the file to a top-level module `setup`.
- `tools/backtest.py` publishes the test behind the order `triage` uses and the review set `impact` draws. On any
  repository's history it scores the files each change touched with what git knew when the change landed, against
  the fixes of the following 30 days, and compares how often files one import apart, two apart, in the same
  directory or unrelated change together. [The backtest](docs/guide/backtest.md) in the guide is its output on one
  repository, and the wording of `triage` and the guide follows those numbers.
- `tools/reviewer_match.py` publishes the test behind *who can look*: on a repository's merged pull requests, read
  through the GitHub command line, it offers triage's reviewer list at each pull request's base with the clock at
  its merge, alongside two baselines from git alone and one from the review data, and scores each against who
  reviewed. [The reviewer match](docs/guide/reviewer-match.md) in the guide is its output on one repository: naming
  the people behind the changed files beats naming the busiest people, triage's ownership does not beat a plain
  count of recent committers to those files, and most reviewing there was done by two people git cannot name.
- `tools/deletions.py` replays every change of a repository's history that deleted or moved a code file through
  `check` and says what became of each name left behind: removed, restored, or still there, and after how long. On
  one repository's last year every name it reports is a real loose end; the three false alarms it exposed are the fixes
  above.
- The site's landing page now leads with a brief: the command line, the scope and the three steps *Look first*, *What
  changed* and *Validation* of `keika brief` on the latest change on this repository's `main`, with the candidate
  tests labelled apart from the checks the host ran, and the drawing's key telling an import statement from a name
  found in a string, a config or a dynamic import. The demo pages, the brief and the HTML report of this repository,
  are rebuilt from it on every push to `main`. The guide's reference gains the backtest and the reviewer match.
- A version tag publishes the package. `git tag v0.4.0 && git push origin v0.4.0` runs `.github/workflows/release.yml`:
  `tools/release_notes.py` checks that the tag is the version `keika/__init__.py` and `pyproject.toml` state and that
  this file has the version's dated section, then the sdist and the wheel are built, the wheel is installed on 3.11
  and 3.12 and runs `keika scan` on the repository, PyPI accepts the workflow's identity (trusted publishing, nothing
  secret in the repository), and the GitHub release is created with the section as its notes. Nothing of Keika had
  reached PyPI before: `pip install keika` found nothing through 0.3.0, which was prepared and never uploaded.

## 0.3.0 (2026-11-06)

0.3.0 reached `main` on this day and was never tagged or uploaded, so the paragraph below about PyPI came true
only with 0.4.0.

**On PyPI.** `pip install tessri`, `uvx tessri scan .` and `pipx run tessri` install the real package, and so do
the `command: tessri` of the MCP profiles, the `pip install tessri` of a Copilot setup step and of the report
workflow.

**The old name is gone**, as 0.2.0 announced: the `repolife` command and module, `.repolife.toml` and
`[tool.repolife]`, the `repolife.analyzers` entry-point group, and the reading of a receipt, skill files and
`AGENTS.md` markers that 0.1.x wrote. To upgrade: rename `.repolife.toml` to `.tessri.toml` and `[tool.repolife]`
to `[tool.tessri]` (0.3.0 does not read the old names and does not notice them, where 0.2.x said so on every
run); register analyzer plugins under `tessri.analyzers`; and move an integration that 0.1.x installed with
`tessri integration update` on 0.2.x before upgrading, or delete its files by hand and install again.
`import repolife` is an ImportError.

Behaviour changes:

- `triage`, `check` and `brief` without `--since` compare the branch with the default branch instead of looking at
  the uncommitted work alone: the branch the remote declares (`origin/HEAD`), else the first of `origin/main`,
  `origin/master`, `main` and `master` that exists, else `HEAD`. On the default branch itself the change is still
  the uncommitted work, and `--since HEAD` keeps the old meaning everywhere. The ref chosen is `change.since` in
  the output and in the first line of the page, so a reader sees which base the change was judged against. The
  MCP `since` argument has the same default.
- `--repo PATH` on every command. `scan`, `graph` and `integration` keep the positional root as the same thing,
  and giving both with different values is an error.
- `keika init` is folded into `keika integration`. `--agent config` seeds `.keika.toml` with every option
  commented out; the file is yours from the moment it is written, `update` never rewrites it, a deleted one is
  forgotten rather than recreated, and `remove` deletes it only while it is untouched and otherwise just stops
  recording it (a target of kind `seed` in the receipt; `manifest_version` stays 1). `--agent report` installs
  the weekly scan workflow at `.github/workflows/keika-report.yml`, managed like a skill, pinned to the Keika
  that installed it (`pip install keika==<version>`; after an upgrade `status` says `installed-outdated` and
  `update` refreshes the pin) in place of `--install-spec`. The `.gitignore` line `init` added (`.keika/`, a directory
  nothing writes) is not carried over, and a workflow `init` wrote at `.github/workflows/keika.yml` is an
  unmanaged file to delete once `report` is installed.
- The skill's note on roots says `--repo` first; `keika --help` no longer mentions the former name.

Also in this version, since 0.2.0:

- `keika integration install --agent review`: the review brief on every pull request, whoever or whatever wrote
  it. The workflow (`.github/workflows/keika-review.yml`, managed like a skill and pinned the same way) checks the
  branch out as pushed with the whole history, runs `keika brief --since origin/<base>` with the pull request's
  own base, posts the page as one comment that it finds again by its marker and updates in place on every push,
  puts the same page in the run's summary, and keeps it with `check --format sarif --locationless omit` as an
  artifact. From a fork, whose token cannot comment, the summary and the artifact are all there is. The gate and
  the upload to code scanning are commented lines, the team's to turn on. This repository runs it on its own pull
  requests.
- `keika brief --since <base>`: one page to hand a change over, with the sections the review-brief design asked for.
  It is triage and check from one pair of analyses (the base and the working tree, each analysed once, so the page
  costs what `check` costs): the exact state the evidence describes (full base and HEAD, the commits on the way in
  their authors' words, the uncommitted files in scope), the files to look at first with triage's reasons, the
  findings, the candidate tests kept apart from the checks the host ran (`--ran`, repeatable, recorded verbatim;
  without it the page says that none was recorded, and an execution is never inferred from a candidate), who can
  look, what needs a person, and what was not analysed (a changed file in a language without an analyzer is named,
  not dropped). Every shortened list carries its count, and the JSON (`kind: "brief"`) holds the whole `triage` and
  `check` objects. The MCP server serves it as `keika_brief` (`ran` is an array of strings); the skill, the
  `AGENTS.md` block and Copilot's instructions name it. `triage.compute` and `since.check` take analyses the caller
  made (`analysis=`, `analyses=`); without them they work as before.
- `keika mcp`: the questions as Model Context Protocol tools over stdin/stdout, with nothing installed. Eight
  read-only tools mirror the commands (`keika_repos`, `keika_scan`, `keika_why`, `keika_impact`,
  `keika_graph`, `keika_triage`, `keika_check`, `keika_brief`); each returns the command's `--format json` object as
  `structuredContent` and its text as `content`, from one analysis. `--root` is repeatable, so one server serves
  several checkouts and a tool names one with `root`. A mistake in the arguments is a tool result in the sentence
  the command prints; a malformed request is a JSON-RPC error. Both the 2026-07-28 revision of the protocol
  (`_meta` version, `server/discover`) and the earlier `initialize` handshake are spoken. An analysis is reused
  across calls while the checkout's fingerprint holds (HEAD, the changed and untracked paths with their sizes and
  modification times, the configuration files) and for at most an hour, so asking several questions about one
  checkout costs one analysis (2.5 to 3 seconds on a 2,000-file repository, 30 to 85 ms to check the fingerprint);
  `keika_triage` and `keika_check` always read afresh.
- `keika integration` gains three profiles: `mcp` (the `mcpServers.keika` entry in `.mcp.json`), `vscode` (the
  `servers.keika` entry in `.vscode/mcp.json`) and `copilot` (`.github/instructions/keika.instructions.md`, the
  skill under Copilot's frontmatter). An entry profile records the entry, not the file: an existing file keeps its
  other entries; one that cannot be read as JSON, or already has the entry, is a conflict. `status` says per host
  which file carries its instructions, which points it at the server, and what is left to do, with the line to run
  for Codex and the JSON to paste for Copilot's coding agent. The skill and `AGENTS.md` block name the tools.
- JSON: the scan object carries `kind: "scan"` and the impact object `schema_version`, which the JSON guide said it
  had; nothing else changed and `schema_version` stays 1.
- A page (`.html`) wires in what it loads and only mentions what it says. Its `src` attributes, `<link href>` and
  inline `<script>` code are wiring, as before (`<script src="/src/main.tsx">` makes that file an entry point);
  its text, its hyperlinks and its other attributes are now a mention, like a README's, where every path in the
  file used to count as wiring. On this repository the landing page's sentence about `keika/graph.py` had made
  that file and `keika/config.py` "reachable from a production entry point" through `config-ref: site/index.html`;
  `why` now shows the import route and lists the page under `mentioned in docs`. A page under `docs/` is all
  mention, as before.
- `why` says what evidence each edge rests on, with the names `impact` uses: `pkg/loader.py (string)` under
  `depended on by` or `depends on`, and `-(string)->` for a hop of the `reached via` route; an import statement
  goes unmarked. The JSON carries the same under `graph.kinds` (`reached_via`, `dependents`, `depends_on`); no
  existing key changed.

## 0.2.0 (2026-11-04)

**Tessri is the new name of repolife.** The project, the Python package, the command, the configuration, the
integration receipt, the bundled skill, the SARIF output and the repository are all called `tessri` now. The old
name keeps working through 0.2.x and goes away in 0.3.0:

- `repolife ...` and `python -m repolife ...` run the same program after a one-line notice on stderr.
  `import repolife` works with a `DeprecationWarning`, and `repolife.<module>` resolves to `tessri.<module>` as an
  attribute.
- `.repolife.toml` and `[tool.repolife]` are read when `.tessri.toml` and `[tool.tessri]` are absent, with a notice
  on stderr. When both exist the new one is in force and the old one is ignored, also with a notice.
- An integration receipt, skill files and AGENTS.md markers written by 0.1.x are recognised by
  `tessri integration status` and moved to the new names by the next `install`, `update` or `remove`: the skill is
  created at `.claude/skills/tessri/SKILL.md` (or `.agents/skills/tessri/SKILL.md`) and the old file removed in the
  same run, the AGENTS.md block is rewritten in place with the new markers, and the receipt is written as
  `.tessri-integration.json` with the old file deleted. A user-modified old file is a conflict, as before, and then
  nothing is written.
- `tessri init` replaces an AGENTS.md block that `repolife init` wrote instead of adding a second one.
- Analyzer plugins registered under the `repolife.analyzers` entry-point group keep loading.

What a reader of the output sees change:

- JSON: `meta.tool.name`, and the top-level `tool.name` of scan and integration results, is `tessri`.
  `schema_version` stays 1: no key changed its name or meaning.
- SARIF: the driver is `tessri`, rule ids are `tessri/<kind>`, the property bags are `tessri/finding`,
  `tessri/check` and `tessri/locationless`, and the URI base id is `TESSRI_ROOT`. Code-scanning alert continuity
  from a `repolife/<kind>` rule does not carry over.
- Markdown: the scan heading is `# Tessri report: <repo>`. Error lines on stderr start with `tessri:`.

Also in this version:

- `check --format sarif --locationless keep|omit`. GitHub code scanning rejects a log that contains a result
  without a location; `omit` moves such findings out of `results` and whole into
  `run.properties["tessri/locationless"].omitted`, next to their `count` and the `policy`, which are recorded under
  both policies. Nothing is invented and nothing is dropped; `--fail-on` counts findings, not displayed results.
- A GitHub Actions workflow runs the test suite on Python 3.11 and 3.12 for every push to `main` and every pull
  request.
- Git history follows the renames git detects: activity, authors, fix counts, ownership credit and the review
  windows are read under a file's current name, so a move no longer restarts its history (this repository's own
  rename had made every file look one commit old). A pure move is activity but credits nobody with maintenance.
  A file rewritten beyond git's similarity threshold when moved starts over; a path re-created after a move is a new file.
- A file name that several files share names none of them. A bare `utils.py` in a config, a script or a string used
  to resolve to every `utils.py` in the repository (on one 2,000-file repository, fourteen such names fanned out to
  701 files, `__init__.py` alone to 432), making them all reachable and giving each a `string` edge; now such a name
  resolves to nothing, the scan's caveats list the names configs and scripts used with how many files each fits, and
  an `entry` in the configuration still means every file it fits. The bare `__init__.py` and `__main__.py` never
  name a file. Verdicts on that repository did not change; a third of its `string` edges were this.
- `check` and `triage` follow the renames git detects. A moved file is one changed file under its new name, with the
  lines edited on the way (a pure move has none) and its old path as `from`; the summary counts it under `moved`.
  `check` compares the two sides under the new names, so a renamed package keeps its cycles, dependencies and orphans
  instead of reporting them gone and new again; a file moved but still imported under its old name by a file the change
  did not touch is a `dangling-import` (`moved_to` names the new path); and moved code keeps its maintainers for the
  no-active-owner check, which used to pass it over for lack of history. `triage` ranks a moved file by the history of
  its old name instead of as a new file. History read for a dirty tree follows an uncommitted `git mv` the same way,
  and history read up to the base of a change is read under the names the tree has now. Across this repository's own
  rename, `check` went from 84 code files (37 added, 31 deleted), 17,292 lines, a false new cycle and a false resolved
  one to 53 code files (6 added, 16 modified, 31 moved), 1,790 lines and no finding; `triage` had ranked the twelve
  deleted `repolife/*.py` paths first and now ranks the moved files by their history.
- A site: the landing page and the guide at https://tianyi-zhang-02.github.io/tessri/, built from the README and
  `docs/guide/` by `tools/build_site.py` with nothing installed (no framework, no webfont, no request to anyone
  else), and published by a workflow on every push to `main` that touches them.

## 0.1.0

repolife: `scan` (Markdown, JSON and a self-contained HTML report), `why`, `graph`, `impact` with edge provenance
and `--edges imports`, `triage`, `check` (Markdown, JSON and SARIF), `init` and `integration` with a receipt, a
bundled agent skill and a `meta` block on every JSON output. Never tagged; see the git history.
