# Routines: PR review and issue review

Read when the user wants Flow to look after open pull requests or the issue list on
its own. Both routines check the Definition of Done and work only within the
project's consents ([config](config.md)). A project without issues has no issue
review.

## Triggers and deduplication

- Prefer an event: a pull-request event (opened, synchronized, review submitted) or
  an issue event, where the host or CI offers one. Poll once a day only as a safety
  net, at an odd minute rather than on the hour.
- One routine per repository and kind, whatever the tool. Before creating one, list
  the existing scheduled tasks of every tool the user runs and reuse a matching one.
- Run one runner per repository at a time. The queue lock and claims in
  `.nobrainer/queue/` serialize runs inside one checkout only, and the `in-progress`
  label (`flow_queue.py next --claim-label in-progress`) is a visible hint, not a lock:
  two checkouts that pick at the same moment can still take the same issue. So a
  repository gets either a local routine or a cloud routine, never both, and two
  machines never run the same routine for it. Where more than one runner is
  unavoidable, start them from one scheduler that runs them one after another. A routine in the cloud sees only committed files and the
  tracker: keep what it needs in the issue, not in `.nobrainer/`.
- Protect the base branch with a rule the routine cannot bypass. A routine pushes only
  to its own branches.

## PR review

For each open pull request:

1. CI state, merge conflicts, unresolved review threads, age of the last commit.
2. DoD: `flow_dod.py check --issue <linked issue>` on the PR head; a pass on an older
   commit does not count. A PR without a linked DoD gets the comment "write the DoD".
3. Within consents: fix CI or review findings on the PR's own branch, reply on each
   thread, rebase on a fresh base. Never merge without the `auto_merge` consent and
   the full merge conditions in [issue autopilot](issue-autopilot.md).
4. Hygiene: `flow_worktrees.py prune --gh --apply` removes the clean task worktrees
   whose PRs merged and that no running process uses; dirty, unpushed or busy ones
   are listed in the report. A worktree that a session registered as its writer (see
   [worktrees](worktrees.md#automatic-cleanup-after-a-verified-merge)) goes through
   that task's own cleanup with its writer readback instead.
5. Report on the PR (one comment per run that changed something) and one summary in
   the tracker.

## Issue review

For each open issue (only with `tracker.mode` `issues` and the `issues` consent for
any write):

1. New and unlabelled: propose a priority by the project's rules (with the
   `priorities` consent, set it).
2. No DoD: write a checkable DoD proposal as a comment that starts with the marker
   `<!-- flow-dod-proposal -->`, unless such a comment already exists. The queue and
   `flow_dod.py` read only the issue body, so the item stays `WRITE_DOD_FIRST` until a
   person accepts the proposal and it is copied into the body (with the `issues`
   consent, the routine copies it after the person's yes). Never post a second
   proposal while one is pending.
3. Blocked or waiting on a decision for longer than the project's limit: one reminder.
4. Duplicates: link them; closing needs the user's yes.
5. Closed without evidence: reopen only with the user's yes; otherwise comment the gap.
6. Closed with evidence: nothing.

## Run limits

A routine run has a turn and budget cap set by its launcher, stops after 3 failed
rounds on one item, and writes its result with the result template. A run that
needed a human decision sends one notification and continues with the next item.
