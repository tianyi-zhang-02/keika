// Executed by the editor extension host, through tools/test_editor_host.py.
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const vscode = require("vscode");

async function waitFor(description, read) {
  const start = Date.now();
  while (Date.now() - start < 45000) {
    const value = read();
    if (value) return value;
    await delay(200);
  }
  throw new Error("Timed out waiting for " + description);
}

exports.run = async function () {
  const file = path.join(__dirname, "result.json");
  let execution;
  try {
    const { monitor } = await vscode.extensions.getExtension("keika.keika").activate();
    const folder = vscode.workspace.workspaceFolders[0];
    const workload = "const memory = Buffer.alloc(32 * 1048576, 1); setTimeout(() => process.exit(memory[0] - 1), 12000)";
    const task = new vscode.Task({ type: "process" }, folder, "Measure memory", "Keika",
      new vscode.ProcessExecution(process.env.KEIKA_TEST_NODE, ["-e", workload]));
    execution = await vscode.tasks.executeTask(task);
    const run = await waitFor("the task PID", () => {
      const entry = monitor.tasks.get(execution);
      return entry?.pid ? entry : null;
    });
    await vscode.commands.executeCommand("keika.taskMonitor", run.id);
    await waitFor("two samples", () => run.samples?.count >= 2);
    await waitFor("the exit status", () => run.end && run.code != null);
    assert.equal(run.code, 0);
    assert.ok(run.samples.peak > 32 * 1048576);
    fs.writeFileSync(file, JSON.stringify({ host: vscode.env.appName, api: vscode.version,
      pid: run.pid, samples: run.samples.count, peakBytes: run.samples.peak, exitCode: run.code }));
  } catch (error) {
    fs.writeFileSync(file, JSON.stringify({ error: String(error) }));
    throw error;
  } finally {
    if (execution && vscode.tasks.taskExecutions.includes(execution)) execution.terminate();
  }
};
