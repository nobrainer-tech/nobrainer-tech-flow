# Merge gate: helper jobs that never hold a merge (2026-12-22)

Skill: `skills/nobrainer-tech-flow` (`scripts/flow_checks.py`, `scripts/flow_merge.py`,
`scripts/flow_config.py`, `references/config.md`).

**Report.** The gate printed `MERGE_READY` while a repository's only test job was queued.

**Cause.** The rule that every check on the head counts has been on `main` since 2026-12-15
([record](merge-gate-all-checks-2026-12-15.md)), but no release carries it. The reporting machine
ran 2.15.5, which has no `flow_checks.py`. The same open pull request, read by both copies at the
same minute, merge state `UNSTABLE`:

| Copy | Output |
|---|---|
| 2.15.5 | `MERGE_READY` |
| `main` at `d8c41e6` | `MERGE_NOT_READY: check(s) still running on the head: check` |

**What was still missing.** With every check counted, a broken helper job, such as one that posts a
comment, stops all merges until somebody repairs it. A project can now name such jobs in
`pr.optional_checks`.

**Considered and left out.** Asking GitHub which checks a branch rule requires, and counting every
check only where none is. It costs another request and lets a failed test through wherever the rule
names a different job. A required check still holds the merge through GitHub's own merge state, also
when the list names it.

| Scenario (`tests/test_flow_merge_checks.py`) | Before | After |
|---|---|---|
| Named helper job failed, cancelled or running; the test passed | held | ready |
| Test failed, and a helper job with a similar but different name failed | held | held, both named |
| Named job is required by the branch rule and failed (`BLOCKED`) | held | held |
| The list belongs to another repository than the pull request (`-R`) | held | held |
| Settings file written before the list existed | valid | valid, empty list |

Pending, failed, cancelled, skipped and no checks at all keep their earlier tests and results.

**Not tested.** The list on a live repository. An older installed copy reads a settings file with
the new key as invalid, so set the list only after every copy on the machine is updated.
