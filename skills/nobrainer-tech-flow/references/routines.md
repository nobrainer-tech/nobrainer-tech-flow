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
- Each run takes the queue lock (`flow_queue.py` keeps it in `.nobrainer/queue/`), so
  two runs never work the same item. A routine in the cloud sees only committed files
  and the tracker: keep what it needs in the issue, not in `.nobrainer/`.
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
   whose PRs merged; dirty or unpushed ones are listed in the report.
5. Report on the PR (one comment per run that changed something) and one summary in
   the tracker.

## Issue review

For each open issue (only with `tracker.mode` `issues` and the `issues` consent for
any write):

1. New and unlabelled: propose a priority by the project's rules (with the
   `priorities` consent, set it).
2. No DoD: write a checkable DoD proposal as a comment.
3. Blocked or waiting on a decision for longer than the project's limit: one reminder.
4. Duplicates: link them; closing needs the user's yes.
5. Closed without evidence: reopen only with the user's yes; otherwise comment the gap.
6. Closed with evidence: nothing.

## Run limits

A routine run has a turn and budget cap set by its launcher, stops after 3 failed
rounds on one item, and writes its result with the result template. A run that
needed a human decision sends one notification and continues with the next item.
