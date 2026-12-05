"use strict";
const vscode = require("vscode");
const crypto = require("node:crypto");
const { processSnapshot, subtree, loadedModels } = require("./taskResources");

const { claudeResult, handoff, observe, reviewSnapshot } = require("./taskHandoff");
const fs = require("node:fs/promises");

class TaskMonitor {
  constructor(context, commandLine) {
    this.commandLine = commandLine;
    this.context = context;
    this.tasks = new Map();
    this.sequence = 0;
    this.selected = null;
    this.changed = new vscode.EventEmitter();
    this.onDidChangeTreeData = this.changed.event;
    this.generation = 0;
    this.runningSample = false;
    this.history = [];
    this.watch = [
      vscode.tasks.onDidStartTask(({ execution }) => this.track(execution)),
      vscode.tasks.onDidStartTaskProcess(({ execution, processId }) => {
        const task = this.track(execution);
        task.pid = processId;
        task.reported = Date.now();
        task.born = null;
        task.events.push({ at: task.reported, text: "Process started · PID " + processId });
        this.notify();
      }),
      vscode.tasks.onDidEndTaskProcess(({ execution, exitCode }) => {
        const task = this.tasks.get(execution);
        if (!task) return;
        task.processEnded = true;
        task.code = exitCode;
        task.events.push({ at: Date.now(), text: exitCode == null ? "Process exited" : "Process exited · code " + exitCode });
        this.notify();
      }),
      vscode.tasks.onDidEndTask(({ execution }) => {
        const task = this.tasks.get(execution);
        if (!task) return;
        task.end = Date.now();
        task.events.push({ at: task.end, text: "Task ended" });
        const ended = [...this.tasks].filter(([, item]) => item.end && item.id !== this.selected);
        for (const [key] of ended.slice(0, -30)) this.tasks.delete(key);
        this.notify();
      }),
    ];
    for (const execution of vscode.tasks.taskExecutions) this.track(execution, true);
  }
  track(execution, existing = false) {
    if (this.tasks.has(execution)) return this.tasks.get(execution);
    const now = Date.now(), task = execution.task;
    const item = { id: ++this.sequence, runId: crypto.randomUUID(), root: task.scope?.uri?.fsPath, name: task.name, folder: task.scope?.name || "", source: task.source,
      start: existing ? null : now, events: [{ at: now, text: existing ? "Already running when Keika connected" : "Task started" }] };
    this.tasks.set(execution, item);
    this.notify();
    return item;
  }
  entries() { return [...this.tasks.values()].reverse().sort((a, b) => Number(!!a.end) - Number(!!b.end)); }
  current() { return this.entries().find(t => t.id === this.selected); }
  state(t) { return !t.end ? "Running" : t.code == null ? "Ended" : t.code === 0 ? "Completed" : "Failed"; }
  getChildren() { return this.entries(); }
  getTreeItem(task) {
    const item = new vscode.TreeItem(task.name);
    item.id = String(task.id);
    item.description = [this.state(task), task.folder].filter(Boolean).join(" · ");
    item.iconPath = new vscode.ThemeIcon(!task.end ? "pulse" : task.code === 0 ? "check" : task.code == null ? "circle-outline" : "error");
    item.command = { command: "keika.taskMonitor", title: "Inspect task", arguments: [task.id] };
    return item;
  }
  notify() {
    this.changed.fire();
    if (this.selected == null && this.tasks.size) this.select(this.entries()[0].id);
    this.send();
  }
  select(id) {
    if (this.selected === id) return;
    this.selected = id;
    this.resources = null;
    this.history = [];
  }
  open(id) {
    if (typeof id === "number" && this.entries().some(t => t.id === id)) this.select(id);
    if (this.panel) { this.panel.reveal(); this.send(); this.pollSoon(); return; }
    const media = vscode.Uri.joinPath(this.context.extensionUri, "media");
    const panel = vscode.window.createWebviewPanel("keika.taskMonitor", "Keika · Task monitor", vscode.ViewColumn.Active, { enableScripts: true, localResourceRoots: [media] });
    this.panel = panel;
    panel.onDidDispose(() => { this.stopPolling(); this.panel = null; });
    panel.onDidChangeViewState(() => { if (panel.visible) this.pollSoon(); else this.stopPolling(); });
    panel.webview.onDidReceiveMessage(message => {
      if (["attach", "brief", "copy", "export", "agent", "tests", "finding"].includes(message?.type)) {
        const task = this.current();
        if (task?.id === message.id) this.action(task, message.type).catch(error => vscode.window.showErrorMessage("Keika: " + error.message));
        return;
      }
      if (message?.type === "select" && this.entries().some(t => t.id === message.id)) this.select(message.id);
      else if (message?.type !== "ready") return;
      this.send();
      this.pollSoon();
    });
    const asset = file => panel.webview.asWebviewUri(vscode.Uri.joinPath(media, file));
    const nonce = crypto.randomBytes(18).toString("base64");
    panel.webview.html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${panel.webview.cspSource}; script-src 'nonce-${nonce}'"><link rel="stylesheet" href="${asset("taskMonitor.css")}"><title>Task monitor</title></head><body><header><strong>keika<span>.</span></strong>Task monitor <small id="updated"></small></header><main><label for="tasks">Workspace task</label><select id="tasks"></select><section id="task"></section><section id="handoff" hidden><h2>Review &amp; handoff</h2><div id="evidence"></div><div id="operations"><button data-action="attach">Attach Git snapshot</button><button data-action="brief">Open attached brief</button><button data-action="finding">Read finding file at commit</button><button data-action="tests">Attach JUnit XML</button><button data-action="agent">Attach Claude result</button><button data-action="copy">Copy handoff</button><button data-action="export">Save Markdown</button></div></section><section id="models"></section><section id="processes"></section><section id="events"></section></main><script nonce="${nonce}" src="${asset("taskMonitor.js")}"></script></body></html>`;
  }
  async attachSnapshot(task, root, ref, base, reportFile) {
    const review = await reviewSnapshot(root, ref, base, this.commandLine(), reportFile);
    task.review = review;
    task.reviewRoot = root;
    this.send();
  }
  async action(task, type) {
    if (type === "copy") {
      await vscode.env.clipboard.writeText(handoff(task));
      vscode.window.showInformationMessage("Keika: task handoff copied.");
    } else if (type === "export") {
      const uri = await vscode.window.showSaveDialog({ filters: { Markdown: ["md"] }, saveLabel: "Save task handoff" });
      if (uri) await vscode.workspace.fs.writeFile(uri, Buffer.from(handoff(task)));
    } else if (type === "brief" && task.review) {
      const doc = await vscode.workspace.openTextDocument({ language: "markdown", content: task.review.markdown });
      await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside);
    } else if (type === "finding" && task.review) {
      const filename = task.review.findings.find(f => f.files.length)?.files[0];
      if (!filename) return;
      const { execFile } = require("node:child_process");
      const { promisify } = require("node:util");
      const result = await promisify(execFile)("git", ["show", task.review.head + ":" + filename], { cwd: task.reviewRoot, maxBuffer: 4 * 1024 * 1024 });
      const doc = await vscode.workspace.openTextDocument({ content: result.stdout });
      await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside);
    } else if (type === "tests" && task.review && !task.linking) {
      task.linking = true;
      try {
        const files = await vscode.window.showOpenDialog({ canSelectMany: false, filters: { "JUnit XML": ["xml"] }, openLabel: "Attach test report" });
        if (!files?.length) return;
        await this.attachSnapshot(task, task.reviewRoot, task.review.head, task.review.base, files[0].fsPath);
      } finally { task.linking = false; }
    } else if (type === "attach" && !task.linking) {
      task.linking = true;
      try {
        const root = task.root || (await vscode.window.showWorkspaceFolderPick())?.uri.fsPath;
        if (!root) return;
        const ref = await vscode.window.showInputBox({ title: "Attach a committed snapshot to " + task.name, value: "HEAD", prompt: "Review this commit or branch. Local edits are excluded." });
        if (!ref) return;
        const base = await vscode.window.showInputBox({ title: "Compare against", value: vscode.workspace.getConfiguration("keika").get("since") || ref + "^", prompt: "Choose a base commit or branch for the review." });
        if (!base) return;
        await vscode.window.withProgress({ location: vscode.ProgressLocation.Window, title: "Keika: reading committed snapshot" }, () => this.attachSnapshot(task, root, ref, base));
      } finally { task.linking = false; }
    } else if (type === "agent") {
      const selected = await vscode.window.showOpenDialog({ canSelectMany: false, filters: { "Claude Code result": ["json"] }, openLabel: "Attach to " + task.name });
      if (!selected?.length) return;
      const file = await fs.open(selected[0].fsPath, "r");
      let agent;
      try {
        const stat = await file.stat();
        if (!stat.isFile() || stat.size > 8 * 1024 * 1024) throw new Error("Choose a JSON result file smaller than 8 MiB.");
        agent = claudeResult(JSON.parse(await file.readFile("utf8")));
      } finally { await file.close(); }
      if (this.entries().some(t => t !== task && t.agent?.event === agent.event)) throw new Error("This result is already attached to another run.");
      task.agent = agent;
    }
    this.send();
  }
  stopPolling() {
    clearTimeout(this.timer);
    this.generation++;
    this.previous = null;
    this.resources = null;
    this.history = [];
    this.updated = null;
  }
  pollSoon() {
    clearTimeout(this.timer);
    if (!this.runningSample && this.panel?.visible) this.timer = setTimeout(() => this.sample(), 0);
  }
  async sample() {
    if (this.runningSample || !this.panel?.visible) return;
    this.runningSample = true;
    const generation = this.generation, active = this.entries().filter(t => t.pid && !t.processEnded && !t.end);
    const port = vscode.workspace.getConfiguration("keika").get("ollamaPort", 11434);
    try {
      const [proc, inventory] = await Promise.allSettled([active.length ? processSnapshot() : null, loadedModels(port)]);
      if (generation !== this.generation || !this.panel?.visible) return;
      this.models = { port, available: inventory.status === "fulfilled", items: inventory.value || [] };
      const current = proc.value;
      for (const task of active) {
        if (task.end || task.processEnded) continue;
        const sample = current ? subtree(current, this.previous, task.pid, task.born, task.reported) : null;
        observe(task, sample, Date.now());
        if (sample) task.born = sample.born;
        if (task.id === this.selected) {
          this.resources = sample;
          this.history.push(sample && { cpu: sample.cpu, bytes: sample.bytes });
          if (this.history.length > 45) this.history.shift();
        }
      }
      this.previous = current;
      this.updated = Date.now();
      this.send();
    } finally {
      this.runningSample = false;
      if (this.panel?.visible) this.timer = setTimeout(() => this.sample(), generation === this.generation ? 2000 : 0);
    }
  }
  send() {
    if (!this.panel?.visible) return;
    const task = this.current(), active = task && !task.end && !task.processEnded;
    this.panel.webview.postMessage({ tasks: this.entries().map(t => ({ id: t.id, name: t.name, folder: t.folder, state: this.state(t) })),
      task: task && { ...task, review: task.review && { head: task.review.head, findings: task.review.findings, hasReport: !!task.review.report }, state: this.state(task) }, resources: active ? this.resources : null,
      history: this.history, models: this.models, updated: this.updated });
  }
  dispose() {
    this.panel?.dispose();
    this.stopPolling();
    for (const d of this.watch) d.dispose();
    this.changed.dispose();
  }
}
module.exports = { TaskMonitor };
