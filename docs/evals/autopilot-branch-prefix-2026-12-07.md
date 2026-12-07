# Autopilot branch prefix — 2026-12-07

Question (issue #232): can the `nobrainer-tech-flow` autopilot open pull requests that a
repository's branch rules accept when only some branches may merge into the base, for
example a rule that lets only `release/*` reach `main`?

Seen in a private repository on 2026-12-07: two autopilot pull requests from
`autopilot/<id>` failed the repository's release-lane check on their first run and were
recreated by hand from `release/*` branches. Until then the finished work stayed red.

What changed:

- `.nobrainer/flow.json` gains `autopilot.branch_prefix` (default `autopilot/`).
  `flow_config.py` validates it: it starts with a letter or digit and holds up to 60
  letters, digits, `_`, `-` or single `/`, so no `..`, `.lock` or space can reach Git.
  `schemas/flow.schema.json` documents the same rule.
- A v2 file written before this section loads with the default prefix, as early v2 files
  already do for `context.large_task_window_tokens`. Existing projects need no migration.
- `flow_autopilot.py` names the branch `<prefix><id>`; the worktree stays
  `.claude/worktrees/autopilot-<id>`. `--execute` refuses an item whose branch would be
  the base branch: the item becomes `ERROR`, its claim is released and nothing is pushed.
- `references/issue-autopilot.md`, `references/tools.md` and `references/config.md`
  describe the setting.
- `decision_config.read()` reads through `flow_config.load()`, so the backfill also
  reaches the optional-decisions profile.

## Scenarios

1. Prefix `release/autopilot-`, issue 5 (`tests/test_flow_autopilot.py`). Expected: the
   pushed branch is `release/autopilot-5`, the pull request is created from it, and the
   worktree is still `autopilot-5`.
2. Base branch `release/autopilot-6` with the same prefix, issue 6. Expected:
   `ITEM 6: ERROR` with "push to the base branch release/autopilot-6", and no such branch
   on the remote.
3. No setting. Expected: unchanged behaviour; the existing autopilot tests pass and
   `autopilot/5` is still the default branch name (`tests/test_autopilot_review_fixes.py`).
4. A v2 file without the `autopilot` section. Expected: it loads as `V2` with
   `autopilot/`, and `flow_config.py set autopilot.branch_prefix=release/autopilot-`
   saves and reads back (`tests/test_flow_config.py`).
5. Invalid prefixes: empty, with `..`, with a space, with `//`. Expected: each refused
   with a reason.
6. The optional-decisions reader on a saved `jev`/`shadow` profile whose file predates
   the `autopilot` section (Copilot review of `0c6819a`). Expected: `CONFIGURED` with the
   saved profile, the file unchanged. `decision_config.read()` now goes through
   `flow_config.load()` like every other reader; before, it validated the raw file and fell
   back to `core`/`off` (`tests/test_decision_config.py`, fails on `0c6819a`).
7. Holdout, non-trigger: a project that never sets the prefix sees no new question at
   setup and no change in `flow_config.py show` beyond the default section.

## Evidence status

```text
TESTS: scenarios 1-6 in tests/test_flow_autopilot.py, tests/test_flow_config.py,
       tests/test_autopilot_review_fixes.py and tests/test_decision_config.py
REAL_REPOSITORY: not run against the private repository with the release lane; the
       remote branch name and pull request head are checked against a local bare remote
MODEL_RUN: NONE (the change is in the deterministic runner, not in skill wording)
```
