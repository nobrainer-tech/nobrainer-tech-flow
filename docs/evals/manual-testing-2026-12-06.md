# Manual exploratory testing method in nobrainer-browser — 2026-12-06

Question: can a scheduled tester that tests a live site like a buyer load one shared
method instead of carrying a long prompt per project, without a new skill?

What changed:

- `nobrainer-browser` gains `references/manual-testing.md`: inputs and forbidden
  actions, paths planned from the site's own docs, a walk at desktop and 375 px phone
  widths, a break-it pass, confirmation in a second run before filing, deduplication
  against open issues, one issue per problem with the bug-report fields (`ENV:`,
  Steps to reproduce, Current/Expected behavior, Evidence) and a run report.
- `nobrainer-browser` SKILL.md routes "test a live site like a buyer, an exploratory or
  scheduled tester pass" to it, in the route table and in the description.
- The portfolio stays at eighteen skills: the boundary (rendered-site testing) is
  already owned by `nobrainer-browser`.

## Method

A text change to one skill, so the check is a reading one plus the deterministic gates:

- The reference is client-neutral: no project, account, host or user detail; it names
  no specific browser tool and defers the route to the SKILL.md table.
- The bug-report fields match `nobrainer-writing`'s brief artifacts (`ENV:` with Name,
  URL, User and optional Build/client; no guessed root cause or workaround).
- `python3 scripts/validate_skills.py`, `--suite` and the unit suite on the branch.
- Bot review of the head commit.

## Result

- Checked: see the pull request's Evidence section for the command results on the head.
- Observed: none yet. No scheduled tester has run with this reference.
- Unknown: whether testers now confirm in a second run and deduplicate before filing.
  The first scheduled tester runs after the merge are the holdout; a problem filed
  after one sighting, or a duplicate of an open issue, is a failure of this change.
