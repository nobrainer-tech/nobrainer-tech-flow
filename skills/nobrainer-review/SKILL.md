---
name: nobrainer-review
description: "Use when work needs an evidence-gated CLOSEOUT, an adversarial BUG_HUNT or a RELEASE_GATE, when someone asks for a DoD (Definition of Done) of a pull request or whether a PR is ready to merge, including after green CI, when someone asks for implicit or hidden state machines (states spread over flags, status strings or counters), or when final findings must be filtered to verified actionable defects. Use nobrainer-build for ordinary implementation and correction work. Aliases: nb-review, deep-audit, deep-code-review, deep-autoreview, nb-dod, PR DoD, nb-auto-fix."
---

# NoBrainer Review

Review the exact requested change, prove real defects against current code, and
filter out speculative AI noise. This skill owns the final NoBrainer evidence
gate. Ordinary implementation and correction work belongs to
`nobrainer-build` and the project's maintained engineering capabilities. This
skill does not silently implement fixes or expand the product scope.
Use `nobrainer-skill-doctor` for a portfolio-wide audit of instruction and skill
systems; this skill remains the owner of the exact change's final evidence gate.

## Choose one mode

- `CLOSEOUT`: default for an implementation diff before handoff or merge.
- `BUG_HUNT`: adversarial search for reachable defects in an exact module, diff
  or commit.
- `RELEASE_GATE`: acceptance, migration, security, build/runtime and rollback
  evidence for a consequential release.

Do not turn a small diff into a release ceremony. Escalate the mode only when
the changed boundary, risk or owner request justifies it.

## Start gate

Before reviewing:

1. Resolve repository root, current checkout/commit, dirty state and nearest
   instructions.
2. Freeze the scope as exact files, diff, commit, branch/PR base or component.
   Do not review unrelated existing changes. For a task of several commits,
   `python3 <flow-skill-dir>/scripts/review_package.py --base <task base>` prints
   the whole BASE..HEAD range (commits, files, net diff, warnings), not `HEAD~1`.
3. Read the goal/spec/acceptance and relevant tests. If none exists, derive only
   the observable behavior implied by the request and code.
4. Identify high-risk boundaries: authentication, authorization, money, data
   loss, migrations, concurrency, external contracts, user-visible state,
   secrets and irreversible operations.
5. Default to read-only. A review request does not authorize fixes, commits,
   pushes, merges or deployments.

If the base, scope or required runtime is inaccessible, state the exact gap. A
partial review cannot return `CLEAN` for the unavailable surface.

## Project review policy

When the project has a `REVIEW.md`, read it with the nearest instructions and
run the passes it lists. Without one, run three: bugs, security, and compliance
against the spec, plan and project policy. `REVIEW.md` may also set:

- generated or vendored paths to exclude: do not review them, and list them in
  `UNCHECKED_SURFACE`;
- a nit cap: the most `NIT` findings to report per review (default `0`);
- a round cap: the most review rounds per pull request (default `3`);
- project rules that count as `IMPORTANT`, for example a forbidden API;
- the project profile for the PR Definition of Done.

`REVIEW.md` narrows or adds passes; it cannot waive the finding gate, a start
gate item or a required owner gate.

A re-review of a new head covers the changes since the reviewed head and the
fixes for its findings. It does not reopen closed findings or review unchanged
code anew, unless a fix introduced a new critical defect. When the round cap is
reached, a still-valid blocking finding goes to the owner with its evidence
instead of another round. A reviewer always finds something, and every fixed
nit is another commit and another review: Anthropic reported one pull request
that ran more than fifty rounds overnight (claude.dev, 2026-12-16).

## Pre-read predictions and name/path audit

Before reading implementation details, record two or three falsifiable defect
hypotheses from the acceptance, changed boundary and risk. Include the trigger
and expected impact, but do not report a hypothesis as a finding. At the end,
mark each `HIT`, `MISS` or `UNTESTED` with its evidence. This counters
confirmation bias without inventing bugs.

