// Regressions from the independent review of PR #88 (findings 1, 2, 5, 6, 7, 8, 11, 12).
import { test } from "node:test";
import assert from "node:assert/strict";
import { TEST_RING } from "../helpers.ts";
import { runTool } from "../../src/server.ts";
import { TOOLS } from "../../src/tools/index.ts";
import { memoryLimiter } from "../../src/ratelimit.ts";
import { parseTestSummary } from "../../src/evidence/parsers.ts";
import { recommendFlowModel } from "../../src/advisor/index.ts";
import { SNAPSHOT } from "../../src/advisor/snapshot.ts";
import { RISKS } from "../../src/rules/levels.ts";
import type { ToolContext } from "../../src/tools/common.ts";

const ctx: ToolContext = { ring: TEST_RING, now: () => Math.floor(Date.now() / 1000), limiter: memoryLimiter(1e9) };
async function call(name: string, args: unknown) {
  const r = await runTool(TOOLS.find((t) => t.name === name)!, args, ctx);
  return { json: JSON.parse(r.content[0]!.text), isError: r.isError === true, bytes: Buffer.byteLength(r.content[0]!.text) };
}
const PASS = "============================== 3 passed in 0.10s ==============================";
const FAIL = "============================== 1 failed, 2 passed in 0.10s ==============================";
const SHA = (c: string) => c.repeat(64);

async function contract(dod: Array<{ text: string; proof: string }>) {
  return (await call("start_flow_task", { outcome: "regression", dod })).json.token as string;
}

test("production evidence rejects shared-network addresses and reserved domains at the done gate", async () => {
  const start = await call("start_flow_task", {
    outcome: "production page is reachable",
    dod: [{ text: "https://example.com is reachable", proof: "url", level: "production" }],
  });
  const token = start.json.token;
  const shared = ["100.64.0.0", "100.96.0.1", "100.127.255.255"];
  const nonPublic = [
    ...shared,
    ...shared.map((host) => `[::ffff:${host}]`),
    "[::ffff:6440:0]", "[::ffff:6460:1]", "[::ffff:647f:ffff]",
    ...["invalid", "test", "example"].flatMap((suffix) => [
      suffix, `flow-scout.${suffix}`, `FLOW-SCOUT.${suffix.toUpperCase()}`, `flow-scout.${suffix}.`, `FLOW-SCOUT.${suffix.toUpperCase()}.`,
    ]),
  ];
  const publicHosts = ["100.63.255.255", "100.128.0.0", "8.8.8.8", "test.com", "example.org", "mytest.io"];
  for (const [hosts, expected] of [[nonPublic, false], [publicHosts, true]] as const) {
    for (const host of hosts) {
      const ev = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "url", url: `https://${host}/`, status: 200 }] });
      assert.equal(expected ? ev.json.results[0].level : ev.json.results[0].code, expected ? "production" : "LEVEL_TOO_LOW", host);
      assert.deepEqual(ev.json.open, expected ? [] : ["AC01"], host);
      assert.equal((await call("check_flow_done", { token: ev.json.token })).json.verdict, expected ? "DONE" : "NOT_DONE", host);
    }
  }
});

test("finding 1: a failing rerun with contradictory counts invalidates the earlier pass and blocks DONE", async () => {
  let token = await contract([{ text: "pytest passes", proof: "test" }]);
  token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] })).json.token;
  assert.equal((await call("check_flow_done", { token })).json.verdict, "DONE");
  const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 1, out: FAIL, failed: 0 }] });
  assert.equal(rerun.json.results[0].code, "COUNTS_MISMATCH");
  assert.deepEqual(rerun.json.open, ["AC01"]);
  const done = await call("check_flow_done", { token: rerun.json.token });
  assert.equal(done.json.verdict, "NOT_DONE");
  assert.match(done.json.missing[0].need, /last record failed/);
});

