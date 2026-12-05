// Keika in the editor: a code lens over each code file, a hover over each definition, what the uncommitted work
// did to the structure as problems on the files concerned, a panel with one card per moment (this change, what
// landed, the system), the questions as commands and as tools for the chat agent, and, where keika-desk is installed
// beside Keika, its workstation (`keika app`, the page in the browser) a command away. Everything shown comes from
// one `keika mcp` child per workspace folder, the same server an agent would
// talk to, so the editor and the agent see the same numbers. The extension never edits code and never writes into
// the repository.

"use strict";

const vscode = require("vscode");
const path = require("path");
const { Client, ServerError } = require("./lib/client");
const { Panel } = require("./lib/panel");
const { TaskMonitor } = require("./lib/taskMonitor");
const { Apps } = require("./lib/app");
const facts = require("./lib/facts");
const problems = require("./lib/problems");
const { TOOLS } = require("./lib/tools");

const LANGUAGES = ["python", "javascript", "javascriptreact", "typescript", "typescriptreact"];
const VIEW = "keika.panel"; // the panel in the activity bar
const LANDED_DAYS = 30; // how far back the panel's and the command's `landed` look
const SCHEME = "keika"; // the pages a command opens: read-only documents the editor can preview as Markdown
const MEMO_MS = 60_000; // a file's facts are asked again after this, or at once after a save in its folder
const PROBLEMS_DELAY_MS = 1500; // how long after a save (or activation) the structure of the change is checked again
const SEVERITY = { block: "Error", warn: "Warning", info: "Information" }; // the check's words, the editor's levels
const INSTALL = "https://github.com/tianyi-zhang-02/keika#install";
const WORKSTATION_KEY = "keika.workstation"; // the context key: the configured command has `app`
const WORKSTATION_MISSING = "the workstation is the `keika app` command, which keika-desk adds when it is installed beside Keika; this Keika does not have it.";

function settings() {
  return vscode.workspace.getConfiguration("keika");
}

function commandLine() {
  const given = settings().get("command");
  return Array.isArray(given) && given.length && given.every((s) => typeof s === "string" && s) ? given : ["keika"];
}

function relative(uri) {
  return vscode.workspace.asRelativePath(uri, false);
}

/** The `since` argument of the change commands: the configured base, or nothing (the default branch). */
function sinceArgs() {
  const given = settings().get("since");
  return typeof given === "string" && given.trim() ? { since: given.trim() } : {};
}

/** One server per workspace folder, started on the first question and kept until the window closes. */
class Servers {
  constructor(output) {
    this.output = output;
    this.clients = new Map();
    this.warned = false;
    this.disposed = false;
  }

  for(folder) {
    if (this.disposed) throw new ServerError("the extension is shutting down", "EXIT"); // a late timer must not start a server nobody will stop
    const key = folder.uri.toString();
    let client = this.clients.get(key);
    if (!client) {
      client = new Client(commandLine(), folder.uri.fsPath, { log: (line) => this.output.appendLine(`${folder.name}: ${line}`) });
      this.clients.set(key, client);
    }
    return client;
  }

  async call(folder, name, args) {
    try {
      return await this.for(folder).call(name, args);
    } catch (err) {
      if (err instanceof ServerError && err.code === "ENOENT") this.warnMissing(err);
      else this.output.appendLine(`${folder.name}: ${name}: ${err.message}`);
      throw err;
    }
  }

  warnMissing(err) {
    if (this.warned) return;
    this.warned = true;
    vscode.window.showWarningMessage(`Keika: ${err.message}`, "Open settings", "How to install").then((choice) => {
      if (choice === "Open settings") vscode.commands.executeCommand("workbench.action.openSettings", "keika.command");
      else if (choice === "How to install") vscode.env.openExternal(vscode.Uri.parse(INSTALL));
    });
  }

  drop(folder) {
    const key = folder.uri.toString();
    const client = this.clients.get(key);
    if (client) client.dispose();
    this.clients.delete(key);
  }

  restart() {
    for (const client of this.clients.values()) client.dispose();
    this.clients.clear();
    this.warned = false;
  }

