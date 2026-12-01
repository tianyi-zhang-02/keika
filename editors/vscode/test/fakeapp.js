#!/usr/bin/env node
// A stand-in for a Keika that has the `app` command, as it does with keika-desk installed beside it, so that the
// extension's tests need neither: `app --help` exits 0, and `app --repo <folder> --port 0 --no-open` names its
// address on standard error first, as the real one does, and answers every request with the home object's outline.
// With `--missing` in front it is a Keika without the command.

"use strict";

const http = require("http");

const args = process.argv.slice(2);
const missing = args[0] === "--missing";
if (missing) args.shift();
if (missing || args[0] !== "app") {
  console.error(`keika: \`${args[0]}\` is neither a command (scan, why) nor a directory`);
  process.exit(1);
}
if (args.includes("--help")) {
  console.log("usage: keika app [-h] [--repo PATH] [--port N] [--no-open] [--no-cache] [PATH]");
  process.exit(0);
}
const root = args[args.indexOf("--repo") + 1];
const server = http.createServer((req, res) => {
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.end(JSON.stringify({ kind: "home", repo: { root }, path: req.url }));
});
server.listen(0, "127.0.0.1", () => {
  console.error(`keika: the workstation of ${root} is at http://127.0.0.1:${server.address().port}/ (Ctrl+C stops it)`);
});