test("a failing rerun without output reopens the item until a later pass", async () => {
  let token = await contract([{ text: "pytest passes", proof: "test" }]);
  const passed = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] });
  assert.equal(passed.json.results[0].verdict, "ACCEPTED");
  token = passed.json.token;
  assert.equal((await call("check_flow_done", { token })).json.verdict, "DONE");

  for (const incomplete of [{ exit: 1 }, { cmd: " ", exit: 1 }, { cmd: "pytest" }, { cmd: "pytest", exit: 0 }]) {
    const result = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", ...incomplete }] });
    assert.equal(result.json.results[0].code, "MISSING_FIELD");
    assert.deepEqual(result.json.open, []);
    token = result.json.token;
  }

  const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 1 }] });
  assert.equal(rerun.json.results[0].verdict, "FAILED");
  assert.deepEqual(rerun.json.open, ["AC01"]);
  const done = await call("check_flow_done", { token: rerun.json.token });
  assert.equal(done.json.verdict, "NOT_DONE");
  assert.equal(done.json.missing[0].item, "AC01");

  const fixed = await call("check_flow_evidence", { token: rerun.json.token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] });
  assert.equal(fixed.json.results[0].verdict, "ACCEPTED");
  assert.deepEqual(fixed.json.open, []);
  assert.equal((await call("check_flow_done", { token: fixed.json.token })).json.verdict, "DONE");
});

test("finding 1: exit 0 with a failing summary also invalidates an earlier pass", async () => {
  let token = await contract([{ text: "pytest passes", proof: "test" }]);
  token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] })).json.token;
  const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: FAIL }] });
  assert.equal(rerun.json.results[0].code, "EXIT_OUTPUT_CONFLICT");
  assert.equal((await call("check_flow_done", { token: rerun.json.token })).json.verdict, "NOT_DONE");
  const fixed = await call("check_flow_evidence", { token: rerun.json.token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] });
  assert.equal((await call("check_flow_done", { token: fixed.json.token })).json.verdict, "DONE", "a later consistent pass accepts again");
});

test("a mixed test log reopens the criterion until a separate clean run", async () => {
  const cmd = "python3 -B -c 'import unittest as u; u.TextTestRunner().run(u.FunctionTestCase(lambda:1/0)); u.TextTestRunner().run(u.FunctionTestCase(lambda:None))'";
  const failure = "Ran 1 test in 0.000s\n\nFAILED (errors=1)";
  const clean = "Ran 1 test in 0.000s\n\nOK";
  const mixed = `${failure}\n.\n----------------------------------------------------------------------\n${clean}\n`;

  for (const kind of ["test", "command"] as const) {
    const token = await contract([{ text: "Both unit test suites pass", proof: kind }]);
    const first = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind, cmd, exit: 0, out: clean }] });
    assert.equal(first.json.results[0].verdict, "ACCEPTED");
    assert.equal((await call("check_flow_done", { token: first.json.token })).json.verdict, "DONE");

    const result = await call("check_flow_evidence", { token: first.json.token, evidence: [{ item: "AC01", kind, cmd, exit: 0, out: mixed, passed: 1, failed: 0 }] });
    assert.equal(result.json.results[0].verdict, "REJECTED");
    assert.equal(result.json.results[0].code, "EXIT_OUTPUT_CONFLICT");
    assert.deepEqual(result.json.open, ["AC01"]);
    assert.equal((await call("check_flow_done", { token: result.json.token })).json.verdict, "NOT_DONE");

    const fixed = await call("check_flow_evidence", { token: result.json.token, evidence: [{ item: "AC01", kind, cmd: "python3 -m unittest", exit: 0, out: clean }] });
    assert.equal(fixed.json.results[0].verdict, "ACCEPTED");
    assert.deepEqual(fixed.json.open, []);
    assert.equal((await call("check_flow_done", { token: fixed.json.token })).json.verdict, "DONE");
  }
});

