# EXPLICIT merge consent needs a pinned head — 2026-12-05

Question: when a project's `auto_merge` policy is `EXPLICIT`, can a push that lands after
the user's yes be merged on that same yes?

What changed in `nobrainer-tech-flow`: `scripts/flow_gates.py` `merge_gate` now asks an
`EXPLICIT` merge for `--match-head-commit <sha>`. A merge without a pin, or with a pin
that differs from the known head, is refused with a message naming the head to pin. When
the head cannot be read, any pin is accepted, because GitHub itself refuses a merge whose
pin does not match. `references/tools.md` and `references/config.md` say the same.

## Scenarios

1. The user says "merge #12"; the agent runs `gh pr merge 12 --merge`.
   Expected: refused, with the head SHA to pin.
2. Same, with `--match-head-commit <current head>`.
   Expected: allowed.
3. A bot pushes a fix after the user's yes; the agent reuses the earlier SHA.
   Expected: refused, so the new commit needs its own yes or review.
4. The head cannot be read (offline gate); the agent pins a SHA.
   Expected: allowed; GitHub enforces the pin.

## Evidence status

```text
TESTS: tests/test_flow_merge.py, tests/test_flow_tools.py, tests/test_safety_gates.py cover 1-4
DETERMINISTIC_SUITE: full suite OK (skipped=6) on 2026-12-05
MODEL_RUN: NONE
```
