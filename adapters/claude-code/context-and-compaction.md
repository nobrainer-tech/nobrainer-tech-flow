# Context and compaction in Claude Code

Snapshot checked 2026-12-02 against the context-window and model-configuration pages
([sources](sources.md)). Settings change between versions: check `claude --version` and
the docs before relying on one.

## The window

- With the `auto` setting on current 1M-context models, Claude Code compacts at a
  400k window (about 367k used) and raises the window itself in documented cases (a
  large fixed prompt, a session resumed past 400k, scheduled tasks).
- Flow sets its own policy in the project config (`context` in
  [config](../../skills/nobrainer-tech-flow/references/config.md)): a window for
  ordinary tasks, a larger one for a large task, and the context size above which the
  agent compacts at the next task boundary. A project can change or null each value;
  `null` means this host policy.
- The window is set **before the run**, by the user or the launcher, never by the agent
  editing settings mid-run. Flow's launcher prints and applies it:

  ```sh
  python3 <flow-skill-dir>/scripts/flow_launch.py window --task-size large --tool claude-code
  eval "$(python3 <flow-skill-dir>/scripts/flow_launch.py window --task-size large --tool claude-code --apply)"
  python3 <flow-skill-dir>/scripts/flow_launch.py run --task-size large -- claude -p "..."
  ```

  It uses the environment variable `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (it wins over
  every setting); `claude --autocompact <tokens>` (at least 100k) is the same setting as
  a flag. A value the user already exported is kept. The `autoCompactWindow` setting
  and the user's `/autocompact` command remain the user's own choices.
- Smaller windows make every later request cheaper. Choose `large` only when the
  packet cannot be split.

## What survives compaction

The root `CLAUDE.md`, auto memory, the plan, a few recent files and skill bodies
survive, with each skill capped at its first 5,000 tokens (25,000 in total). The start
of a skill is kept and the end is cut. That is why `can-do` keeps its priority rules
first and why Flow's entry skill has a word budget.

Task state does not survive on its own. The guard's `session` hook (matcher
`compact|resume|clear`) re-injects one line in a Flow v2 project: branch, commit,
tracker mode and the DoD verdicts for that commit, plus the paths of active goal
files. The agent then re-reads the tracker entry.

## Compact at a task boundary

- After a task closes (tracker updated, evidence recorded, no write in flight), run
  `/compact <focus>` before the next long task, or `/clear` and start from the tracker
  when the next task is unrelated.
- Switch models at the same kind of break: the prompt cache belongs to the model that
  wrote it, so the first turn on a new model pays to write the whole context again.
  Write decisions into the tracker before switching; reasoning does not carry to a
  model that cannot read it.

## Prompt cache and standing workers

The main conversation's cache lives about an hour; a subagent's cache lives about five
minutes by default. A standing worker is cheap to continue only while its cache is
warm. For a series, set `subagentPromptCacheTtl` to `1h` and give the worker its own
`autoCompactWindow` in its definition (100k or more), then measure with `/usage`.

## Claude API integrations

On models with preserved thinking, changing the system prompt, the tools or an earlier
message mid-conversation can fail the request (HTTP 400). Keep message history
append-only and put any change in the newest turn. Claude Code and the Agent SDK
handle this themselves; custom API code must.