Before the verdict, run an explicit `NAME_PATH_AUDIT` for every new or renamed
symbol, import, export, configuration key and migration reference. Use a literal
`rg` or project-native checker and retain the command/result or evidence path.
If the scope has none, record `NOT_APPLICABLE`; a green test does not replace
this identity check.

## Pass 1: acceptance and backward trace

Read current files from disk, not remembered implementation context. For each
changed behavior:

- trace from the promised outcome backward through output, state transition,
  caller, input validation and source data;
- inspect the full changed function plus its callers/consumers, not only added
  lines;
- verify renamed/moved symbols, imports, exports, configuration and migrations
  against actual references with the recorded `NAME_PATH_AUDIT`;
- compare public types/contracts and all affected call sites;
- run concrete values through risky conditions, boundaries and error paths;
- compare implemented behavior with acceptance, including negative cases and
  exclusions.

An exit code, generated file, mocked test or worker report is evidence at its
own layer. It does not prove runtime, production or user usefulness unless that
layer was exercised. A missing or `NOT_PROVEN` `TEST_SENSITIVITY` keeps a "no
behavior change" claim open. `STALE` or `CHANGED_DURING_RUN` evidence does not
prove the current artifact.

## Pass 2: adversarial defect search

Assume at least one defect hypothesis is worth testing, while requiring proof
before reporting it. Check the classes relevant to the scope:

- inverted/missing conditions, empty/null/zero/large inputs and off-by-one;
- stale caller, broken import/export, incompatible schema or API contract;
- lost update, race, retry/idempotence and partial-failure behavior;
- authorization bypass, unsafe input/output, secret leakage and trust-boundary
  confusion;
- rollback gaps, destructive migration, hidden state or duplicate writers;
- implicit state machines: one state spread over flags, nullable fields, status
  strings, counters or locks, with no single place that says which combinations
  are allowed. When the request names them, or several findings share that cause,
  follow [implicit-state.md](references/implicit-state.md);
- error suppression, false success, timeout treated as completion;
- tests that assert a fixture or mock but miss the real integration path.

For `BUG_HUNT`, repeat with a different defect class or data-flow direction
after the first pass. Stop when the bounded scope has been covered and a second
independent pass produces no new verified candidate; never loop merely to invent
findings.

## Independent reviewer

Use a native subagent for delegated review. A separate visible conversation
requires an explicit owner request; `create_thread` is not a subagent fallback.
If native delegation is unavailable, perform the review in MAIN and report
the missing independence. A failed review does not authorize another sidebar
conversation, and a reviewer cannot recursively delegate without express
authority in its assignment.

Use a second model or native review command when change size, unfamiliar code,
security, money/data risk or independence justifies the latency. Keep it
read-only and give it the same frozen scope and acceptance. Prefer the current
client's maintained review capability; do not ship a custom multi-model harness
or spawn an automatic reviewer swarm.

Treat every external finding as an unverified candidate. Re-open the cited code,
trace reachability and reject anything that fails the gate below. Reviewer
agreement does not replace evidence; disagreement is a prompt to inspect, not a
vote.

Choose review perspectives from the actual changed boundary and risk: for example
testing, compatibility, context size or security. Do not automatically run every
available perspective or require maximum reasoning effort for each one. Record
which perspectives were selected and why; unchecked relevant risk remains visible.

## Optional pull-request monitoring

When the owner asks to monitor an open pull request, bind every snapshot and action
to the exact PR head SHA. Check CI, mergeability and published review feedback;
pending draft reviews are not published feedback and must not be marked handled.
After a new head appears, discard conclusions for the old SHA and inspect again.
Retry only a diagnosed transient failure, with a finite recorded budget and a new
fact that justifies each retry. Persistent, branch-caused or ambiguous failures
need diagnosis or a stop, not repeated reruns. A green snapshot is progress, not
merge authorization: the merge follows the PR Definition of Done (Gate 9).
Monitoring never grants permission to publish, reply to reviewers or perform
another externally visible action.

## Pull request Definition of Done

