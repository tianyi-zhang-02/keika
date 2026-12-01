// The Keika panel in the activity bar: three cards, one per moment (this change, what landed, the system), from
// the same server the lens and the hover ask. It asks when it is first shown, when it comes back into view, after
// a save in the folder and on request; a card whose question is under way says so; a card the server could not
// answer says why. "Open the page" opens the moment's page as the commands do; "Hand to the agent" copies the card
// as a prompt; "Workstation", shown where the command has `app` (keika-desk installed), opens the folder's page in the
// browser. The panel reads the repository and writes nothing into it.

"use strict";

const crypto = require("crypto");
const vscode = require("vscode");
const cards = require("./cards");

const SAVE_DELAY_MS = 1500; // how long after a save the cards are asked again, like the problems

const ASK = {
  brief: (since) => ["keika_brief", since],
  landed: () => ["keika_landed", { days: 30 }],
  scan: () => ["keika_scan", {}],
};

class Panel {
  /**
   * @param {{call(folder, name, args): Promise<object>}} servers
   * @param {{folder(): object | null, several(): boolean, sinceArgs(): object, open(folder, page): Promise<void>, app(folder): Promise<void>, log(line: string): void}} host
   */
  constructor(servers, host) {
    this.servers = servers;
    this.host = host;
    this.view = null;
    this.folder = null;
    this.results = {}; // page -> {json, at} | {error, at}
    this.asking = null; // the refresh under way
    this.timer = null;
    this.workstation = false; // whether the header links to the workstation
  }

  setWorkstation(there) {
    if (this.workstation === Boolean(there)) return;
    this.workstation = Boolean(there);
    this.render();
  }

  resolveWebviewView(view) {
    this.view = view;
    view.webview.options = { enableScripts: true };
    view.webview.onDidReceiveMessage((message) => this.onMessage(message));
    view.onDidChangeVisibility(() => {
      if (view.visible) this.refresh().catch(() => {});
    });
    view.onDidDispose(() => {
      if (this.view === view) this.view = null;
    });
    this.render();
    this.refresh().catch(() => {});
  }

  /** Ask the three questions of the folder in view; a second request while one is under way waits for it and asks again. */
  refresh() {
    if (this.asking) return this.asking.then(() => this.refresh());
    const run = this._refresh().finally(() => {
      this.asking = null;
    });
    this.asking = run;
    return run;
  }

  async _refresh() {
    const folder = this.host.folder();
    if (!folder) {
      this.folder = null;
      this.results = {};
      this.render();
      return;
    }
    if (!this.folder || this.folder.uri.toString() !== folder.uri.toString()) this.results = {}; // another folder: nothing of the old one is shown
    this.folder = folder;
    const loading = {};
    this.render(loading); // every card asking
    const settled = await Promise.all(
      cards.PAGES.map(async (page) => {
        const [name, args] = ASK[page](this.host.sinceArgs());
        const at = Date.now();
        try {
          const result = await this.servers.call(folder, name, args);
          if (result.isError) return [page, { error: result.content.map((c) => c.text).join(" "), at }];
          return [page, { json: result.structuredContent || {}, at }];
        } catch (err) {
          return [page, { error: err.message, at }];
        }
      }),
    );
    if (this.folder !== folder) return; // the folder changed meanwhile; its own refresh renders
    this.results = Object.fromEntries(settled);
    this.render();
    const line = settled.map(([page, got]) => `${page}: ${got.error ? `could not answer (${got.error})` : "answered"}`).join(", ");
    this.host.log(`${folder.name}: panel: ${line}`);
  }

  /** Ask again shortly; a second request in the meantime moves the moment. */
  schedule(delay = SAVE_DELAY_MS) {
    if (!this.view || !this.view.visible) return; // a hidden panel asks when it is shown again
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      this.timer = null;
      this.refresh().catch(() => {});
    }, delay);
  }

  forget() {
    this.results = {};
    this.schedule(0);
  }

  render(results = this.results) {
    if (!this.view) return;
    const now = Date.now();
    this.view.webview.html = cards.render({
      folder: this.folder ? this.folder.name : null,
      several: this.host.several(),
      workstation: this.workstation,
      cards: this.folder ? cards.cards(results, now) : [],
      nonce: crypto.randomBytes(16).toString("base64"),
    });
  }

  async onMessage(message) {
    if (!message || typeof message !== "object") return;
    if (message.act === "refresh") {
      await this.refresh();
    } else if (message.act === "open" && cards.PAGES.includes(message.page) && this.folder) {
      await this.host.open(this.folder, message.page);
    } else if (message.act === "app" && this.folder) {
      await this.host.app(this.folder);
    } else if (message.act === "copy" && typeof message.text === "string" && message.text) {
      await vscode.env.clipboard.writeText(message.text);
      vscode.window.setStatusBarMessage("Keika: copied as a prompt", 2500);
    }
  }

  dispose() {
    clearTimeout(this.timer);
    this.timer = null;
    this.view = null;
  }
}

module.exports = { Panel, SAVE_DELAY_MS };
