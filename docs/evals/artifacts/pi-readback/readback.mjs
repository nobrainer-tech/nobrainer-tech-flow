// Runs an installed Pi client over RPC against a local mock model and prints what each request carried.
//   npm install --ignore-scripts @earendil-works/pi-coding-agent@1.11.0   (in a scratch folder, beside a copy of this file)
//   node readback.mjs <checkout>        Flow loaded as a package, as users install it
//   node readback.mjs <checkout> tag    Flow's extension, then one that writes each message's timestamp into its text
import http from "node:http"; import { spawn } from "node:child_process"; import fs from "node:fs"; import path from "node:path"; import os from "node:os";
const repo = process.argv[2], here = import.meta.dirname, home = fs.mkdtempSync(path.join(os.tmpdir(), "pi-home-"));
const requests = [];
const server = http.createServer((req, res) => { let b = ""; req.on("data", d => b += d); req.on("end", () => {
  const body = JSON.parse(b || "{}"); requests.push(body);
  res.writeHead(200, { "content-type": "text/event-stream" });
  const chunk = (delta, finish = null) => res.write(`data: ${JSON.stringify({ id: "x", object: "chat.completion.chunk", created: 1, model: "mock", choices: [{ index: 0, delta, finish_reason: finish }] })}\n\n`);
  chunk({ role: "assistant", content: "ok ".repeat(50) }); chunk({}, "stop");
  res.write(`data: ${JSON.stringify({ id: "x", object: "chat.completion.chunk", created: 1, model: "mock", choices: [], usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 } })}\n\n`); res.end("data: [DONE]\n\n"); }); });
await new Promise(r => server.listen(0, "127.0.0.1", r));
const agent = path.join(home, "agent"); fs.mkdirSync(agent, { recursive: true });
fs.writeFileSync(path.join(agent, "models.json"), JSON.stringify({ providers: { mock: { baseUrl: `http://127.0.0.1:${server.address().port}/v1`, apiKey: "none", api: "openai-completions", models: [{ id: "mock" }] } } }));
fs.writeFileSync(path.join(agent, "settings.json"), JSON.stringify({ packages: process.argv[3] ? [] : [repo], compaction: { enabled: false, keepRecentTokens: 1 } }));
// A second extension that writes each message's timestamp into its text, so an unstable one shows in the request.
const tagger = path.join(home, "tag.mjs");
fs.writeFileSync(tagger, `export default pi => pi.on("context", e => ({ messages: e.messages.map(m => m.role === "user" ? { ...m, content: [...(typeof m.content === "string" ? [{ type: "text", text: m.content }] : m.content), { type: "text", text: "[t=" + m.timestamp + "]" }] } : m) }));`);
const pi = spawn(process.execPath, [path.join(here, "node_modules/@earendil-works/pi-coding-agent/dist/cli.js"), "--mode", "rpc", "--provider", "mock", "--model", "mock", ...(process.argv[3] ? ["-e", path.join(repo, ".pi/extensions/nobrainer-tech-skills.js"), "-e", tagger] : []), "--no-tools"],
  { cwd: home, env: { PATH: process.env.PATH, HOME: home, PI_CODING_AGENT_DIR: agent, PI_OFFLINE: "1" } });
let buf = ""; const waiting = []; const errors = [];
pi.stderr.on("data", d => errors.push(String(d)));
pi.stdout.on("data", d => { buf += d; let i; while ((i = buf.indexOf("\n")) >= 0) { const l = buf.slice(0, i); buf = buf.slice(i + 1); if (!l.trim()) continue; const e = JSON.parse(l); for (const w of [...waiting]) if (w.test(e)) { waiting.splice(waiting.indexOf(w), 1); w.done(e); } } });
const until = test => new Promise((done, fail) => { waiting.push({ test, done }); setTimeout(() => fail(new Error("timeout " + errors.join(""))), 60000).unref(); });
const send = o => pi.stdin.write(JSON.stringify(o) + "\n");
const prompt = async m => { const end = until(e => e.type === "agent_end"); send({ type: "prompt", message: m }); await end; await new Promise(r => setTimeout(r, 300)); };
const textOf = m => typeof m.content === "string" ? m.content : (m.content || []).map(p => p.text || "").join("\n");
try {
  await prompt("What does NOBRAINER_BOOTSTRAP_V1 mean?"); await prompt("second question");
  const c = until(e => e.type === "response" && e.command === "compact"); send({ type: "compact" }); const done = await c;
  const n = requests.length; await prompt("What does NOBRAINER_BOOTSTRAP_V1 mean now?"); await prompt("fourth question");
  const boot = fs.readFileSync(path.join(repo, "adapters/bootstrap.md"), "utf8").trimEnd();
  const show = (label, r) => { const u = r.messages.filter(m => m.role !== "system" && m.role !== "developer").map(textOf);
    const at = u.findIndex(t => t.startsWith(boot)); console.log(label, JSON.stringify({ bootstraps: u.join("\n").split(boot).length - 1, at, tag: u[at]?.slice(boot.length).trim(), summaryFirst: /summary/i.test(u[0]) && at !== 0, messages: u.length })); return JSON.stringify(u); };
  const a = show("request 1 (names the marker):", requests[0]), b = show("request 2 (same window):    ", requests[1]);
  console.log("prefix of request 1 kept in request 2:", b.startsWith(a.slice(0, -1)));
  console.log("compact:", done.success, done.error ?? "");
  const x = show("request 3 (after compaction): ", requests[n]), y = show("request 4 (same window):    ", requests[n + 1]);
  console.log("prefix of request 3 kept in request 4:", y.startsWith(x.slice(0, -1)));
} finally { pi.kill(); server.close(); fs.rmSync(home, { recursive: true, force: true }); }
