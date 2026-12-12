# Routines: PR review and issue review

Read when the user wants Flow to look after open pull requests or the issue list on
its own. Both routines check the Definition of Done and work only within the
project's consents ([config](config.md)). A project without issues has no issue
review.

## Set up

`flow_routines.py` installs both routines per repository and tool. It is a dry run until
`apply`, needs the user's recorded `routines` consent for the repository
([consents](config.md#consents)), installs only what is missing and reads every write
back:

```sh
python3 <flow-skill-dir>/scripts/flow_routines.py plan --target github --show
python3 <flow-skill-dir>/scripts/flow_routines.py apply --target github --agent claude-code
python3 <flow-skill-dir>/scripts/flow_routines.py apply --target codex      # crontab, Codex headless
```

| Target | What it installs | Trigger |
|---|---|---|
| `github` | `.github/workflows/flow-pr-review.yml`, `flow-issue-review.yml`; commit them through a PR | pull-request or issue events, a daily run as the fallback |
| `claude-code`, `codex` | one crontab line per kind that runs `routine_run.py --agent <tool>`: the tool headless under caps | daily from this machine |
| `cron` | one crontab line per kind: the deterministic checks only, for any other tool | daily from this machine |

The CLIs have no scheduler of their own; the apps' schedulers (Claude Code scheduled
tasks or cloud routines, Codex automations) can run the same prompt instead, set up by
the user in the app. With `--agent`, a workflow reads `ANTHROPIC_API_KEY` or
`OPENAI_API_KEY` from the repository's Actions secrets: Flow names the secret and never
stores one; without it only the deterministic checks run. Issue review is installed only
with `tracker.mode` `issues`.

Each run is `routine_run.py pr-review|issue-review [--comment] [--agent T]`: the DoD of
a PR's linked issue on the PR head (a temporary worktree, removed afterwards; PRs from
forks are listed, never run), issues without a DoD, one Flow comment per item that is
edited rather than repeated, then the agent with turn, budget and time caps. Comments
need the `issues` consent; without it the run reports and writes nothing. A workflow
gets comments and GitHub write permission on issues and PRs only when that consent was
recorded at `apply`; to stop them, delete the flag or the file. A file already at the
workflow's path, or one that carries the marker anywhere, is kept and reported as
`EXISTS_DIFFERENT`, never replaced. Event and daily runs of one kind share one GitHub concurrency
group, so they never comment at the same time; a pending run GitHub drops is covered by
the next event or the daily run.

## Triggers and deduplication

- Prefer an event: a pull-request event (opened, synchronized, review submitted) or
  an issue event, where the host or CI offers one. Poll once a day only as a safety
  net, at an odd minute rather than on the hour.
- One routine per repository and kind, whatever the tool. `flow_routines.py` finds
  its own workflows and crontab lines by the `flow-routine: <kind>` marker and reports
  `EXISTS`, `EXISTS_DIFFERENT` (left as it is) or `EXISTS_ELSEWHERE` instead of adding
  a second one. Routines made by hand in an app are not visible to it: list them first.
- An installed role pack may register its own kinds (`<role>-<name>`, see the role
  packs section of [tools](tools.md)). `flow_routines.py apply --target claude-code` or
  `codex` installs each one as a commented-out crontab line, off until the user removes
  the leading `#`; the same marker reports `EXISTS` on a second install. GitHub and
  plain `cron` targets skip them, because the pack is installed only on this machine.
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
   The verdict is reported on the PR (what is unmet, how to check it); it informs and
   never blocks a person's merge.
3. Within consents: fix CI or review findings on the PR's own branch, reply on each
   thread, rebase on a fresh base. Merge only when `flow_merge.py check` prints
   `MERGE_READY` (the DoD is met on the head; see [merging](config.md#merging)) and
   auto-merge is not switched off for this project or user.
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

1. New and unlabelled: propose a priority and an area (`area:<name>`, the part of the
   project it touches) by the project's rules (with the `priorities` consent, set them).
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
