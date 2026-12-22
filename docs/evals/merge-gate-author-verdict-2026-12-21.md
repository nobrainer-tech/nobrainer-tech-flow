# Merge gate: a review of the head, or the author's verdict on it — 2026-12-21

Skills: `skills/nobrainer-tech-flow` (`scripts/flow_merge.py`, new `scripts/flow_reviews.py`,
`references/config.md#merging`), `skills/nobrainer-review` (`references/fallback-review.md`).

Question (issue #299): after a review bot's findings are fixed, does the gate know whether the
fixed head was reviewed?

No, on `main`. The issue assumed the gate already wanted a review of the exact head. It did not:
with a review of an older head, resolved threads, green checks and a DoD `PASS`, it printed
`MERGE_READY` for a head nobody had looked at. So the change adds the requirement and the
author's verdict that can meet it.

## Scenarios (`tests/test_flow_reviews.py`)

1. Codex reviewed the previous head and the author posted finding lines with
   `DECISION: PUBLISH`, with the full or short SHA of the head: ready, and the output lists the lines.
2. The same comment from someone else, from an author without write access, or posted before the
   review: not ready. With no automatic review at all it changes nothing.
3. A verdict that names no commit, or another one: not ready. A comment's time cannot prove which
   head was pushed when it was written.
4. `RE_REVIEW`, no decision, or a `RE_REVIEW` after a `PUBLISH`: not ready until the head is reviewed.
5. Three reviewed heads and no cover: not ready, and the reason tells the author not to start a
   fourth round.
6. A Codex state comment, which Codex edits in place, counts at its last edit, not its creation.
7. A marked fallback review counts only from a repository writer; `changes` wins over `approve`.
8. A clean merge of the base keeps the review; a merge that carries another edit, or that merges
   a branch other than the base, does not.
9. Holdout: `tests/test_flow_merge.py`, `tests/test_flow_merge_checks.py`,
   `tests/test_flow_autopilot.py` and `tests/test_safety_gates.py` pass unchanged.

## Limits

- A repository where no automatic reviewer ever ran on the PR is not held by this rule, as before.
- The base-merge check needs the commits in the local checkout and Git 2.38 or newer
  (`merge-tree --write-tree`); otherwise the head needs a review or a verdict.
- The gate reads who wrote a comment, not whether a writer edited it later.