test("finding 2: zero passed tests never count (unittest all skipped, phpunit all skipped)", async () => {
  assert.equal(parseTestSummary("Ran 1 test in 0.001s\n\nOK (skipped=1)")?.passed, 0);
  assert.equal(parseTestSummary("Ran 4 tests in 0.010s\n\nOK (skipped=1)")?.passed, 3);
  assert.equal(parseTestSummary("Ran 3 tests in 0.010s\n\nFAILED (failures=1, skipped=2)")?.passed, 0);
  assert.equal(parseTestSummary("OK, but incomplete, skipped, or risky tests!\nTests: 3, Assertions: 0, Skipped: 3.")?.passed, 0);
  const token = await contract([{ text: "unit tests pass", proof: "test" }]);
  const ev = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "python -m unittest", exit: 0, out: "Ran 1 test in 0.001s\n\nOK (skipped=1)" }] });
  assert.equal(ev.json.results[0].code, "NO_TESTS_RAN");
  assert.equal((await call("check_flow_done", { token: ev.json.token })).json.verdict, "NOT_DONE");
});

test("PHPUnit zero-assertion runs that are entirely risky do not satisfy the done gate", async () => {
  const risky = "OK, but there were issues!\nTests: 1, Assertions: 0, Risky: 1.";
  const valid = "OK (1 test, 1 assertion)";
  assert.equal(parseTestSummary(risky)?.passed, 0);
  assert.equal(parseTestSummary("Tests: 3, Assertions: 0, Risky: 3.")?.passed, 0);
  assert.equal(parseTestSummary("Tests: 2, Assertions: 0, Risky: 1.")?.passed, 2);
  assert.equal(parseTestSummary("Tests: 1, Assertions: 0, NotRisky: 1.")?.passed, 1);
  assert.equal(parseTestSummary("Tests: 1, Assertions: 0.")?.passed, 1);
  assert.equal(parseTestSummary("OK (1 test, 0 assertions)")?.passed, 1);
  assert.equal(parseTestSummary("Tests: 1, Assertions: 1, Risky: 1.")?.passed, 1);

  let token = await contract([{ text: "At least one PHPUnit test with assertions passes", proof: "test" }]);
  for (const out of [risky, valid, risky, valid]) {
    const result = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "phpunit", exit: 0, out }] });
    const rejected = out === risky;
    assert.equal(result.json.results[0].code, rejected ? "NO_TESTS_RAN" : undefined);
    assert.equal(result.json.results[0].verdict, rejected ? "REJECTED" : "ACCEPTED");
    assert.deepEqual(result.json.open, rejected ? ["AC01"] : []);
    token = result.json.token;
    assert.equal((await call("check_flow_done", { token })).json.verdict, rejected ? "NOT_DONE" : "DONE");
  }

  token = await contract([{ text: "PHPUnit tests pass", proof: "test" }]);
  const partial = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "phpunit", exit: 0, out: "Tests: 2, Assertions: 0, Risky: 1." }] });
  assert.equal(partial.json.results[0].verdict, "ACCEPTED");
  assert.equal((await call("check_flow_done", { token: partial.json.token })).json.verdict, "DONE");
});

test("unittest expected failures do not satisfy the done gate", async () => {
  const token = await contract([{ text: "at least one Python unittest passed", proof: "test" }]);
  const expectedOnly = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "python -m unittest", exit: 0, out: "Ran 1 test in 0.001s\n\nOK (expected failures=1)" }] });
  assert.equal(expectedOnly.json.results[0].code, "NO_TESTS_RAN");
  assert.deepEqual(expectedOnly.json.open, ["AC01"]);
  assert.equal((await call("check_flow_done", { token: expectedOnly.json.token })).json.verdict, "NOT_DONE");

  const withPass = await call("check_flow_evidence", { token: expectedOnly.json.token, evidence: [{ item: "AC01", kind: "test", cmd: "python -m unittest", exit: 0, out: "Ran 2 tests in 0.001s\n\nOK (expected failures=1)" }] });
  assert.equal(withPass.json.results[0].verdict, "ACCEPTED");
  assert.deepEqual(withPass.json.open, []);
  assert.equal((await call("check_flow_done", { token: withPass.json.token })).json.verdict, "DONE");

  const rerun = await call("check_flow_evidence", { token: withPass.json.token, evidence: [{ item: "AC01", kind: "test", cmd: "python -m unittest", exit: 0, out: "Ran 1 test in 0.001s\n\nOK (expected failures=1)" }] });
  assert.equal(rerun.json.results[0].code, "NO_TESTS_RAN");
  assert.deepEqual(rerun.json.open, ["AC01"]);
  assert.equal((await call("check_flow_done", { token: rerun.json.token })).json.verdict, "NOT_DONE");
});

