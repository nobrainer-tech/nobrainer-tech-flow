# Deterministic tools: scripts and hooks

Read before running a queue, checking a DoD, pruning worktrees, recording evidence or
installing the Claude Code guards.

A rule with no exceptions belongs in a script or a hook, not in prose: the model
decides, the program executes, waits, checks and measures. Judgment stays with the
model: writing the DoD, choosing the approach, deciding whether a finding is real,
writing the report. A step that has run the same way three times with the same
inputs and outputs becomes a script; a script never calls a model unless it logs why.

All tools are Python 3 standard library, run from the project directory, and keep
their state in the main checkout's `.nobrainer/` ([config](config.md)), so they work
from any worktree. Replace `<flow-skill-dir>` with this skill's folder.

| Tool | Command | What it decides |
|---|---|---|
| Queue | `python3 <flow-skill-dir>/scripts/flow_queue.py next [--claim-label in-progress]` | The next task: priority (P0-P3), then oldest; skips blocked, needs-decision, `in-progress`, `ready-to-merge` and claimed items; lists items without a DoD as `WRITE_DOD_FIRST`; claims the pick under a lock (one checkout) and, with `--claim-label`, labels the issue as a visible hint for other runners (not a lock: run one runner per repository at a time). Exit 4 when nothing is ready. |
| DoD | `python3 <flow-skill-dir>/scripts/flow_dod.py check --issue N` or `--file task.md` | Runs each DoD command and stores the verdict keyed by `HEAD`: `PASS`, `FAIL`, `NEEDS_MANUAL`, `BLOCKED` (no DoD), `UNTRUSTED`, `DIRTY_TREE`. `status` reports `STALE` once `HEAD` moves. |
| Worktrees | `python3 <flow-skill-dir>/scripts/flow_worktrees.py prune [--gh] [--apply]` | Removes only clean task worktrees under `.claude/worktrees/` whose work is merged and that no running process uses; reports dirty, unpushed, idle, busy and foreign ones. Preview until `--apply`. |
| Evidence | `python3 <flow-skill-dir>/scripts/flow_evidence.py record --name tests -- <cmd>` | Runs the command and records its exit code, commit, branch and dirty state; `report` prints the result template filled from that evidence. |
| Launch window | `python3 <flow-skill-dir>/scripts/flow_launch.py window --task-size small\|large [--tool T] [--apply]` or `run --task-size large -- <cli> ...` | The context window for the next run from `context` in the config: per-tool setting, `export` lines to eval, or the tool started with it. `UNKNOWN` for a tool with no verified setting. Never changes a running session. |
| Routines | `python3 <flow-skill-dir>/scripts/flow_routines.py plan\|apply --target github\|claude-code\|codex\|cron` | Installs the PR-review and issue-review routines once per repository and kind (event workflow or crontab), dry run until `apply`, `routines` consent, readback. `routine_run.py` is one run. |
| Autopilot | `python3 <flow-skill-dir>/scripts/flow_autopilot.py run [--execute] [--tool claude-code\|codex]` | Works the queue unattended: pick, fresh worktree from `origin/<base>`, headless CLI under turn, budget, time and 3-round caps, push only `autopilot/<id>`, DoD on that head, a PR for pushed work whatever the verdict, labels only with the `issues` consent, merge only with `pr.auto_merge`, the `auto_merge` consent, DoD `PASS` and green checks; one notification per gate, then the next item. Dry run until `--execute`. |
| OKF | `python3 <wiki-skill-dir>/scripts/check_okf.py <wiki-root>` | Wiki conformance to OKF v0.3 (exit code) apart from quality findings (report only). |

## DoD format

An item is checkable when it carries a command in backticks that starts with `$ `:

```markdown
## DoD
- [ ] unit tests pass `$ python3 -m unittest discover -s tests`
- [ ] the page renders on a 375 px screen (screenshot attached)
```

The second item has no command, so the verdict is at best `NEEDS_MANUAL` until a person
or a separate check confirms it. A verdict informs; it never blocks daily work. Hooks
show it, scripts and CI may read `flow_dod.py`'s exit code when they ask for one, and
only an unattended merge (autopilot or a routine, no person present) waits for `PASS`. A DoD read from an issue runs its commands only when
the issue's author has write access (owner, member or collaborator); otherwise the
verdict is `UNTRUSTED` and nothing runs. A pass describes one commit: after a new
commit, check again.

## Claude Code guards

`scripts/install_guards.py` (opt-in, preview until `--apply`) installs hooks that call
`flow_guard.py`. Its `pre-tool` hook runs these deterministic gates first:

- **Commit guard:** denies a `git commit` that adds a file under `.nobrainer/`, a log,
  an environment file, or a line that looks like a credential.
- **Consent gate:** only in a project with a v2 config; denies `gh pr merge`,
  `gh issue create`, a push to the base branch, and deleting a remote branch, a
  repository or an unmerged local branch until the user's consent is recorded
  ([consents](config.md#consents)). The denial tells the agent to ask once and to
  continue with other work meanwhile.
- **After compaction:** the `session` hook adds one line with the branch, the commit,
  the tracker and the DoD verdicts for that commit, so the task state survives.

These hooks read command text; `sh -c`, variables or aliases can hide a command. They
are a seatbelt. Branch protection, required reviews and permission deny rules are the
enforcement layer.
