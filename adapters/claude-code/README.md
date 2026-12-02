# Claude Code adapter

How Flow's portable rules map onto Claude Code. The universal method stays in
`skills/`; this folder holds only what is specific to Claude Code and its models.

| Flow concept | Claude Code mechanism | Page |
|---|---|---|
| Entry and bootstrap | Plugin `SessionStart` hook injects `adapters/bootstrap.md` | [hooks](hooks.md) |
| Rules with no exceptions | Opt-in guards from `scripts/install_guards.py` | [hooks](hooks.md) |
| Task state after compaction | Guard `session` hook re-injects branch, commit, tracker, DoD | [context and compaction](context-and-compaction.md) |
| Context window per task | `--autocompact` or `CLAUDE_CODE_AUTO_COMPACT_WINDOW` at launch | [context and compaction](context-and-compaction.md) |
| Model and effort | `/model`, `/effort`, subagent `model:` | [models and effort](models-and-effort.md) |
| Standing worker, background job, background session, routine | Subagents, `run_in_background`, `claude --bg`, scheduled tasks | [workers and background](workers-and-background.md) |
| Instruction files that fit current models | `CLAUDE.md`, skills, agents, memory | [instruction files](instruction-files.md) |
| Sources and dates | Anthropic documentation | [sources](sources.md) |

## Pull request commands

When the user runs Claude Code's own `/ship` or `/steward` command, it commits, opens and
watches the pull request. Let it own that loop instead of repeating it.

## Install

```sh
claude plugin marketplace add nobrainer-tech/nobrainer-tech-flow
claude plugin install nobrainer-tech-flow@nobrainer-tech
python3 scripts/install_guards.py            # preview the six optional guard hooks
python3 scripts/install_guards.py --apply    # add them to ~/.claude/settings.json
```

Everything Claude-specific here is a dated snapshot. Check [sources](sources.md) and the
current documentation before relying on a number or a setting name.