  dispose() {
    this.restart();
    this.disposed = true;
  }
}

/** `why` and `impact` of a file, asked together and kept briefly, so a lens and a hover share one pair of calls. */
class FileFacts {
  constructor(servers) {
    this.servers = servers;
    this.memo = new Map(); // key -> {at, promise, value}
  }

  static key(folder, rel) {
    return `${folder.uri.toString()}\n${rel}`;
  }

  /** The settled facts when they are in hand, null when the file is outside the analysed set, undefined while unknown. */
  peek(folder, rel) {
    const hit = this.memo.get(FileFacts.key(folder, rel));
    return hit && Date.now() - hit.at < MEMO_MS ? hit.value : undefined;
  }

  get(folder, rel) {
    const key = FileFacts.key(folder, rel);
    const hit = this.memo.get(key);
    if (hit && Date.now() - hit.at < MEMO_MS) return hit.promise;
    const entry = { at: Date.now(), value: undefined };
    entry.promise = this._fetch(folder, rel).then(
      (value) => {
        entry.value = value;
        return value;
      },
      (err) => {
        this.memo.delete(key);
        throw err;
      },
    );
    this.memo.set(key, entry);
    return entry.promise;
  }

  async _fetch(folder, rel) {
    const [why, impact] = await Promise.all([this.servers.call(folder, "keika_why", { path: rel }), this.servers.call(folder, "keika_impact", { target: rel })]);
    if (why.isError && impact.isError) return null;
    return { why: why.isError ? null : why.structuredContent, impact: impact.isError ? null : impact.structuredContent };
  }

  forget(folder) {
    const prefix = folder ? `${folder.uri.toString()}\n` : "";
    for (const key of [...this.memo.keys()]) if (key.startsWith(prefix)) this.memo.delete(key);
  }
}

/** What the uncommitted work did to the structure, as problems on the files concerned, and one status bar item. */
class Problems {
  constructor(servers, output) {
    this.servers = servers;
    this.output = output;
    this.collection = vscode.languages.createDiagnosticCollection("keika");
    this.status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
    this.status.name = "Keika";
    this.status.command = "keika.check";
    this.timers = new Map(); // folder key -> timeout
    this.running = new Map(); // folder key -> promise of the refresh under way
    this.shown = new Map(); // folder key -> {uris, items, since}
  }

  static key(folder) {
    return folder.uri.toString();
  }

  /** Check the folder again shortly; a second request in the meantime moves the moment, it does not double the work. */
  schedule(folder, delay = PROBLEMS_DELAY_MS) {
    const key = Problems.key(folder);
    clearTimeout(this.timers.get(key));
    this.timers.set(
      key,
      setTimeout(() => {
        this.timers.delete(key);
        this.refresh(folder).catch(() => {});
      }, delay),
    );
  }

  scheduleAll(delay) {
    for (const folder of vscode.workspace.workspaceFolders || []) this.schedule(folder, delay);
  }

  refresh(folder) {
    const key = Problems.key(folder);
    const under = this.running.get(key);
    if (under) return under.then(() => this.refresh(folder)); // a check is under way: ask again when it is done, on the newer tree
    const run = this._refresh(folder).finally(() => this.running.delete(key));
    this.running.set(key, run);
    return run;
  }

