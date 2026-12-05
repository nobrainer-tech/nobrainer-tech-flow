# Merge when the DoD is met; priority and area bundling — 2026-12-05

Two questions:

1. Agents kept stopping every finished pull request with "merging waits for your
   approval". Does Flow now merge a PR without asking once its definition of done is met
   on the head commit, while a project or a user can still switch that off?
2. Does the queue read an area next to the priority and bundle open items of one area,
   and only one area, into one PR?

What changed:

- `nobrainer-tech-flow` `scripts/flow_merge.py` (new): `check [PR] [-R owner/name]`
  prints `MERGE_READY`, `MERGE_NOT_READY: <reasons>` or `MERGE_UNKNOWN`. Ready means a DoD
  `PASS` recorded for the head commit and nothing else, criteria that still read as they
  did when checked, the PR open, not a draft, mergeable with green required checks, no
  pending requested review or change request, and every thread resolved.
- `scripts/flow_config.py`: `pr.auto_merge` defaults to `true`; `scripts/flow_init.py`
  asks with that default and needs no consent for it.
- `scripts/consent_store.py` `merge_policy`: a recorded `allow` (explicit), a recorded
  `deny`, `NOBRAINER_FLOW_AUTO_MERGE=off`, the project switch, then the default.
- `scripts/flow_gates.py`: the merge gate runs `flow_merge.py`'s readiness for
  `gh pr merge` and names what is missing instead of asking a person.
- `scripts/flow_autopilot.py`: merges a passing item by default, and holds it as
  `AWAITING_REVIEW` while GitHub still waits for a review or a thread; every later run
  checks it again without rerunning the agent.
- `scripts/flow_dod.py`: stores a task file's path so the merge check can read its DoD
  again, and whether the tree was clean (`--allow-dirty` passes do not count for a merge).
- `scripts/flow_queue.py`: `area:<name>` labels and `AREA:` task-file lines, `prio:P0` and
  `priority: P2` forms, `next --bundle N`, and labels taken back when a bundle claim fails.
- References and instructions that called a merge an owner gate: `nobrainer-tech-flow`
  (`SKILL.md`, `config.md` Merging section, `init.md`, `issue-autopilot.md`, `routines.md`,
  `tools.md`, `worktrees.md`, `setup.md`, `closing-the-loop.md`), `nobrainer-review`
  (`SKILL.md`, PR Definition of Done Gate 9), `nobrainer-build`, `nobrainer-sessions`,
  root `AGENTS.md` and `CLAUDE.md`, `adapters/claude-code/hooks.md`, the PR template and
  contributor docs. Tags, releases, publishing, production deploys, spending,
  credentials and destructive operations keep their own gates.

## Method

Unit and runner tests with `gh` faked and the consent folder in a temporary directory:

- `tests/test_flow_merge.py`: the policy order (default, project off, user off, deny for
  one base, explicit allow); readiness with no verdict, an older commit's verdict, a
  failing verdict, an edited DoD and an unreadable DoD source; each GitHub blocker (merge
  state, draft, pending review, change request, closed, unresolved or unreadable
  threads); the hook letting a merge through only when ready, and asking for the user's
  word when switched off.
- `tests/test_flow_autopilot.py`: a passing item merges by default; an unresolved
  thread holds it as `AWAITING_REVIEW` with the reason, the next run rechecks it without
  the agent, and it merges once the thread is resolved; a recorded deny leaves it
  `READY_TO_MERGE`.
- `tests/test_flow_queue_area.py`: area from labels and task files, priority forms, a
  bundle of one area only, no bundle without an area or without `--bundle`, the bundle
  claimed with the item, and labels taken back after a failed claim.
- Existing tests that assumed merging was off by default now set `pr.auto_merge=false`
  where they test consent, or expect `MERGED`.

Result: `python3 -m unittest discover -s tests -t .` ran 911 tests, OK (6 skipped);
`validate_skills.py` and `--suite` OK.

Bot review of the first push found two defects, both fixed with a failing-then-passing
test: a DoD edited after the check still counted as met
(`test_an_edited_dod_voids_the_recorded_pass`), and a failed label in a bundle left the
earlier labels on (`test_a_failed_bundle_label_takes_back_the_labels_it_added`).

The second review found three more, each fixed with a test: a pass recorded with
`--allow-dirty` counted for the committed head (`test_a_pass_on_a_dirty_tree_does_not_count`);
a bundled PR passed with one item checked (`test_a_bundled_pr_needs_a_pass_for_every_item`);
and an item waiting for a review was never checked again
(`test_no_default_merge_while_a_thread_is_unresolved_or_auto_merge_is_off`).

The third review found two edge cases, each fixed with a test: a PASS from another file
with the same name counted for the PR's task file
(`test_a_covered_task_must_be_the_file_that_was_checked`), and issue criteria were read
in the checkout's repository instead of the PR's, with issues closed in another
repository counted by number (`test_issues_are_read_in_the_prs_repository_and_foreign_ones_block`).

The fourth review: the hook let an unpinned `gh pr merge` through, so a push after the
check could merge an unchecked commit. A default merge must now carry
`--match-head-commit` equal to the checked head (`test_a_default_merge_must_be_pinned_to_the_checked_head`).

The fifth review: the unattended runner checked only its own item's DoD and GitHub's
state, so a PR edited to close another issue merged without that issue's DoD; it now
runs the same full readiness as the hook
(`test_no_default_merge_while_another_issue_the_pr_closes_has_no_pass`). Issue criteria
are read on the PR's own host, so an Enterprise PR is not compared with a github.com issue.

The sixth review: a task file whose name holds a space was left out of the PR's coverage;
the reference parser now keeps it (`test_a_bundled_pr_needs_a_pass_for_every_item`).

The seventh review: an `--allow-dirty` check that started clean could edit what it
tested and still count; any tree change during the check now makes the pass ineligible
for a merge (`test_a_pass_on_a_dirty_tree_does_not_count`).

Not covered: the MCP gate cards are generated from a pinned release tag, so they change
at the next release pin. Existing v2 configs that store `"auto_merge": false` keep it.
