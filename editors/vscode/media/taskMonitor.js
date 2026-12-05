"use strict";
const host = acquireVsCodeApi();
const find = id => document.getElementById(id);
const text = (tag, value, cls) => {
  const el = document.createElement(tag);
  el.textContent = value;
  if (cls) el.className = cls;
  return el;
};
const bytes = n => n == null ? "—" : n < 1024 ** 2 ? Math.round(n / 1024) + " KiB" : n < 1024 ** 3 ? (n / 1024 ** 2).toFixed(1) + " MiB" : (n / 1024 ** 3).toFixed(2) + " GiB";
const percent = n => n == null ? "—" : n.toFixed(1) + "%";
const clock = stamp => new Date(stamp).toLocaleTimeString();
function trend(values, label) {
  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-label", label);
  canvas.width = 240; canvas.height = 52;
  const ctx = canvas.getContext("2d");
  const numbers = values.filter(Number.isFinite);
  if (numbers.length < 2) return canvas;
  const max = Math.max(...numbers, 1);
  ctx.strokeStyle = getComputedStyle(document.body).getPropertyValue("--vscode-charts-green").trim() || "#56a57c";
  ctx.lineWidth = 3;
  ctx.beginPath();
  let gap = true;
  values.forEach((n, i) => {
    if (!Number.isFinite(n)) { gap = true; return; }
    const x = canvas.width - 2 - (values.length - i - 1) * 5, y = 49 - n / max * 45;
    if (gap) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    gap = false;
  });
  ctx.stroke();
  return canvas;
}
function metric(title, value, series) {
  const card = text("div", "", "metric");
  card.append(text("small", title), text("strong", value), trend(series, title + " trend"));
  return card;
}
function showModels(data) {
  const section = find("models");
  section.replaceChildren(text("h2", "Local models"), text("small", "Shared service · Ollama"));
  if (!data) { section.append(text("p", "Checking the workspace host…")); return; }
  section.append(text("code", "127.0.0.1:" + data.port));
  if (!data.available || !data.items.length) {
    section.append(text("p", data.available ? "Connected · no models loaded" : "Model inventory unavailable"));
  }
  for (const model of data.items) {
    const row = text("div", "", "model");
    row.append(text("strong", model.name), text("small", "Loaded size " + bytes(model.bytes) + " · VRAM " + bytes(model.vram)));
    section.append(row);
  }
}
function showTask(task, resources, history) {
  const section = find("task"), processes = find("processes"), events = find("events");
  section.replaceChildren(); processes.replaceChildren(); events.replaceChildren();
  processes.hidden = events.hidden = !task;
  find("handoff").hidden = !task;
  find("models").hidden = !!task?.end;
  if (!task) {
    section.append(text("h1", "No tasks yet"), text("p", "Start a task with Tasks: Run Task in this VS Code window."));
    return;
  }
  const title = text("div", "", "title");
  title.append(text("h1", task.name), text("span", task.state, "state"));
  const meta = [task.folder, task.source, task.pid && "PID " + task.pid].filter(Boolean);
  if (task.start) meta.push(Math.max(0, Math.floor(((task.end || Date.now()) - task.start) / 1000)) + " s elapsed");
  section.append(title, text("p", meta.join("  ·  "), "meta"));
  const cards = text("div", "", "metrics");
  if (task.end) {
    const s = task.samples;
    cards.append(metric("Exit code", task.code ?? "Unknown", []), metric("Peak sampled RSS", bytes(s?.peak), []));
    if (s) section.append(text("small", s.count + " process samples · " + clock(s.first) + " – " + clock(s.last)));
    processes.hidden = true;
  } else cards.append(metric("Task CPU", percent(resources?.cpu), history.map(x => x?.cpu)), metric("Process RSS", bytes(resources?.bytes), history.map(x => x?.bytes)));
  section.append(cards);
  const review = task.review, a = task.agent;
  const evidence = find("evidence");
  evidence.replaceChildren(text("p", review ? "Attached commit " + review.head.slice(0, 12) + " · " + review.findings.length + " findings. Tested revision unknown." : "Choose a committed change to review alongside this run."));
  for (const f of (review?.findings || []).slice(0, 3)) evidence.append(text("p", f.severity + " · " + f.title + " · " + f.files.join(", ")));
  if (a) evidence.append(text("p", "Claude Code · " + (a.input ?? "unknown") + " input / " + (a.output ?? "unknown") + " output tokens · reported USD " + (a.cost ?? "unknown") + " · host permission denials " + (a.denials ?? "unknown")));
  if (review?.hasReport) evidence.append(text("p", "JUnit results attached · see recorded checks in the brief."));
  document.querySelector('[data-action="brief"]').hidden = !review;
  document.querySelector('[data-action="tests"]').hidden = !review;
  document.querySelector('[data-action="finding"]').hidden = !review?.findings.some(f => f.files.length);
  processes.append(text("h2", "Processes"));
  if (resources) {
    const table = document.createElement("table");
    const row = table.createTHead().insertRow();
    for (const name of ["Process", "PID", "CPU", "RSS"]) row.append(text("th", name));
    const body = table.createTBody();
    for (const p of resources.rows) {
      const r = body.insertRow();
      for (const v of [(p.depth ? "└ " : "") + p.name, p.pid, percent(p.cpu), bytes(p.bytes)]) r.append(text("td", v));
    }
    processes.append(table, text("small", "CPU per core · RSS summed across attached processes; shared pages can be counted twice."));
  } else {
    processes.append(text("p", task.end || task.processEnded ? "Task process is no longer running." : task.pid ? "Waiting for readable process counters." : "VS Code has not supplied a process ID for this execution."));
  }
  events.append(text("h2", "Activity"));
  for (const event of [...task.events].reverse()) {
    const row = text("div", "", "event"); row.append(text("time", clock(event.at)), text("span", event.text)); events.append(row);
  }
}
const picker = find("tasks");
let optionsKey;
picker.onchange = () => host.postMessage({ type: "select", id: Number(picker.value) });
window.addEventListener("message", ({ data }) => {
  const key = JSON.stringify(data.tasks);
  if (key !== optionsKey) {
    optionsKey = key;
    picker.replaceChildren(...data.tasks.map(t => new Option([t.name, t.folder, t.state].filter(Boolean).join(" · "), String(t.id))));
    if (!data.tasks.length) picker.add(new Option("No workspace tasks"));
    picker.disabled = !data.tasks.length;
  }
  if (data.task) picker.value = String(data.task.id);
  find("updated").textContent = data.updated ? "Sampled " + clock(data.updated) : "Reading…";
  showTask(data.task, data.resources, data.history);
  showModels(data.models);
});
host.postMessage({ type: "ready" });

find("operations").addEventListener("click", e => {
  if (e.target.dataset.action) host.postMessage({ type: e.target.dataset.action, id: Number(picker.value) });
});
