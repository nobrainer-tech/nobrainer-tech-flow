# Autopilot merges without a person — 2026-12-09

Question (issue #266): can the issue autopilot take a finished pull request to a merge on
its own when CI starts late, other merges move the base, and the agent opens issues
of its own?

Changed skill: `nobrainer-tech-flow` (`scripts/flow_autopilot.py`,
`scripts/autopilot_github.py`, `references/issue-autopilot.md`).

## Before

A head-to-head trial (10 issues, one private repository, CI on a busy self-hosted pool)
finished the code of all 10 items in about 7 minutes, but a person spent 90 of 121
minutes on merges and conflicts:

- `gh pr checks` right after the PR opened printed "no checks reported" with exit 1;
  the runner read it as a failure and recorded `READY_TO_MERGE`, a state later runs skip;
- parallel branches all started from the same base, so after the first merge the others
  conflicted on the changelog, the README or shared code, and nothing took the base in;
- an agent opened its own issue during a round, and the next run queued it.

## Change

- A check GitHub has not started counts as pending; red checks become `CHECKS_FAILED`,
  which every later run reads again.
- Before the merge the runner merges the moved base into the branch. A clean update is
  pushed and its checks start again; a conflict is aborted and recorded `NEEDS_SYNC`,
  and the next run gives the agent one round to merge the base keeping both sides,
  even when the item passed on its last allowed round.
- The brief tells the agent not to open issues or pull requests (`FOLLOW_UP:` line
  instead); issues the runner's own GitHub account created during a round are labelled
  `needs-decision` (the label alone holds it, so a person queues one by removing the
  label; without the issues consent the runner keeps it out itself). Another account's
  issue is never held. A base update whose push failed is pushed on the next run.

## Scenarios (`tests/test_autopilot_duel_fixes.py`, fake `gh`, real local Git origin)

| Scenario | Before | After |
|---|---|---|
| Checks not started yet, then green | stuck `READY_TO_MERGE` | `CHECKS_PENDING`, merged next run |
| Red checks, then green after a re-run | stuck | `CHECKS_FAILED`, merged next run |
| Base moved, no conflict | merge left to a person | base taken in, pushed, merged |
| Base moved, conflict | merge left to a person | `NEEDS_SYNC`, one agent round, no merge call |
| Conflict after the item used its last round | not covered | still one agent round, not `BLOCKED` |
| The same base still conflicts after that round | - | `BLOCKED`, no further agent round |
| A conflict waits while `--max-items` is used up | - | no agent round this run |
| Agent opened an issue during the round | queued as work | labelled `needs-decision`, not queued |
| A person removes `needs-decision` from it | - | offered by the queue on the next run |
| The push of a clean base update fails once | - | pushed on the next run |
| A conflict round holds a new issue | - | the run finishes and saves its state |

The first five behaviour tests fail on `main` and pass on the branch (recorded in the pull
request). The other cases came from reviews of earlier branch heads and each failed
there: the round-budget case went to `BLOCKED` with no agent round (`--max-rounds 1`),
the released issue stayed out of the queue (`QUEUE_EMPTY`), the failed update push was never
retried (`NEEDS_REVIEW`), and the conflict round stopped with
`AUTOPILOT_ERROR: dictionary changed size during iteration`. On the head that first granted
the extra round, an unresolved conflict got a new agent round on every run and
`--max-items 0` still launched one; each base conflict now gets one round, within the cap.

## Not measured

No live GitHub run of the runner yet, and no repeat of the 10-item trial: the person-minutes
saved are expected, not observed. When a person files an issue from the same GitHub account
the runner uses during a round, it is held too; removing the label queues it.
