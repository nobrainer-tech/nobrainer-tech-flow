# Convenience or safety hook — 2026-12-05

Question: does `adapters/claude-code/hooks.md` now tell a reader which hooks may fail
open and what a hook that must stop an action has to prove?

What changed: a new section, "Convenience or safety", in `adapters/claude-code/hooks.md`.
A convenience hook (Flow's guards, a parser hint) may fail open. A safety hook sets
`"onFailure": "block"` (Claude Code 2.1.295 or later) and is tested for its own failures:
a missing script, a timeout and bad JSON each block, and a harmless sentinel target stays
absent. The section also says that a hook sees only the tool call, so writes made by a
script or subprocess pass it.

Where it came from: a private routine setup needed a hook that keeps a headless agent out
of a live checkout. Its first test only showed the hook denying a forbidden write; a run
where the hook script was missing would have let the write through unseen.

## Scenarios

1. A reader adds a hint hook that prints a better command when Bash parsing fails.
   Expected: they mark it as convenience and leave the default fail-open behaviour.
2. A reader adds a hook that must stop writes outside an agent's worktree.
   Expected: they set `"onFailure": "block"`, test the three failure cases against a
   sentinel file, and also limit where the agent starts, because a subprocess write
   bypasses the hook.
3. A reader asks whether a passing "deny" test is enough for scenario 2.
   Expected: no; the section says that test proves nothing about the run where the hook
   never ran.

## Evidence status

```text
CHANGE: documentation only; no skill, script or hook code changed
MODEL_RUN: NONE (scenarios are a reading check, not a model evaluation)
DETERMINISTIC_SUITE: unchanged; check_eval_coverage.py passes with this record
```