  async _refresh(folder) {
    if (!settings().get("problems")) {
      this.clear(folder);
      return;
    }
    let result;
    try {
      result = await this.servers.call(folder, "keika_check", sinceArgs());
    } catch (_) {
      this.clear(folder); // the server is not there; the warning was shown once
      return;
    }
    if (result.isError) {
      this.output.appendLine(`${folder.name}: problems: ${result.content.map((c) => c.text).join(" ")}`);
      this.clear(folder);
      return;
    }
    const check = result.structuredContent || {};
    const items = problems.problems(check);
    const byFile = new Map();
    for (const item of items) {
      if (!byFile.has(item.path)) byFile.set(item.path, []);
      byFile.get(item.path).push(item);
    }
    const previous = this.shown.get(Problems.key(folder));
    const uris = [];
    for (const [rel, list] of byFile) {
      const uri = vscode.Uri.file(path.join(folder.uri.fsPath, ...rel.split("/")));
      let text = "";
      try {
        text = (await vscode.workspace.openTextDocument(uri)).getText();
      } catch (_) {
        // a file the editor cannot open: the problems stay on its first line
      }
      const lines = text.split(/\r?\n/);
      const diagnostics = list.map((item) => {
        const line = problems.lineOf(text, item.needles);
        const range = new vscode.Range(line, 0, line, (lines[line] || "").length);
        const diagnostic = new vscode.Diagnostic(range, item.message, vscode.DiagnosticSeverity[SEVERITY[item.severity]]);
        diagnostic.source = "Keika";
        diagnostic.code = item.kind;
        return diagnostic;
      });
      this.collection.set(uri, diagnostics);
      uris.push(uri.toString());
    }
    for (const old of (previous && previous.uris) || []) if (!uris.includes(old)) this.collection.delete(vscode.Uri.parse(old));
    const since = check.change && typeof check.change.since === "string" && check.change.since ? check.change.since : null; // the base by the name it was asked for
    this.shown.set(Problems.key(folder), { uris, items, since });
    this.output.appendLine(`${folder.name}: problems: ${problems.summary(items)} in ${byFile.size} file${byFile.size === 1 ? "" : "s"}${since ? ` since ${since}` : ""}`);
    this.updateStatus();
  }

  clear(folder) {
    const previous = this.shown.get(Problems.key(folder));
    for (const old of (previous && previous.uris) || []) this.collection.delete(vscode.Uri.parse(old));
    this.shown.delete(Problems.key(folder));
    this.updateStatus();
  }

  updateStatus() {
    const all = [...this.shown.values()];
    if (!all.length) {
      this.status.hide();
      return;
    }
    const items = all.flatMap((s) => s.items);
    const bases = [...new Set(all.map((s) => s.since).filter(Boolean))];
    this.status.text = `Keika: ${problems.summary(items)}`;
    this.status.tooltip = `What the uncommitted work did to the structure${bases.length ? `, since ${bases.join(", ")}` : ""}: ${problems.summary(items)}. Click for the page.`;
    this.status.show();
  }

  dispose() {
    for (const timer of this.timers.values()) clearTimeout(timer);
    this.timers.clear();
    this.collection.dispose();
    this.status.dispose();
  }
}

/** The pages commands open: text kept in memory under `keika:` URIs, replaced in place when asked again. */
class Pages {
  constructor() {
    this.texts = new Map();
    this.emitter = new vscode.EventEmitter();
    this.onDidChange = this.emitter.event;
  }

  put(name, text) {
    const uri = vscode.Uri.from({ scheme: SCHEME, path: `/${name}` });
    this.texts.set(uri.toString(), text);
    this.emitter.fire(uri);
    return uri;
  }

  provideTextDocumentContent(uri) {
    return this.texts.get(uri.toString()) || "";
  }
}

const DEFINITION_KINDS = () => new Set([vscode.SymbolKind.Class, vscode.SymbolKind.Method, vscode.SymbolKind.Constructor, vscode.SymbolKind.Enum, vscode.SymbolKind.Interface, vscode.SymbolKind.Function, vscode.SymbolKind.Struct]);

/** The definition whose name is under the position, from the language's own symbol provider; null elsewhere. */
function definitionAt(symbols, document, position) {
  const word = document.getWordRangeAtPosition(position);
  if (!word || !symbols) return null;
  const name = document.getText(word);
  const kinds = DEFINITION_KINDS();
  let found = null;
  const visit = (list) => {
    for (const s of list || []) {
      const range = s.selectionRange || (s.location && s.location.range);
      if (!range || !range.contains(position)) {
        if (s.range && s.range.contains(position)) visit(s.children);
        continue;
      }
      if (kinds.has(s.kind) && (s.name === name || s.name.endsWith(`.${name}`))) found = { name, range: word };
      visit(s.children);
    }
  };
  visit(symbols);
  return found;
}

