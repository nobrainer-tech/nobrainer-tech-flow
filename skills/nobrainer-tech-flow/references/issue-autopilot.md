# Issue-queue autopilot

Read when the project's tracker is `issues` or `files` and the user asks Flow to work
through the queue on its own ("autopilot", "work the issues"). The work source is the
queue instead of one approved plan; the [approved-plan loop](autopilot.md) still owns
how each item is executed and checked.

## Runner

`flow_autopilot.py` drives the loop below without a model in the driver's seat. It is a
dry run until `--execute`:

```sh
python3 <flow-skill-dir>/scripts/flow_autopilot.py run                       # shows the next item and the command
python3 <flow-skill-dir>/scripts/flow_autopilot.py run --execute --tool claude-code \
  --max-items 5 --max-turns 60 --max-budget-usd 10 --timeout-minutes 60 --notify "<notifier>"
python3 <flow-skill-dir>/scripts/flow_autopilot.py status
```

Per item, together with the ready items of its area (`--bundle`, default 5), it picks and claims (`flow_queue.py`), creates `.claude/worktrees/autopilot-<id>`
on `<prefix><id>` from the just-fetched `origin/<base>`, runs the host CLI headless with
the caps above and the project's launch window, pushes only `<prefix><id>`, checks the
DoD on that head, and after 3 failed rounds marks the item blocked; later runs skip it until
a person resets it. A task-file item's prompt names the file in the main checkout. A verdict only a
person can settle (`NEEDS_MANUAL`, `UNTRUSTED`) ends the rounds at once. Pushed work
gets a PR whatever the verdict (with `pr.open` `allowed` and the `open_pr` consent); only
the unattended merge waits for the DoD to be met on the head ([merging](config.md#merging)),
unless auto-merge is off for the project or the user. `--checks-wait-minutes` controls how long a run waits for CI.
The next run checks pending CI and queued merges again. Before asking GitHub to merge,
the runner checks the current DoD against the same commit once CI passes. A check GitHub has
not started yet counts as pending, never as failed, and red checks are read again on the next
run. When the runner merges, it first takes in what other merges put on the base: a clean
update is pushed and its checks start again; a conflict goes back to the agent for one round
that keeps both sides. Issues the runner's own account opened while the agent worked are held for
a person (label `needs-decision`, which the queue skips; removing it queues the issue), so
the queue holds only what a person put there. A task-file item's PR
names the file and closes no issue. A PR GitHub failed to open is tried again on the next run, and
a runner error releases the item's claim so a later run can take it. After an interruption,
the next run releases the claim once the runner and the agent's recorded process group
have both stopped. Claim and outcome labels need
the `issues` consent. The runner binds GitHub commands to the repository named by `origin`
and checks consent for that repository. Items waiting for a person, checks or a merge queue are skipped
without using a `--max-items` slot. A line `NEEDS_DECISION: ...` in the agent's output is a gate: one
notification, then the next item. State lives in `.nobrainer/autopilot/state.json` in
the main checkout.

The branch prefix is `autopilot.branch_prefix` in `.nobrainer/flow.json` (default
`autopilot/`). A repository whose rules let only some branches merge into the base, for
example only `release/*` into `main`, sets one that matches them:
`flow_config.py set autopilot.branch_prefix=release/autopilot-`. The worktree name does not
change, and `--execute` refuses an item whose branch would be the base branch itself.

## Start record

Before the first item, write these answers to the tracker (one comment or one task
file). They are the run's contract; without them the run does not start.

```text
DONE: each item's DoD passes on its PR's head commit (flow_dod.py)
SELF-CHECK: <the project's test and lint commands>
MAY TOUCH: <repository, branches matching <prefix>/*, the tracker>
CAPS: max_turns <n per item>, budget <amount per run>, 3 failed rounds per item
MERGE: when the DoD is met on the head (default) | off for <repo> or <base>
HUMAN DECISIONS: money, secrets, publishing, messages to people, legal, production
REPORTS GO TO: <issue comments | task files>, one notification per gate
```

The caps are hard limits. Set turn and budget caps in the launcher when the host
offers them (for example a maximum-turns or maximum-budget flag); a cap that only
lives in this text is a wish.

## Loop

1. **Pick.** `flow_queue.py next --claim-label in-progress` returns one item
   (priority, then oldest; blocked, needs-decision, `in-progress`, `ready-to-merge` and
   claimed items skipped) and labels it, so other runners see the claim. The label is
   not a lock: run one autopilot per repository at a time. An item that already has a PR is resumed on that PR's branch, never started
   again. An item without a DoD gets one proposed first (see [routines](routines.md))
   and waits until the DoD is in the issue body. Every item carries the four
   [standard labels](issue-labels.md): source, type, priority and area; the queue names
   items missing one.
   **One area at a time.** To save context and review rounds, the queue also takes up
   to five more ready items of the picked item's area (`--bundle N`; `--bundle 0` turns
   it off). They go into one branch and one PR with one `Fixes #N` line per item, and
   each item's DoD is checked on the PR head before the merge. Never bundle across
   areas, and drop an item from the bundle when it turns out to touch other files. The
   unattended runner (`flow_autopilot.py`) works the same way: the bundle shares the
   lead item's worktree and branch, and the agent prints `UNBUNDLE: <id>` for an item it
   leaves out, which the runner releases for a later run (a release that fails is retried
   on its own). An issue an open PR already closes is never bundled. The runner merges
   only while the PR still closes or names every item of the bundle, and an item a merged
   PR no longer names is released, not marked done.
2. **Branch.** Fetch, then create a worktree from fresh `origin/<base>` under
   `.claude/worktrees/<item>`. Push only to this branch; never to the base branch.
3. **Work.** Implement through Build; run the self-check; record evidence with
   `flow_evidence.py record`.
4. **PR.** When `pr.open` allows it, open one PR that names the item (`Fixes #N`), with
   Testing, Risk and How to revert.
5. **Wait.** CI and bot review run as background jobs without a model; the session
   wakes on their result instead of polling. Keep consecutive items in one session and
   compact at the series boundary ([prompt cache](prompt-cache.md)).
6. **Fix.** Address review findings, reply on each thread, rerun checks. Stop after
   3 failed rounds on the same check: mark the item `blocked` with the evidence and
   move on.
7. **DoD.** `flow_dod.py check` on the PR head. The verdict informs: an unmet DoD is
   reported on the item, with what is unmet and the command that checks it, and never
   stops a person from committing, pushing, opening a PR or merging. Only the
   unattended merge in step 8 waits for `PASS`.
8. **Merge when the DoD is met.** Unless auto-merge is off for this project or user,
   merge once `flow_merge.py check` prints `MERGE_READY`: DoD `PASS` on the head, green
   required checks, reviews in and zero unresolved threads. Nobody is asked. This is a
   merge with no person present, so a DoD `PASS` is required; when the DoD is unmet,
   report it once and take the next item. When auto-merge is off, leave the PR
   ready, label the item `ready-to-merge` (task file: `STATUS: IN_REVIEW`) so the queue
   skips it, remove `in-progress`, and say so on the item. An agent's approval never
   counts as a human review.
9. **Close the loop.** Close the item with the evidence (or leave it for the merge to
   close), remove the claim label, prune this item's merged worktree
   (`flow_worktrees.py prune --apply` keeps any worktree a process still uses), compact
   at this task boundary, then pick the next item.

## At a gate, notify once and move on

When an item needs a human decision (money, a secret, publishing, a message to
people, a legal or production call), prepare everything allowed, write one
recommendation on the item, send one notification through the channel the user
chose, label the item `needs-decision`, release its claim and take the next item.
Never wait idle for an answer and never ask twice for the same gate.

## Stop

Stop the run when the queue is empty, a cap is reached, the same failure repeats
across items, or the user says stop. End with the result template from
[delivery](delivery.md#operations-who-does-the-work): items done with evidence, items
waiting for a decision, items blocked, and the cost if known.
