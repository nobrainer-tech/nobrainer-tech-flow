// Role pack sections of the evidence card (#279): bound to a commit, an older commit refused.
import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { body, connect, startLocal, type Local } from "../helpers.ts";

const PYTEST = "tests/test_parse.py ....\n============================== 4 passed in 0.10s ==============================";
const OLD = "1".repeat(40);
const NEW = "2".repeat(40);

let local: Local;
let client: Awaited<ReturnType<typeof connect>>;
before(async () => {
  local = await startLocal();
  client = await connect(local.url);
});
after(async () => {
  await client.close();
  await local.close();
});

const call = async (name: string, args: Record<string, unknown>) => body(await client.callTool({ name, arguments: args }));
const run = (item: string) => ({ item, kind: "test", cmd: "pytest -q", exit: 0, out: PYTEST, passed: 4 });

async function start(): Promise<string> {
  const started = await call("start_flow_task", {
    outcome: "the qa pack's smoke check passes",
    dod: [{ text: "unit tests pass", proof: "test" }, { text: "[qa] smoke check passes", proof: "test" }],
  });
  return started.token;
}

test("a pack section is bound to its commit and listed by the done gate", async () => {
  const plain = await call("check_flow_evidence", { token: await start(), evidence: [run("AC01")] });
  const qa = await call("check_flow_evidence", { token: plain.token, evidence: [run("AC02")], section: { role: "qa", commit: NEW } });
  assert.deepEqual(qa.section, { role: "qa", commit: NEW.slice(0, 12), items: ["AC02"] });
  const done = await call("check_flow_done", { token: qa.token });
  assert.equal(done.verdict, "DONE");
  assert.deepEqual(done.sections, [{ role: "qa", commit: NEW.slice(0, 8), items: ["AC02"] }]);
});

test("a section for a commit older than the head is refused and changes nothing", async () => {
  const first = await call("check_flow_evidence", { token: await start(), evidence: [run("AC02")], section: { role: "qa", commit: OLD } });
  const second = await call("check_flow_evidence", { token: first.token, evidence: [run("AC01")], section: { role: "ops", commit: NEW } });
  assert.deepEqual(second.section.dropped, ["qa"], "a new head drops the sections of the old one");
  const stale = await call("check_flow_evidence", { token: second.token, evidence: [run("AC02")], section: { role: "qa", commit: OLD } });
  assert.equal(stale.error.code, "SECTION_STALE");
  const done = await call("check_flow_done", { token: second.token });
  assert.deepEqual(done.sections, [{ role: "ops", commit: NEW.slice(0, 8), items: ["AC01"] }]);
});

test("a section needs a full commit and a role in pack form", async () => {
  const token = await start();
  for (const section of [{ role: "qa", commit: "abc1234" }, { role: "../qa", commit: NEW }, { role: "qa" }]) {
    const out = await call("check_flow_evidence", { token, evidence: [run("AC01")], section });
    assert.equal(out.error.code, "INVALID_INPUT", JSON.stringify(section));
  }
});
