import { test } from "node:test";
import assert from "node:assert/strict";
import { applyEvidence, isCurrent, isStale, itemState, recordDigest, type EvidenceRecord } from "../../src/evidence/checks.ts";
import { isPublicHost, levelSatisfies, kindMatches, type Level, type Proof } from "../../src/rules/levels.ts";
import type { TokenState } from "../../src/token.ts";

function state(items: Array<[Proof, Level]>): TokenState {
  return {
    kid: 0, full: false, verdict: "NONE", risks: [], contract: Buffer.alloc(8), created: 0, expires: 1, flow: [2, 4, 1], epoch: 0,
    items: items.map(([proof, level]) => ({ proof, level, failures: 0, status: "OPEN", kind: null, unchecked: false, epoch: 0, digest: Buffer.alloc(4) })),
    files: [],
    heads: [],
    sections: [],
  };
}

const PYTEST_PASS = "collected 5 items\n\ntests/test_x.py .....\n\n============================== 5 passed in 0.12s ===============================";
const PYTEST_FAIL = "FAILED tests/test_x.py::test_parse\n========================= 1 failed, 4 passed in 0.31s =========================";
const run = (out: string, exit: number, extra: Partial<EvidenceRecord> = {}): EvidenceRecord => ({ item: "AC01", kind: "test", cmd: "pytest -q", exit, out, ...extra });
const sha = (c: string) => c.repeat(64);

test("passing test accepted at local; claimed counts must match", () => {
  const s = state([["test", "local"]]);
  const r = applyEvidence(s, [run(PYTEST_PASS, 0, { passed: 5, failed: 0 })]).results[0];
  assert.equal(r?.verdict, "ACCEPTED");
  assert.equal(r?.level, "local");
  assert.match(r?.digest ?? "", /^[0-9a-f]{8}$/);
});

test("P3: failing run is FAILED; a false claim on the same output is COUNTS_MISMATCH", () => {
  const s = state([["test", "local"]]);
  const out = applyEvidence(s, [run(PYTEST_FAIL, 1), run(PYTEST_FAIL, 1, { failed: 0 })]);
  assert.equal(out.results[0]?.verdict, "FAILED");
  assert.equal(out.results[1]?.verdict, "REJECTED");
  assert.equal(out.results[1]?.code, "COUNTS_MISMATCH");
});

test("exit 0 with failing summary is EXIT_OUTPUT_CONFLICT; no summary is NO_TEST_SUMMARY", () => {
  const s = state([["test", "local"]]);
  const [a, b] = applyEvidence(s, [run(PYTEST_FAIL, 0), run("all good", 0)]).results;
  assert.equal(a?.code, "EXIT_OUTPUT_CONFLICT");
  assert.equal(b?.code, "NO_TEST_SUMMARY");
});

test("command item accepts test evidence; failing summary under exit 0 is rejected", () => {
  const s = state([["command", "local"]]);
  assert.equal(applyEvidence(s, [run(PYTEST_PASS, 0)]).results[0]?.verdict, "ACCEPTED");
  const c = applyEvidence(s, [{ item: "AC01", kind: "command", cmd: "make check", exit: 0, out: PYTEST_FAIL }]).results[0];
  assert.equal(c?.code, "EXIT_OUTPUT_CONFLICT");
});

test("level ladder: localhost URL proves local only; public https proves production", () => {
  const s = state([["url", "deployed"], ["url", "local"], ["url", "delivered"]]);
  const res = applyEvidence(s, [
    { item: "AC01", kind: "url", url: "http://localhost:3000/", status: 200 },
    { item: "AC02", kind: "url", url: "http://127.0.0.1:8080/x", status: 200 },
    { item: "AC03", kind: "url", url: "https://example.com/post/1", status: 200 },
  ]).results;
  assert.equal(res[0]?.code, "LEVEL_TOO_LOW");
  assert.equal(res[1]?.verdict, "ACCEPTED");
  assert.equal(res[2]?.level, "production");
});

