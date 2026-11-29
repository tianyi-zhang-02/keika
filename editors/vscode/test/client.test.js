"use strict";

// Against the real server: `python3 -m landed mcp --root <this repository>` (LANDED_TEST_COMMAND overrides the
// command). Python 3.11+ and git are the test's only needs; the editor is not involved.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { Client, ServerError } = require("../lib/client");

const ROOT = path.resolve(__dirname, "..", "..", "..");
const COMMAND = (process.env.LANDED_TEST_COMMAND || "python3 -m landed").split(/\s+/);
process.env.LANDED_CACHE_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "landed-vscode-test-"));

test("the client speaks to the server: tools, a call, a mistake, a protocol error, concurrency and a restart", async (t) => {
  const log = [];
  const client = new Client(COMMAND, ROOT, { log: (line) => log.push(line) });
  t.after(() => client.dispose());

  const tools = await client.tools();
  assert.deepEqual(
    tools.map((x) => x.name),
    ["landed_repos", "landed_scan", "landed_why", "landed_impact", "landed_graph", "landed_triage", "landed_check", "landed_brief", "landed_after"],
  );
  assert.equal(client.serverInfo.name, "landed");

  const why = await client.call("landed_why", { path: "landed/cli.py" });
  assert.equal(why.isError, false);
  assert.equal(why.structuredContent.path, "landed/cli.py");
  assert.match(why.content[0].text, /^landed\/cli\.py/);

  const missing = await client.call("landed_why", { path: "nope/none.py" });
  assert.equal(missing.isError, true);
  assert.match(missing.content[0].text, /not a file in the analysed set/);

  await assert.rejects(client.call("landed_nothing", {}), (err) => err instanceof ServerError && err.code === -32602 && /unknown tool/.test(err.message));
  await assert.rejects(client.call("landed_impact", { target: 3 }), (err) => err instanceof ServerError && /must be string/.test(err.message));

  const [a, b] = await Promise.all([client.call("landed_impact", { target: "landed/triage.py" }), client.call("landed_impact", { target: "landed/mentions.py" })]);
  assert.equal(a.structuredContent.target, "landed/triage.py");
  assert.equal(b.structuredContent.target, "landed/mentions.py");

  const first = client.child;
  client.dispose();
  const again = await client.call("landed_why", { path: "landed/cli.py" });
  assert.equal(again.isError, false);
  assert.notEqual(client.child, first);
  assert.ok(log.some((line) => line.startsWith("starting ")));
});

test("a command that is not there is reported once and remembered", async () => {
  const client = new Client(["landed-is-not-installed-here-7f3a"], ROOT);
  await assert.rejects(client.call("landed_why", { path: "x" }), (err) => err instanceof ServerError && err.code === "ENOENT" && /was not found/.test(err.message));
  await assert.rejects(client.call("landed_why", { path: "x" }), (err) => err.code === "ENOENT");
  assert.equal(client.child, null);
  client.dispose();
});

test("a server that dies fails the calls in flight with the exit, and the next call starts it again", async (t) => {
  const client = new Client(COMMAND, ROOT);
  t.after(() => client.dispose());
  await client.tools();
  const pending = client.call("landed_scan", {});
  client.child.kill("SIGKILL");
  await assert.rejects(pending, (err) => err instanceof ServerError && err.code === "EXIT");
  const after = await client.call("landed_why", { path: "landed/cli.py" });
  assert.equal(after.isError, false);
});