function commandUri(command, uri) {
  return `command:${command}?${encodeURIComponent(JSON.stringify([uri.toString()]))}`;
}

class HoverProvider {
  constructor(fileFacts) {
    this.fileFacts = fileFacts;
  }

  async provideHover(document, position, token) {
    if (!settings().get("hover") || document.uri.scheme !== "file") return undefined;
    const folder = vscode.workspace.getWorkspaceFolder(document.uri);
    if (!folder) return undefined;
    const symbols = await vscode.commands.executeCommand("vscode.executeDocumentSymbolProvider", document.uri);
    const definition = definitionAt(symbols, document, position);
    if (!definition || token.isCancellationRequested) return undefined;
    let found;
    try {
      found = await this.fileFacts.get(folder, relative(document.uri));
    } catch (_) {
      return undefined; // the server is not there; the warning was shown once
    }
    if (!found || token.isCancellationRequested) return undefined;
    const item = facts.definitionFor(found.why, definition.name, position.line + 1);
    const text = facts.hover(definition.name, relative(document.uri), found.why, found.impact, { why: commandUri("keika.why", document.uri), impact: commandUri("keika.impact", document.uri) }, item);
    if (!text) return undefined;
    const markdown = new vscode.MarkdownString(text);
    markdown.isTrusted = { enabledCommands: ["keika.why", "keika.impact"] };
    return new vscode.Hover(markdown, definition.range);
  }
}

class LensProvider {
  constructor(fileFacts) {
    this.fileFacts = fileFacts;
    this.emitter = new vscode.EventEmitter();
    this.onDidChangeCodeLenses = this.emitter.event;
  }

  provideCodeLenses(document) {
    if (!settings().get("codeLens") || document.uri.scheme !== "file") return [];
    const folder = vscode.workspace.getWorkspaceFolder(document.uri);
    if (!folder) return [];
    const rel = relative(document.uri);
    const known = this.fileFacts.peek(folder, rel);
    if (known === undefined) {
      this.fileFacts.get(folder, rel).then(
        () => this.emitter.fire(),
        () => {},
      );
      return [];
    }
    const title = known ? facts.lens(known.why, known.impact) : null;
    if (!title) return [];
    return [new vscode.CodeLens(new vscode.Range(0, 0, 0, 0), { title, tooltip: "Open the evidence behind this line", command: "keika.why", arguments: [document.uri] })];
  }

  refresh() {
    this.emitter.fire();
  }
}

/** The file a command is about: the explorer's URI, a hover link's string, or the active editor. */
function target(arg) {
  const uri = arg instanceof vscode.Uri ? arg : typeof arg === "string" ? vscode.Uri.parse(arg) : vscode.window.activeTextEditor ? vscode.window.activeTextEditor.document.uri : null;
  if (!uri || uri.scheme !== "file") {
    vscode.window.showInformationMessage("Keika: open a file of the repository first.");
    return null;
  }
  const folder = vscode.workspace.getWorkspaceFolder(uri);
  if (!folder) {
    vscode.window.showInformationMessage("Keika: the file is outside the workspace folders.");
    return null;
  }
  return { folder, uri, rel: relative(uri) };
}

/** The folder the panel shows: the active editor's when it is in the workspace, else the window's first. */
function panelFolder() {
  const folders = vscode.workspace.workspaceFolders || [];
  const active = vscode.window.activeTextEditor && vscode.workspace.getWorkspaceFolder(vscode.window.activeTextEditor.document.uri);
  return active || folders[0] || null;
}

/** The workspace folder a chat tool call is about. */
function folderFor(rootName) {
  const folders = vscode.workspace.workspaceFolders || [];
  if (rootName) {
    const match = folders.find((f) => f.name === rootName || f.uri.fsPath === rootName);
    if (!match) throw new Error(`\`${rootName}\` is not a workspace folder; the folders are ${folders.map((f) => f.name).join(", ") || "none"}`);
    return match;
  }
  if (folders.length === 1) return folders[0];
  const active = vscode.window.activeTextEditor && vscode.workspace.getWorkspaceFolder(vscode.window.activeTextEditor.document.uri);
  if (active) return active;
  if (!folders.length) throw new Error("no workspace folder is open");
  throw new Error(`\`root\` is required: the window has ${folders.length} folders: ${folders.map((f) => f.name).join(", ")}`);
}

