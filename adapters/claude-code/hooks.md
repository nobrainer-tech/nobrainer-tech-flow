# Hooks in Claude Code

Two sets of hooks, both command hooks that run a deterministic script.

## Plugin hook (always on with the plugin)

`hooks/claude-hooks.json` runs `hooks/session-start` on `SessionStart`
(`startup|resume|clear|compact|fork`) and injects `adapters/bootstrap.md` as
`additionalContext`. It never blocks.

## Guards (opt-in)

With the skills linked from a checkout (`python3 scripts/install.py --client claude
--apply`; a plugin-only install cannot add them), `python3 scripts/install.py --client
claude --guards` previews six hooks for `~/.claude/settings.json`;
`--apply` adds them with a backup, `--undo --apply` removes exactly those. Each calls
`skills/nobrainer-tech-flow/scripts/flow_guard.py` through the installed skill link and
fails open: a missing or broken guard never blocks work.

| Event (matcher) | Mode | What it does |
|---|---|---|
| `PreToolUse` (`Bash`) | `pre-tool` | Denies a commit that adds `.nobrainer/`, logs, environment files or credential-like lines. In a Flow v2 project, lets a merge through once the PR's DoD is met on its head (`flow_merge.py`), and denies issue creation, push to the base branch and deletes without the user's recorded consent. Asks before force-push, `reset --hard`, `clean -f`, recursive `rm` outside temporary folders, deploys and publishes. |
| `PreToolUse` (edit tools) | `pre-edit` | Asks before edits to protected paths, credential-like text, or tests in fix mode. |
| `Stop`, `SubagentStop` | `stop` | Shows a note (never a block) when the turn changed files but the final message has no `Proof:` or `Checked:` line. |
| `SessionStart` (`compact\|resume\|clear`) | `session` | Re-injects active goal files and, after compaction in a v2 project, branch, commit, tracker and DoD verdicts. |
| `SessionStart` (`startup`) | `wiki-tidy` | Starts a due 48-hour wiki tidy in the background for a connected wiki. |

These hooks read command text: `sh -c`, variables or aliases can hide a command. They
are a seatbelt. Enforcement belongs to branch protection, required reviews and
permission deny rules (`permissions.deny` in managed settings). Keep the enforced set
small; many hard blocks make an agent stop and ask more often.

## Adding a rule

A rule with no exceptions becomes a hook only after it was written down, broke at
least once and can be decided from the tool input alone. Test it on a good and a
deliberately broken sample (`tests/test_flow_tools.py` shows the pattern), keep it
failing open on unreadable input, and record it in `docs/evals/`.

## Convenience or safety

Say in a hook's header which kind it is. A convenience hook (Flow's guards, a parser
hint) may fail open: when the script is missing, times out or reads bad input, the action
goes through. A safety hook, one you rely on to stop an action, sets
`"onFailure": "block"` (Claude Code 2.1.295 or later) and is tested for its own failures
too: with a harmless sentinel file as the target, a missing script, a timeout and bad
JSON must each block, and the sentinel must not appear. A test that only shows the hook
denying a forbidden action proves nothing about the run where the hook never ran. A hook
also sees only the tool call: writes made by a script, a subprocess or another tool pass
it, so start the agent where it may write (its own worktree) and use file permissions or
a sandbox wherever access must be guaranteed.