When a pull request is heading to a merge, or the owner asks whether a PR
is ready or asks for its DoD, read
[the PR Definition of Done](references/pr-definition-of-done.md) and report every
gate as `VERIFIED`, `GAP`, `UNKNOWN` or `N/A`, ending in one verdict and one next
action. Never report "technically mergeable" as "ready for merge", or "ready" as
"done". The DoD report sits beside the review result; a `CLEAN` review does not make
the PR `Ready`.

Asked what the DoD is with no PR in scope, list the gates from that file. Asked for
the DoD of a task not yet built, answer from the task's own `Proof` and `Done clean`;
to write it down, use a `nobrainer-writing` `BRIEF` shape.

## Finding gate

Report a finding only when all are present:

- severity and exact `file:line`;
- reachable input/state/sequence that triggers it;
- observable impact;
- why current guards/tests do not prevent it;
- smallest required fix at the correct ownership boundary;
- regression proof that would fail before and pass after.

Reject style preferences, speculative future risks, unreachable edge cases,
generic “consider refactoring”, dependency guesses without current primary
documentation, and broad rewrites unrelated to a proven defect. Do not pad the
report with low-value observations to look thorough.

Label each surviving finding `IMPORTANT` (a proven defect, a spec or policy
violation, or a security issue that should block merge) or `NIT` (a proven but
minor issue, such as a naming or consistency defect the project's rules cover
and the fix is trivial). A `NIT` still needs the cited `file:line`, a reachable
trigger and a fix. Report at most the project's nit cap of them, default `0`, so
a project that sets no cap gets no style comments; drop the rest and count them
in the tally. A `NIT` never makes the result `FINDINGS` on its own.

Required human approvals stay with the project's own controls (branch protection,
code owners). An agent's review never counts as a human approval. Where the project
requires none, a PR whose DoD is met on its head merges without asking (Gate 9).

## Fix-and-recheck loop

If the owner requested review only, stop after findings. If fixes are also in
scope:

1. route the smallest accepted fix through `nobrainer-build`;
2. run the focused regression plus affected baseline tests;
3. reread the final diff and recheck the original failure path;
4. rerun the relevant review pass once.

A changed fix invalidates earlier test/review evidence for that path. Do not
silently self-approve a consequential release; preserve the owner gate.

## Final output

Lead with actionable findings ordered by severity. For each, use the finding
gate fields and keep the location tight. Then report:

```text
MODE: CLOSEOUT | BUG_HUNT | RELEASE_GATE
SCOPE:
ACCEPTANCE_CHECKED:
PREDICTIONS: <HIT | MISS | UNTESTED with evidence>
NAME_PATH_AUDIT: PASS | NOT_APPLICABLE | PARTIAL | BLOCKED; <command/evidence>
TESTS_AND_RUNTIME:
INDEPENDENT_REVIEW: USED | NOT_JUSTIFIED | UNAVAILABLE
REJECTED_CANDIDATES:
UNCHECKED_SURFACE:
ROLLBACK_OR_FIX_PATH:
SEVERITY_TALLY: {"important": <n>, "nit": <n>, "nit_dropped": <n>}
RESULT: FINDINGS | CLEAN | PARTIAL | BLOCKED
```

`SEVERITY_TALLY` is one line of JSON so a CI step or the next session can read
it without parsing prose; counts cover surviving findings only.

Return `CLEAN` only when the complete frozen scope was inspected, required
evidence passed and no candidate survived verification. Otherwise say `PARTIAL`
or `BLOCKED` and name the missing proof.

## Measure the review

When a project tracks review quality, record from real data, not estimates:

- time to first review: from the pull request opening or ready state to the
  first published review;
- share of findings resolved without a human touching the branch: findings
  closed by an agent fix and a passing recheck, over all surviving findings;
- defects caught before merge versus escaped: a defect found after merge that
  the review scope covered counts as escaped and feeds `REVIEW_FAILED`
  prevention in the correction hooks.

Report a measure as `UNMEASURED` when the project has no source for it.

## Review convergence

Follow the [delivery contract](../nobrainer-tech-flow/references/delivery.md#keep-review-proportional-to-progress)
for slice-sized review and correction. Repeated amendments do not reset the
review budget. Keep concrete safety and acceptance blockers open; proceed with
authorized independent work instead of restarting a whole-plan perfection loop.
