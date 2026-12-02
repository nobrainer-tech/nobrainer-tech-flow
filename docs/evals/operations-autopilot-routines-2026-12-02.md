# Operations, issue-queue autopilot and routines — 2026-12-02

The question: does Flow tell an agent, in one place, who should do a piece of work
(main loop, worker, standing worker, background job, background session, routine),
how to brief and report, when to compact, and how to run an issue queue and the PR and
issue review routines with hard limits and without waiting on people?

What changed:

- `nobrainer-tech-flow` `references/delivery.md`: "Operations: who does the work" with
  the delegation decision table, one standing worker per series, packets sized to the
  context, compaction at a task boundary, handoff = tracker link + `AGENTS.md`, the
  three-times-becomes-a-script rule, and the brief and result templates.
- `references/issue-autopilot.md` (start record with caps, loop, notify once and move
  on), `references/routines.md` (PR review and issue review, event first, one routine
  per repository, DoD on the current head, worktree pruning), `references/worktrees.md`
  "Repository hygiene"; `autopilot.md` links them.
- `nobrainer-sessions` `SKILL.md`: "Standing workers and task-boundary compaction".

## Method

`tests/test_operations_contract.py` checks that the table lists the routes in order
with the main loop first, that the templates carry their fields, that the autopilot
has turn, budget and round caps, pushes only to its own branch and moves on at a gate,
that routines prefer events, deduplicate and check the DoD, and that Sessions and the
worktree rules point to the same contract. The scripts these pages name are covered
by `tests/test_flow_tools.py`.

## Results

OPERATIONS_CONTRACT_RESULT: PASS (deterministic, text contract)

Not checked here: a live autopilot run over a sandbox repository's issue queue, three
times, as the golden task for this contract. That is the release-gate evaluation.
