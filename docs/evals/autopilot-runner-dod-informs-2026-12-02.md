# Issue-queue autopilot runner; the DoD informs — 2026-12-02

Two questions:

1. Does Flow have a driver for the issue queue that picks, branches from a fresh base,
   launches the host CLI headless under hard caps, pushes only to its own branch,
   checks the DoD on the pushed head, merges only with consent, and at a gate notifies
   once and moves on, with state in the main checkout?
2. Owner decision 2026-12-02: the DoD informs and never blocks daily work ("informujemy
   że coś niespełnione ale nie blokujemy codziennej pracy"). Does any hook still turn
   an unmet DoD or a missing proof line into a block, and does the unattended merge
   still wait for a DoD `PASS`?

What changed:

- `nobrainer-tech-flow` `scripts/flow_autopilot.py` (`run`, dry run until `--execute`;
  `status`). It reuses `flow_queue.py`, `flow_dod.py`, the headless command and caps of
  `routine_run.py` and the launch window of `flow_launch.py`. Stacked on the routines
  and context-window changes.
- `references/issue-autopilot.md` (Runner; step 7: the verdict informs; step 8: only
  the unattended merge waits for `PASS`), `routines.md`, `tools.md` (Autopilot row and
  the DoD paragraph).
- `scripts/flow_guard.py` `stop`: a missing proof line gives a `systemMessage` note,
  never `"decision": "block"`. `adapters/claude-code/hooks.md`,
  `workers-and-background.md`, `docs/INSTALL.md`, `docs/HOW_IT_WORKS.md`,
  `scripts/install_guards.py` say so.

Audit of the places that could turn a DoD into a block: `flow_guard.py` `pre-tool`
denies only through the commit guard (secrets, state files) and the consent gate
(writes outside the working copy); neither reads a DoD. `flow_gates.compact_state`
only reports verdicts. The `stop` hook blocked on a missing proof line: now a note.
`flow_dod.py` keeps its exit codes for scripts and CI that ask for them; no hook calls
it. The routine comment ends with "This informs; it does not block."

## Method

`tests/test_flow_autopilot.py` runs the runner against a temporary repository with a
bare origin, a fake `claude` and a fake `gh` on `PATH`:

- the default run is a dry run: no worktree, no state, no agent call;
- a passing item: worktree from `origin/main`, the agent commits, the runner pushes
  `autopilot/5` (and `main` on the origin is unchanged), the agent got `--max-turns`,
  `--max-budget-usd` and the 400k window, a PR with `Fixes #5` is opened, no merge
  without consent, one notification, item `READY_TO_MERGE`;
- an agent that does nothing: 3 rounds, `BLOCKED`, one notification;
- `NEEDS_DECISION`: one notification, the next item is done; a second run does not
  call the agent for the waiting item and does not notify again;
- `pr.auto_merge` with the `auto_merge` consent and DoD `PASS`: merged with
  `--match-head-commit`; with the consent but an unmet DoD: no merge.

`tests/test_flow_guard.py`: the stop cases now expect a note and no `decision` key.

Bot review of the first push found four gaps, each with a failing test first
(`tests/test_autopilot_review_fixes.py`, 4 tests): a DoD item whose text held
`DOD_PASS:` was read as the verdict and merged; the claim label was written without
the `issues` consent; checks still running handed a mergeable item to a person for
good; a `NEEDS_MANUAL` verdict never opened the PR. Now the verdict is the one
`DOD_<verdict>: <key> at <head>` line and PASS also needs exit code 0 (in
`scripts/autopilot_github.py`), the claim label needs the consent, running checks give
`CHECKS_PENDING` and are checked again on the next run, and pushed work gets its PR
whatever the verdict.


The second review found three more, again failing first: a resumed merge checked the
consent for this run's `--base`, not the PR's base; a task file named `5.md` got a PR
with `Fixes #5`; and a merge accepted into a merge queue was recorded as merged. Now the
consent is checked for the base GitHub reports for the PR, task-file PRs name the file,
and a queued merge stays `MERGE_QUEUED` and is checked again until it lands. The agent
also runs in its own process group, stopped whole at the time cap (`routine_run.run_capped`).


The third review found three more, again failing first: a PR that GitHub failed to open
was never tried again; a runner error left the shared `in-progress` claim, so the item
never came back; and a task key with spaces broke the verdict line. Now a failed PR is
`PR_FAILED` and retried on the next run, an error releases the claim (and its label), and
the verdict line accepts any key.


The fourth review found three more, again failing first: task keys that clean up to the
same name shared a worktree and branch; a merged task file stayed `OPEN` and came back
in the queue; and a queue that could not be read looked like an empty one. Now a key
changed by the cleanup gets a short hash suffix, a merged task file is marked `DONE`,
and only the queue's own empty answer counts as empty; anything else stops the run
with exit 2 and the reason.


The fifth review found two more, again failing first: consents were checked for
`project.id`, which may name another repository than the one `origin` points to (where
`gh` and `git push` write); and an item waiting for a person used up a `--max-items`
slot each run once its claim ran out. Consents are now checked for the origin
repository, and waiting items are skipped without using a slot (a claim picked twice in
one run is given back).


The sixth review found that a failed fetch of `origin/<base>` was ignored when the base
was already cached, so the agent started from a stale base. The fetch result is now
checked: the item ends as `ERROR` with the reason, the claim is released and no agent
runs (test failing first).


The seventh review found two more, each failing first: a blocked item with no rounds
left came back after its claim ran out (without the `issues` consent there is no label)
and used a run slot for no work; and the agent was told a task file's name but not
where it is, while it works in a separate worktree. Blocked items with no rounds left
are now skipped like waiting ones, and the prompt gives the task file's full path.


The eighth review found that a runner killed mid-work left its item `WORKING` with the
shared `in-progress` label, so the queue skipped it for good. Each `WORKING` entry now
records the runner's process; the next run gives back the claim and label of an entry
whose process no longer runs, and leaves one whose runner still runs alone (tests
failing first).

The integration review found two more cases in the same fixture. A detached agent
can keep its worktree open after the runner stops. Recovery now waits for the recorded
agent process group as well as the runner. An edit to the DoD during pending CI used to
leave the saved `PASS` eligible for auto-merge. The runner now checks the current DoD on
the same commit after CI turns green. Both regression tests failed on `0852dad`.

A later review found that a GitHub CLI repository override could send commands to a
different repository from the consent target. The runner now binds issue, DoD and PR
commands to the configured origin's GitHub host and repository. The fake GitHub CLI
regression recorded the override on `9168026` and the origin on all calls after the fix.

## Results

AUTOPILOT_RUNNER_RESULT: PASS (deterministic, 29 tests, fake CLI and gh)
DOD_INFORMS_RESULT: PASS (no hook path denies or blocks on a DoD or a proof line; the unattended merge still needs PASS)

Not checked here: a live run over a sandbox repository's issue queue with a real
Claude Code or Codex session (the release-gate evaluation for this contract).
