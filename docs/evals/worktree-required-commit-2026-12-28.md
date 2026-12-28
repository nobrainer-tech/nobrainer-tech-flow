# Worktree start: is the required commit in the base? (2026-12-28)

Changed skill: `skills/nobrainer-tech-flow` (`references/worktrees.md`, "Start from the
current remote default", new step 5). The brief of the unattended runner carries the same
check, because its worker may never open that reference.

## Scenario

A task worktree starts from the freshly fetched default branch of the remote. A task that
resumes approved work can depend on a commit, such as a plan, that exists only on a local
branch. Another open-source workflow project fixed a case of this kind in its own worktree
step (sources in [issue #330](https://github.com/nobrainer-tech/nobrainer-tech-flow/issues/330)).
That is their report, so the question here was whether Flow's own steps notice it.

## Method

[`fixture.py`](artifacts/worktree-base/fixture.py) builds a bare remote and two clones in a
temporary folder. The original checkout is dirty and its `main` has diverged from the
remote. For each scenario the script creates the worktree, verifies what step 4 asks for
(registered, right branch, HEAD equal to the chosen base, clean), then runs
`git merge-base --is-ancestor <required> HEAD`. It uses local Git only, no model.

```bash
python3 docs/evals/artifacts/worktree-base/fixture.py
```

## Result

| Scenario | Before: step 4 | Ancestry exit | After: step 5 |
|---|---|---|---|
| 1. New task, only unrelated local commits | passes | not run | continue |
| 2. Resumed task, plan only on a local branch | **passes** | 1 | same content not found: no edit, report both commits |
| 3a. Required commit already in the base | passes | 0 | continue |
| 3b. Owner chose the plan's branch as the base | passes | 0 | continue |
| 4. Required commit unknown to the clone | **passes** | 128 | same content not found: no edit, report it as unknown |
| 5. Plan squash-merged into the base | passes | 1 | same content found, continue |

Scenarios 2 and 4 confirm the gap: every fact step 4 checks was correct, and the worktree
lacked the commit the task needed. In all six the original checkout kept its branch, its
branches kept their commits and its unsaved edit stayed.

## Decision

Add the check only for a commit that the owner, the task or its record names. The fresh
remote default stays the base for new work. Scenario 1 is the reason for that limit: a
check of every local commit would stop tasks that need none of them. Scenario 5 is the
reason for the squash and rebase clause. It covers exit 128 too: a fresh clone made after the
plan's branch was deleted holds the squashed content but not the original commit.

## Limits

- The "Before" and "Ancestry exit" columns are measured. The "After" column is what the new
  text prescribes for that exit code; no agent was run, so whether a client follows it, or
  recognizes the commit a task depends on, is not measured.
- Shallow clones were not tested. There Git can lack the history that would prove ancestry.
