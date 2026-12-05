"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const http = require("node:http");
const { parsePs, subtree, loadedModels } = require("../lib/taskResources");
const line = (pid, parent, cpu, name) => pid + " " + parent + " " + cpu + " 100 Fri Dec  4 13:00:00 2026 " + name;
const snapshot = (time, lines) => ({ time, rows: new Map(parsePs(lines.join("\n")).map(x => [x.pid, x])) });

test("sample descendants and CPU deltas, excluding unrelated PIDs and rejecting a recycled root", () => {
  const old = snapshot(1000, [line(4, 1, "0:00.10", "/bin/sh"), line(5, 4, "00:00:02", "/path with spaces/node")]);
  const now = snapshot(3000, [line(4, 1, "0:00.30", "/bin/sh"), line(5, 4, "00:00:03", "/path with spaces/node"), line(6, 1, "1-02:00:00", "service")]);
  const born = now.rows.get(4).born;
  const s = subtree(now, old, 4, born, born);
  assert.deepEqual(s.rows.map(x => x.name), ["sh", "node"]);
  assert.equal(s.bytes, 204800);
  assert.equal(Math.round(s.cpu), 60);
  assert.equal(subtree(now, null, 4, null, born).cpu, null);
  assert.equal(subtree(now, old, 4, born - 1000, born), null);
  assert.equal(subtree(now, old, 4, null, born - 2000), null);
  assert.equal(subtree(now, old, 99, null, born), null);
  assert.equal(now.rows.get(6).seconds, 93600);
});

test("read only the loopback inventory, preserve unknown VRAM and reject invalid responses", async t => {
  let payload = { models: [{ name: "fixture", size: 8000 }] };
  const server = http.createServer((req, res) => {
    assert.equal(req.method, "GET"); assert.equal(req.url, "/api/ps");
    res.end(JSON.stringify(payload));
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const port = server.address().port;
  assert.deepEqual(await loadedModels(port), [{ name: "fixture", bytes: 8000, vram: null }]);
  payload = { models: [] };
  assert.deepEqual(await loadedModels(port), []);
  payload = {};
  await assert.rejects(loadedModels(port), /Invalid model inventory/);
});
