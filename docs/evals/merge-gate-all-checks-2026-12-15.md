# Merge gate: every check on the head, not only required ones — 2026-12-15

Skill: `skills/nobrainer-tech-flow` (`scripts/flow_merge.py`, new `scripts/flow_checks.py`,
`references/config.md#merging`).

Question (issue #295): can `flow_merge.py check` report `MERGE_READY` while a check on the
head failed?

Yes, on `main`. nobrainer-tech/nobrainer-harness#1230 (head 78eb66f) has no required checks.
Its only CI job was cancelled after "841 passed; 0 failed", GitHub reported the merge state
`UNSTABLE`, which the gate accepts, and the gate printed `MERGE_READY`.

What changed:

- `FIELDS` also reads `statusCheckRollup`, so `flow_merge.py check`, the merge hook
  (`flow_gates.py`) and the autopilot all see every check on the head.
- `flow_checks.check_blockers()` holds the merge on a check run that is not `SUCCESS`,
  `NEUTRAL` or `SKIPPED`, on one still running, and on a status context that is not
  `SUCCESS`. CodeRabbit's "Review skipped" is a `NEUTRAL` check run (seen on harness
  #1227, #1230, #1232) and passes. A pending CodeRabbit check is not waited for (owner,
  2026-12-07); a failed one still blocks.
- Checks that share a workflow and name stay independent (matrix jobs can share a display
  name) unless they come from different workflow runs, read from `detailsUrl`: then only the
  newest run counts, as when a job is re-dispatched to another runner. A check whose run
  cannot be read is never dropped, so a doubt holds the merge.

## Scenarios (`tests/test_flow_merge_checks.py`)

1. Merge state `UNSTABLE`, `check` cancelled, CodeRabbit neutral: not ready, "check
   (cancelled)". On `main`: ready.
2. Failure, timed out, startup failure, a status context in error or failure: each blocks.
3. A check run in progress or a pending status context blocks, also under `CLEAN`.
4. Success, neutral, skipped and a successful status context together: ready.
5. CodeRabbit in progress: ready; CodeRabbit failed: blocks.
6. A cancelled run 100 and a successful run 101 of the same check, in either order: ready;
   an older successful run 99 does not hide the cancelled run 100.
7. Two jobs named `test` in one run, one failed and one passed, in either order: blocks
   (Codex review of #296: the first version kept only the latest start and passed).
8. A cancelled check with no run URL next to a passing one: blocks.
9. No checks, or no rollup at all: this rule adds nothing.
10. Holdout: `tests/test_flow_merge.py`, `tests/test_flow_autopilot.py` and
    `tests/test_safety_gates.py` pass unchanged.
