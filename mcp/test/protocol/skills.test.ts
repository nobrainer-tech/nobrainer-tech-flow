// The Skills extension over the wire, on the 2026-07-28 path and the 2025-era fallback.
import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { startLocal, type Local } from "../helpers.ts";

const EXT = "io.modelcontextprotocol/skills";
const MAIN = "skill://nobrainer-tech-flow/SKILL.md";
const source = JSON.parse(readFileSync(new URL("../../content/SOURCE.json", import.meta.url), "utf8"));
let local: Local;
before(async () => { local = await startLocal(); });
after(async () => { await local.close(); });

const META = {
  "io.modelcontextprotocol/protocolVersion": "2026-07-28",
  "io.modelcontextprotocol/clientInfo": { name: "skills-test", version: "1" },
  "io.modelcontextprotocol/clientCapabilities": {},
};

async function rpc(era: "modern" | "legacy", method: string, params: Record<string, unknown> = {}) {
  const headers: Record<string, string> = { "content-type": "application/json", accept: "application/json, text/event-stream" };
  let sent = params;
  if (era === "modern") {
    headers["mcp-protocol-version"] = "2026-07-28";
    headers["mcp-method"] = method;
    if (method === "resources/read") headers["mcp-name"] = String(params.uri);
    sent = { ...params, _meta: META };
  }
  const res = await fetch(local.url, { method: "POST", headers, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params: sent }) });
  return { status: res.status, json: (await res.json()) as Record<string, any> };
}

for (const era of ["modern", "legacy"] as const) {
  test(`${era}: the server advertises the Skills extension`, async () => {
    const { json } = era === "modern"
      ? await rpc(era, "server/discover")
      : await rpc(era, "initialize", { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "t", version: "1" } });
    // Explicit false, not {}: mcpfs 48b359f panics on a settings object without directoryRead.
    assert.deepEqual(json.result.capabilities.extensions[EXT], { directoryRead: false });
    assert.ok(json.result.capabilities.resources);
  });

  test(`${era}: skills/list, skills/get and resources/read serve the pinned release bytes`, async () => {
    const list = await rpc(era, "skills/list");
    assert.equal(list.json.result.resultType, "complete");
    const main = list.json.result.skills.find((s: { uri: string }) => s.uri === MAIN);
    assert.equal(main.frontmatter.name, "nobrainer-tech-flow");
    const got = await rpc(era, "skills/get", { uri: MAIN });
    assert.deepEqual(got.json.result.skill, main);
    const read = await rpc(era, "resources/read", { uri: MAIN });
    const text: string = read.json.result.contents[0].text;
    const released = execFileSync("git", ["-C", new URL("../../..", import.meta.url).pathname, "show", `${source.commit}:skills/nobrainer-tech-flow/SKILL.md`]);
    assert.ok(Buffer.from(text, "utf8").equals(released), "served bytes equal the pinned release");
    const entry = main.resources.find((r: { uri: string }) => r.uri === MAIN);
    assert.equal(entry.size, released.length);
  });

  test(`${era}: an unknown skill or skill file is invalid params with fixed text`, async () => {
    const get = await rpc(era, "skills/get", { uri: "skill://nope/SKILL.md" });
    assert.equal(get.json.error.code, -32602);
    assert.doesNotMatch(JSON.stringify(get.json), /nope/);
    const read = await rpc(era, "resources/read", { uri: "skill://nobrainer-tech-flow/missing.md" });
    assert.equal(read.json.error.code, -32602);
  });
}
