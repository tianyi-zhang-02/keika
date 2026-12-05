// Workspace-host process counters and read-only Ollama discovery. No process arguments or environment are read.
"use strict";
const { execFile } = require("node:child_process");
const { promisify } = require("node:util");
const { performance } = require("node:perf_hooks");
const path = require("node:path");
const http = require("node:http");
const run = promisify(execFile);

function parsePs(text) {
  const rows = [];
  for (const line of text.split("\n")) {
    const match = /^\s*(\d+)\s+(\d+)\s+(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s+(\d+)\s+(\w+\s+\w+\s+\d+\s+[\d:]+\s+\d{4})\s+(.+?)\s*$/.exec(line);
    if (!match) continue;
    const [, pid, parent, days, hours, minutes, seconds, rss, birth, command] = match;
    rows.push({ pid: +pid, parent: +parent, born: Date.parse(birth), seconds: (+days || 0) * 86400 + (+hours || 0) * 3600 + +minutes * 60 + +seconds, bytes: +rss * 1024, name: path.posix.basename(command) });
  }
  return rows;
}

async function processSnapshot() {
  const options = { timeout: 5000, maxBuffer: 8 * 1024 * 1024, windowsHide: true };
  let rows;
  if (process.platform === "win32") {
    const command = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); $p=Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,CreationDate,KernelModeTime,UserModeTime,WorkingSetSize,Name; @($p | Where-Object { $_.CreationDate -and $null -ne $_.WorkingSetSize } | ForEach-Object { [pscustomobject]@{pid=$_.ProcessId;parent=$_.ParentProcessId;born=([DateTimeOffset]$_.CreationDate).ToUnixTimeMilliseconds();seconds=([double]$_.KernelModeTime+[double]$_.UserModeTime)/1e7;bytes=[double]$_.WorkingSetSize;name=$_.Name} }) | ConvertTo-Json -Compress";
    const result = await run("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", command], options);
    rows = [].concat(JSON.parse(result.stdout.replace(/^\uFEFF/, "")));
  } else {
    const result = await run("/bin/ps", ["-axww", "-o", "pid=,ppid=,time=,rss=,lstart=,comm="], { ...options, env: { ...process.env, LC_ALL: "C" } });
    rows = parsePs(result.stdout);
  }
  if (!rows.length) throw new Error("No process counters available");
  return { time: performance.now(), rows: new Map(rows.map(r => [r.pid, r])) };
}

function subtree(current, previous, pid, born, pidReportedAt) {
  const root = current.rows.get(pid);
  if (!root || !Number.isFinite(root.born) || root.born > pidReportedAt + 1000 || (born != null && born !== root.born)) return null;
  const children = new Map();
  for (const row of current.rows.values()) {
    if (!children.has(row.parent)) children.set(row.parent, []);
    children.get(row.parent).push(row);
  }
  const pending = [[root, 0]], seen = new Set(), rows = [];
  while (pending.length) {
    const [row, depth] = pending.pop();
    if (seen.has(row.pid)) continue;
    seen.add(row.pid);
    const last = previous?.rows.get(row.pid);
    const elapsed = previous ? current.time - previous.time : 0;
    const cpu = last?.born === row.born && elapsed > 0 && row.seconds >= last.seconds ? (row.seconds - last.seconds) * 100000 / elapsed : null;
    rows.push({ pid: row.pid, name: row.name, depth, cpu, bytes: row.bytes });
    for (const child of children.get(row.pid) || []) if (child.born >= row.born) pending.push([child, depth + 1]);
  }
  return { born: root.born, rows, cpu: rows.every(r => r.cpu !== null) ? rows.reduce((n, r) => n + r.cpu, 0) : null, bytes: rows.reduce((n, r) => n + r.bytes, 0) };
}

function loadedModels(port) {
  return new Promise((resolve, reject) => {
    const request = http.get({ hostname: "127.0.0.1", port, path: "/api/ps", agent: false }, response => {
      let body = "", size = 0;
      response.setEncoding("utf8");
      response.on("error", reject);
      response.on("data", chunk => {
        size += Buffer.byteLength(chunk);
        if (size > 512 * 1024) request.destroy(new Error("Model list is too large"));
        else body += chunk;
      });
      response.on("end", () => {
        try {
          if (response.statusCode !== 200) throw new Error("Model service did not return its inventory");
          const { models } = JSON.parse(body);
          if (!Array.isArray(models)) throw new Error("Invalid model inventory");
          const bytes = n => Number.isFinite(n) && n >= 0 ? n : null;
          resolve(models.map(m => {
            if (typeof m.name !== "string") throw new Error("Invalid model name");
            return { name: m.name, bytes: bytes(m.size), vram: bytes(m.size_vram) };
          }));
        } catch (error) { reject(error); }
      });
    });
    const timeout = setTimeout(() => request.destroy(new Error("Ollama timed out")), 1800);
    request.once("close", () => clearTimeout(timeout));
    request.once("error", reject);
  });
}
module.exports = { parsePs, processSnapshot, subtree, loadedModels };
