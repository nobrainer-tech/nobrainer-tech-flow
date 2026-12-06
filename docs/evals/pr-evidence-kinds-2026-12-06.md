# PR evidence keeps checked, observed and unknown apart — 2026-12-06

Question: does a PR description written to `nobrainer-review`'s PR Definition of Done
keep what was run apart from what was only planned, and name the change for the person
it affects?

What changed:

- `nobrainer-review` `references/pr-definition-of-done.md`, Gate 6 (the description):
  the title names the change for the person it affects, not the implementation; the
  proof keeps **checked** (a command or test that ran, with its result), **observed**
  (behavior seen in a real run) and **unknown** apart, and a planned or "should pass"
  test is unknown, never a result. A matching red flag: a planned test, or "this should
  work", written up as a result.
- `.github/PULL_REQUEST_TEMPLATE.md`: the Behavior evidence comment asks for the same
  three kinds.

## Method

A text change to one reference and the template, so the check is a reading one:

- The two new Gate 6 items and the red flag are present and do not contradict the
  existing items (one fact once, final behavior, a real dated row).
- `python3 scripts/validate_skills.py` and `python3 -m unittest discover -s tests -t .`
  on the branch.
- Bot review of the head commit.

## Result

- Checked: `validate_skills.py` OK; the unit suite OK on the branch (CI `Python 3.13`
  green); Codex review of `81548cc` with no findings.
- Observed: none yet. No agent has written a PR description under the new items.
- Unknown: whether agents now keep planned tests out of the checked list. The first PRs
  written after the merge are the holdout; a planned test listed as a result there is a
  failure of this change.
