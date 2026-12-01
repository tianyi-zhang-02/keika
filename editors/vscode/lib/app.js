// The workstation from the editor: `keika app --repo <folder> --port 0 --no-open`, started once per workspace
// folder on the first request and kept until the window closes or the server is restarted. The first line the app
// writes on standard error names its address; the browser is opened on it. `app` is a command keika-desk adds to
// Keika, so the configured command is asked once whether it has it (`app --help`). The app reads the repository and
// writes nothing into it.

"use strict";

const { spawn } = require("child_process");
const vscode = require("vscode");

const ADDRESS = /\bhttps?:\/\/127\.0\.0\.1:\d+\//; // what `keika app` prints first
const START_MS = 30000; // how long the address may take to appear

class Apps {
  /**
   * @param {{appendLine(line: string): void}} output
   * @param {() => string[]} commandLine the configured command, read when a child starts
   */
  constructor(output, commandLine) {
    this.output = output;
    this.commandLine = commandLine;
    this.children = new Map(); // folder key -> {child, url: Promise<string>}
    this.probe = null; // whether the command has `app`, asked once until `restart`
  }

  /** Whether the configured Keika has the `app` command: `<command> app --help` exits 0. Asked once. */
  available() {
    if (!this.probe) {
      this.probe = new Promise((resolve) => {
        const [exe, ...lead] = this.commandLine();
        let child;
        try {
          child = spawn(exe, [...lead, "app", "--help"], { stdio: "ignore", windowsHide: true });
        } catch (_) {
          resolve(false);
          return;
        }
        child.on("error", () => resolve(false));
        child.on("exit", (code) => resolve(code === 0));
      });
    }
    return this.probe;
  }

  /** The address of the folder's workstation, starting the app when it is not running. */
  url(folder) {
    const key = folder.uri.toString();
    const running = this.children.get(key);
    if (running) return running.url;
    const entry = { child: null, url: null };
    entry.url = new Promise((resolve, reject) => {
      const [exe, ...lead] = this.commandLine();
      let settled = false;
      let text = "";
      let timer = null;
      const finish = (err, url) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (err) {
          if (this.children.get(key) === entry) this.children.delete(key);
          reject(err);
        } else resolve(url);
      };
      let child;
      try {
        child = spawn(exe, [...lead, "app", "--repo", folder.uri.fsPath, "--port", "0", "--no-open"], { cwd: folder.uri.fsPath, stdio: ["ignore", "ignore", "pipe"], windowsHide: true });
      } catch (err) {
        finish(err);
        return;
      }
      entry.child = child;
      timer = setTimeout(() => finish(new Error(`\`${exe} app\` did not name its address within ${START_MS / 1000} s`)), START_MS);
      child.stderr.setEncoding("utf8");
      child.stderr.on("data", (chunk) => {
        text += chunk;
        for (const line of chunk.split(/\r?\n/).filter(Boolean)) this.output.appendLine(`${folder.name}: [app] ${line}`);
        const found = ADDRESS.exec(text);
        if (found) finish(null, found[0]);
      });
      child.on("error", (err) => finish(err.code === "ENOENT" ? new Error(`\`${exe}\` was not found: install Keika, or set keika.command to the command that runs it`) : err));
      child.on("exit", (code, signal) => {
        if (this.children.get(key) === entry) this.children.delete(key); // gone: the next request starts it again
        finish(new Error(`\`${exe} app\` stopped (${signal || code})${text.trim() ? `: ${text.trim().split(/\r?\n/).pop()}` : ""}`));
      });
    });
    this.children.set(key, entry);
    return entry.url;
  }

  /** Open the browser on the folder's workstation, starting the app when needed; the address. */
  async open(folder) {
    const url = await this.url(folder);
    await vscode.env.openExternal(vscode.Uri.parse(url));
    return url;
  }

  stop(folder) {
    const key = folder.uri.toString();
    const entry = this.children.get(key);
    this.children.delete(key);
    if (entry && entry.child) entry.child.kill();
  }

  restart() {
    for (const entry of this.children.values()) if (entry.child) entry.child.kill();
    this.children.clear();
    this.probe = null; // the command may have changed
  }

  dispose() {
    this.restart();
  }
}

module.exports = { Apps, ADDRESS, START_MS };
