# Issue labels and one area per PR — 2026-12-07

Changed skill: `skills/nobrainer-tech-flow` (`scripts/flow_queue.py`, `scripts/flow_labels.py`,
`scripts/autopilot_bundle.py`, `scripts/flow_autopilot.py`, `scripts/flow_merge.py`,
`references/issue-labels.md`, `references/issue-autopilot.md`).

## Scenario

An autopilot with a queue of ready issues took one issue per branch and per PR. Several issues
of the same area touched the same files, so each PR repeated the same reading, checks and
review rounds, and later PRs conflicted with earlier ones. Issues also had no common labels for
who raised them or what kind of change they were, so a queue could not group or route them
without reading every issue.

## Change

- Four standard labels on every issue: `source:`, `type:`, `prio:P0`-`P3` and `area:<slug>`.
  `flow_labels.py sync` creates them in the origin repository; `audit` lists open issues that
  lack exactly one valid label per dimension.
- `flow_queue.py next` bundles the lead issue with up to five more ready issues of its area by
  default (`--bundle`), never across areas, and leaves out issues another open PR already closes.
  If the open-PR list cannot be read, it does not bundle.
- The unattended runner keeps every bundled item honest: members carry their lead, a failed
  claim release waits as `CLAIM_RELEASE_PENDING` and is retried on its own, a dropped item waits
  for a later run, a blocked lead keeps its members out, and a PR is merged only when it still
  closes or names every member; a merged PR that missed a member releases it and removes the
  runner's review marker, so the queue offers it again.
- A PR covers an issue only when GitHub links it as closed in the PR's own repository; a
  same-numbered issue in another repository does not count. A bundle holds at most ten issues,
  GitHub's limit per PR.

## Check

Deterministic suite only: `python3 -m unittest discover -s tests` (974 tests) and
`scripts/validate_skills.py`. New cases in `tests/test_issue_labels_bundles.py` and
`tests/test_bundle_runner_safety.py` cover label sync and audit, area bundling, the open-PR
exclusion, failed and retried releases, a lead that holds a member, a PR that drops a member
before and after merge, and a blocked lead.

## Limits

No live agent run: the runner was exercised against the fake `gh` and fake agent in the test
harness, not against a real repository and model. Whether bundling lowers token cost or review
rounds in practice is not measured here. A PR into a non-default branch gets no closing links
from GitHub, so the runner leaves it in review for a person instead of merging.