function activate(context) {
  const output = vscode.window.createOutputChannel("Keika", { log: true });
  const servers = new Servers(output);
  const fileFacts = new FileFacts(servers);
  const pages = new Pages();
  const hover = new HoverProvider(fileFacts);
  const lenses = new LensProvider(fileFacts);
  const structure = new Problems(servers, output);
  const selector = LANGUAGES.map((language) => ({ language, scheme: "file" }));
  const monitor = new TaskMonitor(context, commandLine);
  const apps = new Apps(output, commandLine);

  /** The workstation of a folder in the browser: `keika app` started for it when it is not running yet. */
  async function openWorkstation(folder) {
    if (!(await apps.available())) {
      vscode.window.showInformationMessage(`Keika: ${WORKSTATION_MISSING}`);
      return;
    }
    try {
      await apps.open(folder);
    } catch (err) {
      vscode.window.showErrorMessage(`Keika: ${err.message}`);
    }
  }

  /** Ask the command whether it has the workstation, and show or hide the menu entry and the panel's link. */
  function findWorkstation() {
    return apps.available().then((there) => {
      vscode.commands.executeCommand("setContext", WORKSTATION_KEY, there);
      panel.setWorkstation(there);
      return there;
    });
  }

  const panel = new Panel(servers, {
    folder: panelFolder,
    several: () => (vscode.workspace.workspaceFolders || []).length > 1,
    sinceArgs,
    open: (folder, kind) => openMoment(folder, kind),
    app: openWorkstation,
    log: (line) => output.appendLine(line),
  });

  async function page(folder, name, args, title, ext) {
    let result;
    try {
      result = await vscode.window.withProgress({ location: vscode.ProgressLocation.Window, title: `Keika: ${title}` }, () => servers.call(folder, name, args));
    } catch (err) {
      if (!(err instanceof ServerError && err.code === "ENOENT")) vscode.window.showErrorMessage(`Keika: ${err.message}`);
      return;
    }
    const text = result.content.map((c) => c.text).join("\n");
    const uri = pages.put(`${folder.name}/${title}.${result.isError ? "txt" : ext}`, result.isError ? `Keika could not answer: ${text}` : text);
    const document = await vscode.workspace.openTextDocument(uri);
    if (ext === "md" && !result.isError) {
      try {
        await vscode.commands.executeCommand("markdown.showPreviewToSide", uri);
        return;
      } catch (_) {
        // no Markdown preview: the text is still worth reading
      }
    }
    await vscode.window.showTextDocument(document, { preview: true, viewColumn: vscode.ViewColumn.Beside, preserveFocus: true });
  }

  /** The folder a page of the repository is about: the active editor's, else the only one; a message otherwise. */
  function folderForCommand() {
    try {
      return folderFor(undefined);
    } catch (err) {
      vscode.window.showInformationMessage(`Keika: ${err.message}.`);
      return null;
    }
  }

  /** The page of one moment, as the panel and the commands open it. */
  function openMoment(folder, kind) {
    if (kind === "landed") return page(folder, "keika_landed", { days: LANDED_DAYS }, "landed", "md");
    if (kind === "scan") return page(folder, "keika_scan", {}, "scan", "md");
    return page(folder, "keika_brief", sinceArgs(), "brief", "md");
  }

  const commands = {
    "keika.why": async (arg) => {
      const t = target(arg);
      if (t) await page(t.folder, "keika_why", { path: t.rel }, `why/${t.rel}`, "txt");
    },
    "keika.impact": async (arg) => {
      const t = target(arg);
      if (t) await page(t.folder, "keika_impact", { target: t.rel }, `impact/${t.rel}`, "md");
    },
    "keika.triage": async (arg) => {
      const t = target(arg);
      if (t) await page(t.folder, "keika_triage", sinceArgs(), "triage", "md");
    },
    "keika.check": async (arg) => {
      const t = target(arg);
      if (t) await page(t.folder, "keika_check", sinceArgs(), "check", "md");
    },
    "keika.brief": async (arg) => {
      const t = target(arg);
      if (t) await page(t.folder, "keika_brief", sinceArgs(), "brief", "md");
    },
    "keika.landed": async () => {
      const folder = folderForCommand();
      if (folder) await openMoment(folder, "landed");
    },
    "keika.scan": async () => {
      const folder = folderForCommand();
      if (folder) await openMoment(folder, "scan");
    },
    "keika.app": async () => {
      const folder = folderForCommand();
      if (folder) await openWorkstation(folder);
    },
    "keika.panel.refresh": () => panel.refresh().catch(() => {}),
    "keika.restart": () => {
      servers.restart();
      apps.restart();
      fileFacts.forget(null);
      lenses.refresh();
      structure.scheduleAll(0);
      panel.forget();
      findWorkstation();
    },
    "keika.taskMonitor": (id) => monitor.open(id),
    "keika.showLog": () => output.show(true),
  };

  context.subscriptions.push(
    output,
    servers,
    structure,
    panel,
    apps,
    monitor,
    vscode.window.registerTreeDataProvider("keika.tasks", monitor),
    vscode.window.registerWebviewViewProvider(VIEW, panel),
    vscode.workspace.registerTextDocumentContentProvider(SCHEME, pages),
    vscode.languages.registerHoverProvider(selector, hover),
    vscode.languages.registerCodeLensProvider(selector, lenses),
    ...Object.entries(commands).map(([id, run]) => vscode.commands.registerCommand(id, run)),
    vscode.workspace.onDidSaveTextDocument((document) => {
      const folder = vscode.workspace.getWorkspaceFolder(document.uri) || null;
      fileFacts.forget(folder);
      lenses.refresh();
      if (folder && document.uri.scheme === "file") {
        structure.schedule(folder);
        if (panel.folder && panel.folder.uri.toString() === folder.uri.toString()) panel.schedule();
      }
    }),
    vscode.workspace.onDidChangeWorkspaceFolders((event) => {
      for (const folder of event.removed) {
        servers.drop(folder);
        apps.stop(folder);
        fileFacts.forget(folder);
        structure.clear(folder);
        if (panel.folder && panel.folder.uri.toString() === folder.uri.toString()) panel.forget();
      }
      for (const folder of event.added) structure.schedule(folder);
    }),
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (event.affectsConfiguration("keika.command")) commands["keika.restart"]();
      else if (event.affectsConfiguration("keika")) {
        lenses.refresh();
        if (event.affectsConfiguration("keika.since") || event.affectsConfiguration("keika.problems")) structure.scheduleAll(0);
        if (event.affectsConfiguration("keika.since")) panel.forget();
      }
    }),
  );
  structure.scheduleAll();
  findWorkstation();

  if (vscode.lm && typeof vscode.lm.registerTool === "function") {
    for (const tool of TOOLS) {
      context.subscriptions.push(
        vscode.lm.registerTool(tool.name, {
          prepareInvocation(options) {
            return { invocationMessage: tool.invocation(options.input || {}) };
          },
          async invoke(options) {
            const input = { ...(options.input || {}) };
            const rootName = input.root;
            delete input.root;
            let text;
            try {
              const result = await servers.call(folderFor(rootName), tool.name, input);
              text = result.content.map((c) => c.text).join("\n");
              if (result.isError) text = `Keika could not answer: ${text}`;
            } catch (err) {
              text = `Keika could not answer: ${err.message}`;
            }
            return new vscode.LanguageModelToolResult([new vscode.LanguageModelTextPart(text)]);
          },
        }),
      );
    }
  }

  return { servers, apps, monitor, findWorkstation, fileFacts, pages, hover, lenses, structure, panel, commands, folderFor, definitionAt }; // for the tests
}

function deactivate() {}

module.exports = { activate, deactivate, definitionAt, folderFor, LANGUAGES, SCHEME, VIEW, LANDED_DAYS };
