"use strict";
const test = require("node:test"), assert = require("node:assert/strict");
const fs = require("node:fs/promises"), os = require("node:os"), path = require("node:path");
const { execFileSync } = require("node:child_process");
const { observe, handoff, claudeResult, reviewSnapshot } = require("../lib/taskHandoff");

test("interleaved same-name runs retain separate peak, window, exit and usage evidence", () => {
  const a = { name: "test", runId: "a", start: 10, end: 200, code: 0 };
  const b = { ...a, runId: "b", code: 1 };
  observe(a, { bytes: 2097152 }, 20); observe(b, { bytes: 1048576 }, 30); observe(a, { bytes: 9 }, 50);
  assert.deepEqual(a.samples, { peak: 2097152, count: 2, first: 20, last: 50 });
  assert.match(handoff(b), /exit code 1[\s\S]*1.0 MiB/);
  assert.match(handoff(a), /exit code 0[\s\S]*2.0 MiB/);
  const result = { type: "result", session_id: "c56a4180-65aa-42ec-a945-5fd21dec0538", uuid: "ccc9a487-e40b-49ce-b917-c317d4629f3f", result: "private text", usage: { input_tokens: 7 }, total_cost_usd: 0 };
  a.agent = claudeResult(result);
  assert.match(handoff(a), /Output tokens: unknown/); assert.doesNotMatch(handoff(a), /private text/);
  assert.doesNotMatch(handoff(b), /Attached Claude/);
  assert.throws(() => claudeResult({ ...result, uuid: null }));
});

test("review and JUnit bind to a selected commit even when the workspace has different contents", async t => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "keika-snapshot-test-"));
  t.after(() => fs.rm(dir, { recursive: true, force: true }));
  const git = (...args) => execFileSync("git", ["-c","user.name=Fixture","-c","user.email=fixture@example.invalid","-c","commit.gpgsign=false",...args], { cwd: dir, encoding: "utf8" }).trim();
  git("init","-q"); await fs.writeFile(path.join(dir,"main.py"), "import helper\n"); await fs.writeFile(path.join(dir,"helper.py"), "value = 1\n");
  git("add","."); git("commit","-qm","base"); const base = git("rev-parse","HEAD");
  git("rm","helper.py"); git("commit","-qm","remove helper"); const head = git("rev-parse","HEAD");
  await fs.writeFile(path.join(dir,"main.py"), "print('unrelated dirty edit')\n");
  const report = path.join(dir, "results.xml");
  await fs.writeFile(report, '<testsuite><testcase classname="tests.test_billing" name="test_total"/></testsuite>');
  const command = process.env.KEIKA_TEST_COMMAND ? process.env.KEIKA_TEST_COMMAND.split(/\s+/) : ["python3", path.resolve(__dirname,"../../../scripts/keika")];
  const saved = await reviewSnapshot(dir, head, base, command, report);
  assert.equal(saved.head, head); assert.equal(saved.base, base);
  assert.ok(saved.findings.some(f => f.kind === "dangling-import" || f.files.includes("main.py")));
  assert.ok(saved.report); assert.match(saved.markdown, /main\.py/);
  assert.equal(await fs.readFile(path.join(dir,"main.py"),"utf8"), "print('unrelated dirty edit')\n");
});