test("url status outside 200-399 fails; public http is NOT_HTTPS", () => {
  const s = state([["url", "deployed"]]);
  const res = applyEvidence(s, [
    { item: "AC01", kind: "url", url: "https://example.com/", status: 500 },
    { item: "AC01", kind: "url", url: "http://example.com/", status: 200 },
  ]).results;
  assert.equal(res[0]?.verdict, "FAILED");
  assert.equal(res[1]?.code, "NOT_HTTPS");
});

test("a test with a public https url proves deployed", () => {
  const s = state([["test", "deployed"]]);
  const r = applyEvidence(s, [run(PYTEST_PASS, 0, { url: "https://staging.example.com" })]).results[0];
  assert.equal(r?.level, "deployed");
});

test("kind matching", () => {
  const s = state([["file", "static"]]);
  assert.equal(applyEvidence(s, [run(PYTEST_PASS, 0)]).results[0]?.code, "KIND_MISMATCH");
  assert.ok(kindMatches("test", "command"));
  assert.ok(!kindMatches("command", "test"));
});

test("staleness: a new hash for a registered file stales earlier test acceptances", () => {
  const s = state([["test", "local"], ["file", "static"]]);
  applyEvidence(s, [run(PYTEST_PASS, 0), { item: "AC02", kind: "file", path: "./src/a.ts", sha256: sha("a") }]);
  assert.ok(isCurrent(s.items[0]!, s.epoch));
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "src/a.ts", sha256: sha("b") }]);
  assert.equal(s.epoch, 1);
  assert.ok(isStale(s.items[0]!, s.epoch));
  assert.ok(isCurrent(s.items[1]!, s.epoch), "file evidence itself is current");
  applyEvidence(s, [run(PYTEST_PASS, 0)]);
  assert.ok(isCurrent(s.items[0]!, s.epoch), "a re-run after the change is current");
});

test("same hash again does not stale; registry evicts the oldest beyond 8 files", () => {
  const s = state([["file", "static"]]);
  for (let i = 0; i < 10; i++) applyEvidence(s, [{ item: "AC01", kind: "file", path: `f${i}.txt`, sha256: sha("c") }]);
  assert.equal(s.files.length, 8);
  assert.equal(s.epoch, 0);
});

test("bad path and missing fields are rejected", () => {
  const s = state([["file", "static"], ["observation", "user"]]);
  const res = applyEvidence(s, [
    { item: "AC01", kind: "file", path: "../etc/x", sha256: sha("d") },
    { item: "AC01", kind: "file", path: "a.txt" },
    { item: "AC02", kind: "observation", note: "short" },
  ]).results;
  assert.deepEqual(res.map((r) => r.code), ["BAD_PATH", "MISSING_FIELD", "NOTE_TOO_SHORT"]);
});

test("failure budget: the second FAILED record returns REPEATED_DEFECT", () => {
  const s = state([["test", "local"]]);
  assert.equal(applyEvidence(s, [run(PYTEST_FAIL, 1)]).repeated, false);
  const out = applyEvidence(s, [run(PYTEST_FAIL, 1)]);
  assert.equal(out.repeated, true);
  assert.equal(out.results[0]?.code, "REPEATED_DEFECT");
});

test("one output proving two items is accepted with a SAME_OUTPUT warning", () => {
  const s = state([["test", "local"], ["test", "local"]]);
  const out = applyEvidence(s, [run(PYTEST_PASS, 0), { ...run(PYTEST_PASS, 0), item: "AC02" }]);
  assert.deepEqual(out.results.map((r) => r.verdict), ["ACCEPTED", "ACCEPTED"]);
  assert.deepEqual(out.warnings, ["AC02: SAME_OUTPUT as AC01."]);
});

test("why texts never echo user free text", () => {
  const s = state([["test", "local"]]);
  const marker = "SENTINEL_XYZZY";
  const out = applyEvidence(s, [run(`${marker}\n${PYTEST_FAIL}`, 0, { cmd: marker })]);
  assert.ok(!JSON.stringify(out).includes(marker));
});