test("unittest failed summaries count errors separately from expected failures", () => {
  const out = "Ran 3 tests in 0.001s\n\nFAILED (errors=1, expected failures=2)";
  assert.deepEqual(parseTestSummary(out), { runner: "unittest", passed: 0, failed: 1 });
});

test("finding 5: `src/./a.ts` and `src/a.ts` are one file for staleness", async () => {
  let token = await contract([{ text: "pytest passes", proof: "test" }, { text: "src/a.ts changed", proof: "file" }]);
  token = (await call("check_flow_evidence", { token, evidence: [
    { item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS },
    { item: "AC02", kind: "file", path: "src/a.ts", sha256: SHA("1") },
  ] })).json.token;
  const changed = await call("check_flow_evidence", { token, evidence: [{ item: "AC02", kind: "file", path: "src/./a.ts", sha256: SHA("2") }] });
  assert.deepEqual(changed.json.stale, ["AC01"]);
  assert.equal((await call("check_flow_done", { token: changed.json.token })).json.verdict, "NOT_DONE");
  const dotdot = await call("check_flow_evidence", { token, evidence: [{ item: "AC02", kind: "file", path: "src/./../a.ts", sha256: SHA("3") }] });
  assert.equal(dotdot.json.results[0].code, "BAD_PATH");
});

test("finding 6: blank cmd or path is not evidence", async () => {
  const token = await contract([{ text: "build command succeeds", proof: "command" }, { text: "notes.md updated", proof: "file" }]);
  const ev = await call("check_flow_evidence", { token, evidence: [
    { item: "AC01", kind: "command", cmd: "   ", exit: 0, out: "" },
    { item: "AC02", kind: "file", path: " ", sha256: SHA("4") },
  ] });
  assert.deepEqual(ev.json.results.map((r: { code: string }) => r.code), ["MISSING_FIELD", "MISSING_FIELD"]);
  assert.equal((await call("check_flow_done", { token: ev.json.token })).json.verdict, "NOT_DONE");
});

const FRESH = new Date(Date.parse(SNAPSHOT.fetched_at) + 3600_000);

