"use strict";
const { execFile } = require("node:child_process");
const { promisify } = require("node:util");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { Client } = require("./client");
const run = promisify(execFile);

async function git(cwd, ...args) {
  return (await run("git", args, { cwd, windowsHide: true, timeout: 120000, maxBuffer: 1024 * 1024 })).stdout.trim();
}

async function resolveCommit(root, ref) {
  if (!ref.trim()) throw new Error("Enter a commit or branch.");
  return git(root, "rev-parse", "--verify", "--end-of-options", ref.trim() + "^{commit}");
}

// The brief reads only the explicitly chosen commit, even when the developer's worktree changes.
async function reviewSnapshot(root, ref, since, command, reportFile) {
  const source = await git(root, "rev-parse", "--show-toplevel");
  const head = await resolveCommit(source, ref);
  const base = await resolveCommit(source, since || head + "^");
  const scratch = await fs.mkdtemp(path.join(os.tmpdir(), "keika-review-"));
  const checkout = path.join(scratch, path.basename(source));
  let client;
  try {
    await git(scratch, "clone", "--local", "--shared", "--no-checkout", "--quiet", "--", source, checkout);
    await git(checkout, "-c", "core.hooksPath=" + path.join(scratch, "no-hooks"), "checkout", "--quiet", "--detach", head);
    client = new Client(command, checkout);
    const args = { since: base };
    if (reportFile) {
      const name = ".git/keika-task-report.xml";
      await fs.copyFile(reportFile, path.join(checkout, name));
      args.report = [name];
    }
    const response = await client.call("keika_brief", args);
    const brief = response.structuredContent;
    if (response.isError || brief?.change?.head !== head || brief.change.uncommitted) {
      throw new Error(response.isError ? response.content[0].text : "Could not verify the reviewed commit.");
    }
    return { head, base: brief.change.base, markdown: response.content.map(c => c.text).join("\n"),
      findings: brief.consequences.findings.map(({ severity, title, files, action }) => ({ severity, title, files, action })),
      report: brief.validation.report, candidates: brief.validation.candidates?.nearest || [] };
  } finally {
    if (client) client.dispose();
    await fs.rm(scratch, { recursive: true, force: true, maxRetries: 3 });
  }
}

// A developer explicitly attaches one Claude Code result. Keep identifiers and counters only.
function claudeResult(value) {
  const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
  if (value?.type !== "result" || !uuid.test(value.session_id) || !uuid.test(value.uuid)) {
    throw new Error("Choose one Claude Code --output-format json result with a session ID and result UUID.");
  }
  const number = n => typeof n === "number" && Number.isFinite(n) && n >= 0 ? n : null;
  return { session: value.session_id, event: value.uuid, input: number(value.usage?.input_tokens),
    output: number(value.usage?.output_tokens), cost: number(value.total_cost_usd),
    denials: Array.isArray(value.permission_denials) ? value.permission_denials.length : null };
}

function observe(task, resources, at) {
  if (!resources) return;
  const s = task.samples || { count: 0, first: at, peak: 0 };
  s.count++; s.last = at; s.peak = Math.max(s.peak, resources.bytes);
  task.samples = s;
}

function handoff(task) {
  const lines = ["# " + task.name, "", "Run: " + task.runId, "Workspace: " + (task.folder || "window"),
    "Host: " + (task.source || "VS Code"), "Outcome: " + (task.end ? "ended" : "running") + " · exit code " + (task.code ?? "unknown"),
    "Duration: " + (task.start && task.end ? ((task.end - task.start) / 1000).toFixed(1) + " s" : "unavailable")];
  const s = task.samples;
  lines.push(s ? "Peak sampled RSS: " + (s.peak / 1048576).toFixed(1) + " MiB · " + s.count + " samples between " + new Date(s.first).toISOString() + " and " + new Date(s.last).toISOString() : "Peak sampled RSS: no samples recorded");
  if (task.agent) {
    const a = task.agent;
    lines.push("", "## Attached Claude Code result", "Session: " + a.session, "Result: " + a.event,
      "Input tokens: " + (a.input ?? "unknown") + " · Output tokens: " + (a.output ?? "unknown") + " · Reported USD: " + (a.cost ?? "unknown"),
      "Host-reported permission denials: " + (a.denials ?? "unknown"));
  }
  lines.push("", "## Review", "Run outcome applies to the host execution. Its association with the reviewed snapshot is unknown.");
  if (task.review) {
    lines.push("Developer-selected Git comparison: " + task.review.base + " → " + task.review.head);
    for (const f of task.review.findings) lines.push("- " + f.severity + ": " + f.title + " (" + f.files.join(", ") + "). " + f.action);
    if (!task.review.findings.length) lines.push("No structural findings reported for this comparison.");
    lines.push("", task.review.markdown);
  } else lines.push("No code snapshot attached.");
  return lines.join("\n") + "\n";
}
module.exports = { claudeResult, handoff, observe, reviewSnapshot };