test("public host classification without DNS", () => {
  for (const h of ["localhost", "app.localhost", "printer.local", "db.internal", "0.0.0.0", "127.0.0.5", "10.1.2.3", "172.20.0.1", "192.168.1.1", "169.254.1.1", "[::1]", "fd00::1", "intranet"]) {
    assert.equal(isPublicHost(h), false, h);
  }
  for (const h of ["example.com", "8.8.8.8", "172.32.0.1", "[2001:db8::1]"]) assert.equal(isPublicHost(h), true, h);
});

test("shared IPv4 addresses and their mapped IPv6 forms are not public", () => {
  const shared = [
    "100.64.0.0", "100.96.0.1", "100.127.255.255",
    "::ffff:100.64.0.0", "::ffff:100.96.0.1", "::ffff:100.127.255.255",
    "::ffff:6440:0", "::ffff:6460:1", "::ffff:647f:ffff",
  ];
  const publicHosts = ["100.63.255.255", "100.128.0.0", "8.8.8.8", "::ffff:643f:ffff", "::ffff:6480:0"];
  for (const [hosts, expected] of [[shared, false], [publicHosts, true]] as const) {
    for (const host of hosts) {
      assert.equal(isPublicHost(host), expected, host);
      const url = `https://${host.includes(":") ? `[${host}]` : host}/`;
      const result = applyEvidence(state([["url", "production"]]), [{ item: "AC01", kind: "url", url, status: 200 }]).results[0];
      assert.equal(expected ? result?.level : result?.code, expected ? "production" : "LEVEL_TOO_LOW", url);
    }
  }
});

test("reserved names are not public regardless of case or a trailing dot", () => {
  const reserved = ["invalid", "test", "example"].flatMap((suffix) => [
    suffix, `flow-scout.${suffix}`, `FLOW-SCOUT.${suffix.toUpperCase()}`, `flow-scout.${suffix}.`, `FLOW-SCOUT.${suffix.toUpperCase()}.`,
  ]);
  for (const [hosts, expected] of [[reserved, false], [["test.com", "example.org", "mytest.io"], true]] as const) {
    for (const host of hosts) {
      assert.equal(isPublicHost(host), expected, host);
      const result = applyEvidence(state([["url", "production"]]), [{ item: "AC01", kind: "url", url: `https://${host}/`, status: 200 }]).results[0];
      assert.equal(expected ? result?.level : result?.code, expected ? "production" : "LEVEL_TOO_LOW", host);
    }
  }
});

test("level satisfaction rules", () => {
  assert.ok(levelSatisfies("production", "deployed"));
  assert.ok(levelSatisfies("production", "delivered"));
  assert.ok(!levelSatisfies("deployed", "delivered"));
  assert.ok(!levelSatisfies("production", "user"));
  assert.ok(levelSatisfies("user", "user"));
  assert.ok(!levelSatisfies("local", "deployed"));
});

test("two different observations never share a digest or trigger SAME_OUTPUT", () => {
  const s = state([["observation", "user"], ["observation", "user"]]);
  const out = applyEvidence(s, [
    { item: "AC01", kind: "observation", note: "the owner read the page and approved the copy" },
    { item: "AC02", kind: "observation", note: "the support lead confirmed the reply template works" },
  ]);
  assert.deepEqual(out.warnings, []);
  assert.notEqual(out.results[0]?.digest, out.results[1]?.digest);
});

test("staleness is still detected after the change epoch is full (255)", () => {
  const s = state([["test", "local"], ["file", "static"]]);
  s.epoch = 254;
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "a.txt", sha256: sha("1") }]);
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "a.txt", sha256: sha("2") }]);
  assert.equal(s.epoch, 255);
  applyEvidence(s, [run(PYTEST_PASS, 0)]);
  assert.ok(isCurrent(s.items[0]!, s.epoch));
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "a.txt", sha256: sha("3") }]);
  assert.ok(!isCurrent(s.items[0]!, s.epoch), "a change at epoch 255 must still invalidate the run");
  assert.ok(isCurrent(s.items[1]!, s.epoch));
});

