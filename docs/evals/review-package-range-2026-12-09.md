# Review package for a task's whole range — 2026-12-09

Question (issue #222): when a task spans several commits, does the reviewer get the whole
task, or only what `HEAD~1` happens to show?

Baseline on `main` at 951e959:

- Skill `nobrainer-review`, step 2, says to freeze the scope as an exact diff or PR base,
  but gives no tool for it.
- No script in `skills/` printed a BASE..HEAD package. A reviewer, or a worker handed
  `git diff HEAD~1`, saw only the last commit, missing the earlier ones and any fixes
  that came after the first review.

What changed:

- New `skills/nobrainer-tech-flow/scripts/review_package.py` (read-only). It prints:
  - the resolved BASE and HEAD;
  - the commit list;
  - `--stat`;
  - the full net diff of the range.
- It refuses, with exit 2 and `PACKAGE_BLOCKED`:
  - an unknown ref;
  - a BASE that is not an ancestor of HEAD;
  - an empty range.
- `WARNINGS` names everything the package leaves out:
  - uncommitted paths (`DIRTY`);
  - binary files (`BINARY`);
  - a diff cut at `--max-diff-bytes` (`TRUNCATED`).
- Every diff runs with `--no-ext-diff --no-textconv --no-relative --ignore-submodules=none`,
  and the dirty check with `--untracked-files=all`, so neither config nor attributes can
  drop files, swap content, hide uncommitted paths or start an outside command.
- Every package says it is review input, not a passed review, and that a new HEAD needs
  a new package.
- Skill `nobrainer-review`, step 2, points to the script for multi-commit tasks.

## Scenarios (`tests/test_review_package.py`, local git fixtures)

| Fixture | Expected |
|---|---|
| One commit | exit 0, `COMMITS: 1`, the change, `WARNINGS: none` |
| Several commits of one task | exit 0, both commits and both files in one net diff |
| Empty range | exit 2, `PACKAGE_BLOCKED: empty range` |
| HEAD from another branch; unknown ref | exit 2, `is not an ancestor`; `unknown ref` |
| Uncommitted changes | exit 0, `DIRTY: 2 …`, the uncommitted text absent |
| Fixes after the first review | the new package has the new HEAD and the fix; the old head's package is unchanged |
| A binary file and a long diff | `BINARY: … logo.bin`, `TRUNCATED: the diff shows 300 of …` |
| Read-only | `git status --ignored` and HEAD identical before and after |
| `diff.relative=true`, run from a subdirectory | files outside it still in the package (review finding) |
| A `textconv` diff driver on `*.py` | committed text shown, the driver never runs (review finding) |
| `diff.ignoreSubmodules=all`, a submodule pointer bumped | the pointer change shown (review finding) |
| `status.showUntrackedFiles=no`, an untracked file | still counted under `DIRTY` |

Holdout: `python3 scripts/validate_skills.py --suite` passes with the one added sentence in
`nobrainer-review`.

Not measured: whether seeded defects are found more often, or tokens saved, compared with
context assembled by hand. That needs model runs on frozen tasks; the issue lists it as
the comparison, and it stays open as a follow-up measurement, not a claim.

## Evidence status

```text
TESTS: tests/test_review_package.py
MODEL_RUN: NONE (deterministic helper; no review quality claim)
CLIENT_RUNTIME: NOT_NEEDED (a local git helper)
```
