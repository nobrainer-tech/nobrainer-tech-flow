# Workers and background work in Claude Code

Claude Code mechanisms for the rows of Flow's
[delegation table](../../skills/nobrainer-tech-flow/references/delivery.md#operations-who-does-the-work).
Snapshot checked 2026-12-02 ([sources](sources.md)); several features are research
previews and change between versions.

| Flow route | Claude Code mechanism | Notes |
|---|---|---|
| Foreground worker, read-only | A subagent with `tools: Read, Grep, Glob` | Its own context; returns a summary. Ask for paths, line numbers and exact errors so a wrong answer shows. |
| Standing worker per series | One subagent continued with each next item (send it a message instead of spawning a new one) | Set `subagentPromptCacheTtl: 1h` and an `autoCompactWindow` in its definition; transcripts are removed after about 30 days. |
| Background job without a model | Bash with `run_in_background`, or `claude --bg --exec '<command>'` | Zero model tokens while it runs. A job started by a foreground subagent ends with it, so start long jobs from the main session. Unattended sessions limit background jobs (about 30 minutes by default). |
| Background session | `claude --bg --name <issue> "<brief>"` | Own worktree under `.claude/worktrees/` and branch; never merges. Watch with `claude agents --json`. An idle unattached session stops after about an hour (the conversation is kept). |
| Scheduled routine | Desktop scheduled task, or a cloud routine (schedule, API or GitHub event) | A cloud routine clones the repository, sees no local untracked files, pushes only `claude/*` branches and runs late on the hour; protect the base branch. |
| Agents that talk to each other | Agent teams | Experimental and token-heavy: do not enable them, and never set the teams flag globally, because named subagents then silently become teammates. |

## Waiting without polling

Wait for CI, a bot review or another machine with a background program that exits on
the state change, and let its exit wake the session. Do not check progress in a loop:
every check resends the whole context.

In Claude Code: start `wait_for.py` (see [wait without a model](../../skills/nobrainer-tech-flow/references/background-wait.md))
with the Bash tool and `run_in_background: true`, without a trailing `&`; the
session is woken when it exits. `Monitor` streams events from a long job when each
line matters, not just the end.

## Caps for unattended runs

Set hard caps in the launcher, not in prose: `--max-turns` and `--max-budget-usd` for a
`claude -p` run, a maximum number of rounds per check (Flow uses 3), and a push target
limited to the run's own branch. Flow's Stop hook only notes a missing proof line; it
never blocks a stop.