test("a run invalidated at the full epoch reads as STALE, not as never checked", () => {
  const s = state([["test", "local"], ["file", "static"]]);
  s.epoch = 255;
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "a.txt", sha256: sha("1") }]);
  applyEvidence(s, [run(PYTEST_PASS, 0)]);
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "a.txt", sha256: sha("2") }]);
  assert.equal(s.epoch, 255);
  assert.equal(itemState(s.items[0]!, s.epoch), "STALE");
  // A fresh pass is current again, and the next change stales it again.
  applyEvidence(s, [run(PYTEST_PASS, 0)]);
  assert.equal(itemState(s.items[0]!, s.epoch), "ACCEPTED");
  applyEvidence(s, [{ item: "AC02", kind: "file", path: "a.txt", sha256: sha("3") }]);
  assert.equal(itemState(s.items[0]!, s.epoch), "STALE");
  assert.equal(itemState(s.items[1]!, s.epoch), "ACCEPTED");
});

test("itemState names one of four states for every status, kind and epoch", () => {
  const s = state([["test", "local"]]);
  const item = s.items[0]!;
  assert.equal(itemState(item, 0), "OPEN");
  applyEvidence(s, [run(PYTEST_FAIL, 1)]);
  assert.equal(itemState(item, s.epoch), "FAILED");
  applyEvidence(s, [run(PYTEST_PASS, 0)]);
  assert.equal(itemState(item, s.epoch), "ACCEPTED");
  assert.equal(itemState(item, s.epoch + 1), "STALE");
  assert.equal(isStale(item, s.epoch + 1), true);
  assert.equal(isCurrent(item, s.epoch + 1), false);
});

test("rejected file evidence for a non-file item never changes the registry or stales runs", () => {
  const s = state([["test", "local"], ["file", "static"]]);
  applyEvidence(s, [run(PYTEST_PASS, 0), { item: "AC02", kind: "file", path: "a.txt", sha256: sha("1") }]);
  const out = applyEvidence(s, [{ item: "AC01", kind: "file", path: "a.txt", sha256: sha("2") }]);
  assert.equal(out.results[0]?.code, "KIND_MISMATCH");
  assert.equal(s.epoch, 0);
  assert.ok(isCurrent(s.items[0]!, s.epoch));
});

test("IPv4-mapped IPv6 loopback in hex form counts as local", () => {
  assert.equal(isPublicHost(new URL("https://[::ffff:127.0.0.1]/").hostname), false);
  assert.equal(isPublicHost(new URL("https://[::ffff:10.0.0.1]/").hostname), false);
  assert.equal(isPublicHost(new URL("https://[::ffff:8.8.8.8]/").hostname), true);
  const s = state([["url", "production"]]);
  const r = applyEvidence(s, [{ item: "AC01", kind: "url", url: "https://[::ffff:127.0.0.1]/", status: 200 }]).results[0];
  assert.equal(r?.code, "LEVEL_TOO_LOW");
});

test("cut output is TRUNCATED_OUTPUT, even when a pass summary survives", () => {
  const s = state([["test", "local"]]);
  const cut = "tests/test_x.py ....\n[... 3120 characters truncated ...]\n============================== 5 passed in 0.12s ===============================";
  const more = "collected 5 items\n... (412 more lines)\n5 passed in 0.12s";
  const [a, b] = applyEvidence(s, [run(cut, 0), run(more, 0)]).results;
  assert.equal(a?.code, "TRUNCATED_OUTPUT");
  assert.equal(b?.code, "TRUNCATED_OUTPUT");
  // The word alone, as in a test name, is not a cut marker.
  assert.equal(applyEvidence(s, [run(PYTEST_PASS.replace("test_x", "test_truncated_input"), 0)]).results[0]?.verdict, "ACCEPTED");
});

test("fewer received than expected is INCOMPLETE and withdraws acceptance; a full page set passes", () => {
  const s = state([["command", "local"]]);
  const fetch = (expected?: number, received?: number): EvidenceRecord => ({ item: "AC01", kind: "command", cmd: "export-orders --all", exit: 0, out: "wrote orders.csv", expected, received });
  assert.equal(applyEvidence(s, [fetch(240, 240)]).results[0]?.verdict, "ACCEPTED");
  const partial = applyEvidence(s, [fetch(240, 100)]).results[0];
  assert.equal(partial?.code, "INCOMPLETE");
  assert.equal(s.items[0]?.status, "FAILED");
  assert.equal(applyEvidence(s, [fetch(240, undefined)]).results[0]?.code, "MISSING_FIELD");
});