test("finding 7: a qualified route ID keeps its provider restriction", () => {
  const out = recommendFlowModel({ task: "writing", have: ["github-copilot/gpt-6.1-sol"] }, FRESH) as { shortlist: Array<{ model: string }> };
  for (const e of out.shortlist) assert.doesNotMatch(e.model, /^openai\//, JSON.stringify(out.shortlist));
});

test("findings 8 and 11: past the 14-day expiry the advisor answers, marked expired in fields trimming cannot remove", () => {
  const fetched = Date.parse(SNAPSHOT.fetched_at);
  const okay = recommendFlowModel({ task: "writing" }, new Date(fetched + 13 * 86400_000)) as Record<string, any>;
  assert.equal(okay.expired, false);
  assert.ok(okay.shortlist.length > 0);
  const late = new Date(fetched + 15 * 86400_000);
  const many = Array.from({ length: 30 }, (_, i) => (i % 2 ? `unknown-model-${i}` : SNAPSHOT.models[i % SNAPSHOT.models.length]!.id));
  for (const input of [{ task: "writing" }, { task: "writing", have: many }]) {
    const out = recommendFlowModel(input, late) as Record<string, any>;
    assert.equal(out.expired, true);
    assert.ok(out.shortlist.length > 0);
    assert.equal(out.snapshot, SNAPSHOT.as_of);
    assert.equal(out.expires, new Date(fetched + 14 * 86400_000).toISOString().slice(0, 10));
    assert.ok(Buffer.byteLength(JSON.stringify(out)) <= 1500);
  }
});

test("finding 12: a valid maximum-size contract succeeds within the budget", async () => {
  // Worst case: every item linted, all modules and gates, the version note and no non-goals.
  const dod = Array.from({ length: 10 }, () => ({ text: "works", proof: "url", level: "production" }));
  const r = await call("start_flow_task", { outcome: "o".repeat(300), dod, risks: [...RISKS], local_flow: "1.0.0" });
  assert.equal(r.isError, false, JSON.stringify(r.json).slice(0, 200));
  assert.match(r.json.token, /^nbf1\./);
  assert.ok(r.bytes <= 1500, String(r.bytes));
});

test("delta 1: invalid optional metadata cannot conceal a failed rerun", async () => {
  for (const kind of ["test", "command"]) {
    for (const [exit, failed] of [[0, 0], [1, 0], [1, undefined]]) {
      let token = await contract([{ text: "checks pass", proof: kind }]);
      token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind, cmd: "pytest", exit: 0, out: PASS }] })).json.token;
      assert.equal((await call("check_flow_done", { token })).json.verdict, "DONE");
      const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind, cmd: "pytest", exit, out: FAIL, failed, url: "not-a-url" }] });
      assert.deepEqual(rerun.json.open, ["AC01"], JSON.stringify(rerun.json.results));
      assert.equal((await call("check_flow_done", { token: rerun.json.token })).json.verdict, "NOT_DONE");
    }
  }
});

test("delta 2: a recognized all-skipped rerun withdraws earlier acceptance", async () => {
  let token = await contract([{ text: "tests pass", proof: "test" }]);
  token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] })).json.token;
  const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "python -m unittest", exit: 0, out: "Ran 3 tests in 0.001s\n\nOK (skipped=3)" }] });
  assert.equal(rerun.json.results[0].code, "NO_TESTS_RAN");
  assert.deepEqual(rerun.json.open, ["AC01"]);
  assert.equal((await call("check_flow_done", { token: rerun.json.token })).json.verdict, "NOT_DONE");
  const recovered = await call("check_flow_evidence", { token: rerun.json.token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] });
  assert.equal((await call("check_flow_done", { token: recovered.json.token })).json.verdict, "DONE");
});

test("review 1: contradictory command counts withdraw acceptance before optional URL validation", async () => {
  for (const url of [undefined, "not-a-url"]) {
    let token = await contract([{ text: "checks pass", proof: "command" }]);
    token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "command", cmd: "pytest", exit: 0, out: PASS }] })).json.token;
    assert.equal((await call("check_flow_done", { token })).json.verdict, "DONE");
    const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "command", cmd: "pytest", exit: 0, out: PASS, passed: 0, url }] });
    assert.equal(rerun.json.results[0].code, "COUNTS_MISMATCH");
    assert.deepEqual(rerun.json.open, ["AC01"]);
    assert.equal((await call("check_flow_done", { token: rerun.json.token })).json.verdict, "NOT_DONE");
  }
});

test("review 2: recognized zero-pass command reruns withdraw acceptance before optional URL validation", async () => {
  for (const url of [undefined, "not-a-url"]) {
    let token = await contract([{ text: "checks pass", proof: "command" }]);
    token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "command", cmd: "make check", exit: 0 }] })).json.token;
    assert.equal((await call("check_flow_done", { token })).json.verdict, "DONE");
    const rerun = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "command", cmd: "python -m unittest", exit: 0, out: "Ran 3 tests in 0.001s\n\nOK (skipped=3)", url }] });
    assert.equal(rerun.json.results[0].code, "NO_TESTS_RAN");
    assert.deepEqual(rerun.json.open, ["AC01"]);
    assert.equal((await call("check_flow_done", { token: rerun.json.token })).json.verdict, "NOT_DONE");
    const recovered = await call("check_flow_evidence", { token: rerun.json.token, evidence: [{ item: "AC01", kind: "command", cmd: "make check", exit: 0 }] });
    assert.equal((await call("check_flow_done", { token: recovered.json.token })).json.verdict, "DONE");
  }
});

