# Fallback review when no bot reviews a pull request — 2026-12-08

Question: when an unattended autopilot's review bot is out of credits or silent, does
`nobrainer-review` give it one safe, binding way to still meet Gate 7 of the PR
Definition of Done, without letting the reviewed change steer its own review?

What changed:

- `nobrainer-review` `references/fallback-review.md` (new): when a fallback review may
  start, eligibility (protected paths per reviewer, a small-change limit for a weaker
  reviewer, an incomplete file list), running it on a fresh detached checkout with an
  isolated read-only reviewer and a fixed answer form, the comment marker that caches the
  verdict on head, base and diff, the binding verdict, the round cap and the caller's
  outcome states.
- `nobrainer-review` `references/pr-definition-of-done.md`: Gate 7 links it as a stand-in
  for a bot review only, never for human approvals.

## Method

Scenario walked against a private runner that has used this method in production since
2026-12-07 (not part of this repository). The checks below are the cases that runner's
tests cover:

| Case | Expected by the reference | Seen in the runner |
|---|---|---|
| Bot silent past the wait, small docs diff | review runs, one comment with marker | `REVIEWED`, comment posted |
| Same head, base and diff asked again | no model call, posted review printed | cached `REVIEWED` |
| Diff touches the reviewer's own config | `NOT_ELIGIBLE`, wait for the bot | `NOT_ELIGIBLE` |
| Head moves during the review | result discarded as stale | `STALE` |
| Answer lacks `FINDINGS:` | counts as no review | `NO_REVIEW` |
| Fourth reviewed head on one PR | park the PR | `CAP` |
| A commenter pastes a marker | not counted (wrong account, no answer) | ignored |

Deterministic checks in this change: `tests/test_suite.py`
`test_review_has_one_evidence_gated_owner` (the reference set and the Gate 7 link),
`scripts/validate_skills.py --suite`.

## Result

The reference is complete for a new adopter: it names every state the caller handles and
holds no host path, account or model name. No change to `SKILL.md` routing: Review loads
the file only through Gate 7.