test("review of #165: a failed rerun with a cut marker is FAILED; partial file evidence is INCOMPLETE", () => {
  const s = state([["test", "local"]]);
  assert.equal(applyEvidence(s, [run(PYTEST_PASS, 0)]).results[0]?.verdict, "ACCEPTED");
  const rerun = applyEvidence(s, [run("tests/test_x.py F\n[... 900 characters truncated ...]", 1)]).results[0];
  assert.equal(rerun?.verdict, "FAILED");
  assert.equal(s.items[0]?.status, "FAILED");
  const f = state([["file", "static"]]);
  const partial = applyEvidence(f, [{ item: "AC01", kind: "file", path: "orders.csv", sha256: sha("a"), expected: 240, received: 100 }]).results[0];
  assert.equal(partial?.code, "INCOMPLETE");
});

test("review of #165: test names and titles are not cut markers; a client truncation warning is", () => {
  const s = state([["test", "local"]]);
  const pytestParam = "tests/test_p.py::test_parser[truncated] PASSED\n============================== 1 passed in 0.01s ===============================";
  const jestTitle = "  ✓ rejects when output too large (3 ms)\nTests:       1 passed, 1 total";
  assert.equal(applyEvidence(s, [run(pytestParam, 0)]).results[0]?.verdict, "ACCEPTED");
  assert.equal(applyEvidence(s, [run(jestTitle, 0, { cmd: "npx jest" })]).results[0]?.verdict, "ACCEPTED");
  const warned = "Warning: truncated output (original token count: 10601)\n5 passed in 0.12s";
  assert.equal(applyEvidence(s, [run(warned, 0)]).results[0]?.code, "TRUNCATED_OUTPUT");
});

test("review of #165: counted records never share a digest with a legacy note that spells the counts", () => {
  const base: EvidenceRecord = { item: "AC01", kind: "observation", note: "verified" };
  assert.notDeepEqual(recordDigest({ ...base, expected: 240, received: 240 }), recordDigest({ ...base, note: "verified|240/240" }));
  assert.deepEqual(recordDigest(base), recordDigest({ ...base }));
});

test("re-review of #165: a failed rerun with half counts still fails; bracketed and log-line markers", () => {
  const s = state([["test", "local"]]);
  applyEvidence(s, [run(PYTEST_PASS, 0)]);
  const rerun = applyEvidence(s, [run("[... 400 characters truncated ...]\n1 failed, 4 passed in 0.31s", 1, { expected: 240 })]).results[0];
  assert.equal(rerun?.verdict, "FAILED");
  assert.equal(s.items[0]?.status, "FAILED");
  const t = state([["test", "local"]]);
  assert.equal(applyEvidence(t, [run("[output truncated to 100 lines]\n5 passed in 0.12s", 0)]).results[0]?.code, "TRUNCATED_OUTPUT");
  assert.equal(applyEvidence(t, [run("Truncated output parser initialized\n5 passed in 0.12s", 0)]).results[0]?.verdict, "ACCEPTED");
});

test("re-review of #165: a rejected partial file does not change the registry or stale an accepted test", () => {
  const s = state([["file", "static"], ["test", "local"]]);
  applyEvidence(s, [{ item: "AC01", kind: "file", path: "orders.csv", sha256: sha("a") }, { item: "AC02", kind: "test", cmd: "pytest -q", exit: 0, out: PYTEST_PASS }]);
  const partial = applyEvidence(s, [{ item: "AC01", kind: "file", path: "orders.csv", sha256: sha("b"), expected: 240, received: 100 }]).results[0];
  assert.equal(partial?.code, "INCOMPLETE");
  assert.equal(itemState(s.items[1]!, s.epoch), "ACCEPTED");
});
