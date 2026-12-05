"use strict";
const vscode = require("vscode");
const crypto = require("node:crypto");
const { processSnapshot, subtree, loadedModels } = require("./taskResources");

class TaskMonitor {
  constructor(context) {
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
    const item = { id: ++this.sequence, name: task.name, folder: task.scope?.name || "", source: task.source,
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
      if (message?.type === "select" && this.entries().some(t => t.id === message.id)) this.select(message.id);
      else if (message?.type !== "ready") return;
      this.send();
      this.pollSoon();
    });
    const asset = file => panel.webview.asWebviewUri(vscode.Uri.joinPath(media, file));
    const nonce = crypto.randomBytes(18).toString("base64");
    panel.webview.html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${panel.webview.cspSource}; script-src 'nonce-${nonce}'"><link rel="stylesheet" href="${asset("taskMonitor.css")}"><title>Task monitor</title></head><body><header><strong>keika<span>.</span></strong>Task monitor <small id="updated"></small></header><main><label for="tasks">Workspace task</label><select id="tasks"></select><section id="task"></section><section id="models"></section><section id="processes"></section><section id="events"></section></main><script nonce="${nonce}" src="${asset("taskMonitor.js")}"></script></body></html>`;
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
    const generation = this.generation, task = this.current();
    const port = vscode.workspace.getConfiguration("keika").get("ollamaPort", 11434);
    const measure = task?.pid && !task.processEnded && !task.end;
    try {
      const [proc, inventory] = await Promise.allSettled([measure ? processSnapshot() : null, loadedModels(port)]);
      if (generation !== this.generation || !this.panel?.visible) return;
      this.models = { port, available: inventory.status === "fulfilled", items: inventory.value || [] };
      const same = task && this.selected === task.id && !task.end && !task.processEnded;
      const current = proc.value;
      if (same && measure) {
        this.resources = current ? subtree(current, this.previous, task.pid, task.born, task.reported) : null;
        if (this.resources) task.born = this.resources.born;
        this.history.push(this.resources && { cpu: this.resources.cpu, bytes: this.resources.bytes });
        if (this.history.length > 45) this.history.shift();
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
      task: task && { ...task, state: this.state(task) }, resources: active ? this.resources : null,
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
