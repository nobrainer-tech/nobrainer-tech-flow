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
```

The plugin brings the skills and the bootstrap hook. The six optional guard hooks need
the skills linked from a checkout of this repository, because the hooks call
`flow_guard.py` through that link; a plugin-only install cannot add them. From a
checkout ([installation guide](../../docs/INSTALL.md)):

```sh
python3 scripts/install.py --client claude --apply             # link the skills (preview without --apply)
python3 scripts/install.py --client claude --guards            # preview the hooks
python3 scripts/install.py --client claude --guards --apply    # add them, with a backup
python3 scripts/install.py --client claude --guards --undo --apply
```

Everything Claude-specific here is a dated snapshot. Check [sources](sources.md) and the
current documentation before relying on a number or a setting name.