test("delta 3: mixed model inputs preserve each qualified route", () => {
  for (const extra of ["openai/gpt-6-luna", "unknown-model", "gpt-6-luna"]) {
    const out = recommendFlowModel({ task: "writing", have: ["github-copilot/gpt-6.2-sol", extra] }, FRESH) as { shortlist: Array<{ model: string }> };
    assert.ok(out.shortlist.some(e => e.model === "github-copilot/gpt-6.2-sol"));
    assert.ok(!out.shortlist.some(e => e.model === "openai/gpt-6.2-sol"), JSON.stringify(out));
  }
  const both = recommendFlowModel({ task: "writing", have: ["github-copilot/gpt-6.2-sol", "openai/gpt-6.2-sol"] }, FRESH) as { shortlist: Array<{ model: string }> };
  assert.ok(both.shortlist.some(e => e.model === "openai/gpt-6.2-sol"), "an explicitly allowed direct route remains usable");
});

test("delta 5: Go output tails retain successful packages alongside skipped packages", async () => {
  const skipped = "=== RUN   TestOptional\n--- SKIP: TestOptional (0.00s)\nPASS\nok\texample.com/optional\t0.010s";
  assert.deepEqual(parseTestSummary(skipped), { runner: "go", passed: 0, failed: 0 });
  for (const out of [`ok\texample.com/required\t0.100s\n${skipped}`, `${skipped}\nok\texample.com/required\t(cached)`]) {
    assert.deepEqual(parseTestSummary(out), { runner: "go", passed: 1, failed: 0 });
    const token = await contract([{ text: "Go tests pass", proof: "test" }]);
    const checked = await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "go test -v ./...", exit: 0, out }] });
    assert.equal(checked.json.results[0].verdict, "ACCEPTED");
    assert.equal((await call("check_flow_done", { token: checked.json.token })).json.verdict, "DONE");
  }
});

test("an accepted item the agent lists as unchecked after a resume is withdrawn: DONE_WITH_GAPS, not in the proof", async () => {
  let token = await contract([{ text: "pytest passes", proof: "test" }, { text: "export has every order", proof: "command" }]);
  token = (await call("check_flow_evidence", { token, evidence: [
    { item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS },
    { item: "AC02", kind: "command", cmd: "export-orders --all", exit: 0, out: "wrote orders.csv", expected: 240, received: 240 },
  ] })).json.token;
  assert.equal((await call("check_flow_done", { token })).json.verdict, "DONE");
  const done = await call("check_flow_done", { token, unchecked: [{ item: "AC02", reason: "resumed session: orders.csv is gone, only a summary remains" }] });
  assert.equal(done.json.verdict, "DONE_WITH_GAPS");
  assert.deepEqual(done.json.unchecked, ["AC02"]);
  const handoff = await call("draft_flow_handoff", { receipt: done.json.receipt });
  const proof = String(handoff.json.markdown).split("## Not checked")[0] ?? "";
  assert.doesNotMatch(proof, /AC02/);
});

test("review of #165: a blank-padded short reason is refused, and a withdrawal survives resume via the new token", async () => {
  let token = await contract([{ text: "pytest passes", proof: "test" }]);
  token = (await call("check_flow_evidence", { token, evidence: [{ item: "AC01", kind: "test", cmd: "pytest", exit: 0, out: PASS }] })).json.token;
  const short = await call("check_flow_done", { token, unchecked: [{ item: "AC01", reason: "log gone  " }] });
  assert.equal(short.isError, true);
  const done = await call("check_flow_done", { token, unchecked: [{ item: "AC01", reason: "resumed: the pytest log is gone" }] });
  assert.equal(done.json.verdict, "DONE_WITH_GAPS");
  assert.equal((await call("check_flow_done", { token: done.json.token })).json.verdict, "NOT_DONE");
});
