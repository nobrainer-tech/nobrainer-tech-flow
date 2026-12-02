# Independent review fixes: worktrees, queue, DoD, wiki tidy, release gates — 2026-12-02

Source: an independent review of `v2.13.1..41a8ea1` (22 findings). The safety and
consent gates are in `review-fixes-safety-gates-2026-12-02.md`; finding 19 (the init
wizard) is fixed with the wiki-location change in `nobrainer-tech-flow` `flow_init.py`.

Each finding got a test first (`tests/test_review_fixes.py`, `tests/test_flow_init.py`).
On the parent branch the new worktree, queue, DoD, config, release-gate and companion
tests failed (7 failures, 2 errors from the changed signatures); the eval-runner cases
were not run on the old code because the old runner would delete folders and start paid
client runs, so for findings 8 and 18 the failure is read from the old source
(`shutil.rmtree` of existing targets, `return 0` after harness errors).

| Finding | Scenario that failed | Fix |
|---|---|---|
| 2 (P0) | a merged worktree's ignored notes file was deleted by `git worktree remove` | ignored files other than regenerable caches and builds keep the worktree, with the names in the report |
| 8 (P0) | an existing eval folder lost its `skills-*` trees and earlier results | the runner needs a new or empty folder and never deletes one |
| 10 (P1) | `--gh` pruned a worktree whose PR merged into `integration` | the PR must target the requested base and its merge commit must be on `origin/<base>` |
| 11 (P1) | the additions-only gate said PASS with nothing compared | a companion new since the base is compared with `--companion-baseline NAME=REF` from its upstream; without one the gate is NOT_RUN (fails with `--release`) |
| 12 (P1) | a second runner could unlink a lock it thought stale and both claim one task | the queue lock is an OS lock on a stable file (`flow_lock.py`) |
| 13 (P1) | an edited DoD kept the old PASS at the same commit | the result stores a DoD fingerprint; `status` reports `CHANGED_DOD` |
| 14 (P1) | an audit wrote its report and stamp into an external wiki | `nobrainer-wiki` `wiki_tidy.py`: stamp, lock and report live in one local state folder per wiki, outside it |
| 15 (P1) | an upstream without a locked file left a half-replaced companion | all files are staged and checked before the installed copy is replaced |
| 17 (P1) | two startups could tidy twice in one interval | the run checks the stamp again under the lock |
| 18 (P1) | runs without a result still exited 0 | the runner exits 1 and says how many runs failed |
| 20 (P2) | "`CLEAN_CLIENT_BEHAVIOUR: PASS` was not achieved" passed | the verdict must be its own line |
| 21 (P2) | `priority: high` counted as unlabelled | whitespace after the separator is accepted |
| 22 (P2) | a CRLF v1 file got an LF backup | the backup is the original bytes |

Real run of finding 11 against the upstream `can-do` repository: with
`--companion-baseline can-do=6ffbfb8~1` the gate reports two reworded lines in
`SKILL.md`; the lock still pins `6ffbfb8` (can-do PR 7), while can-do `main` has moved
to the WP1 additions. Choosing the release baseline is the maintainer's call.

Bot review of the first push found two gaps, each with a failing test first
(`tests/test_review_followups.py`): the staged companion and the backup lived in the
system temporary folder, so the rename failed when that is another filesystem; and the
tidy state was per project, so a newly connected wiki inherited the old stamp and two
projects sharing a wiki held different locks. Now staging happens beside the installed
skill, and the tidy state is keyed by the wiki (`wiki_tidy.default_state`) for every
entry point.

## Results

REVIEW_FIXES_TOOLS_RESULT: PASS (12 new tests plus 2 updated tidy tests)

Not checked here: Windows locking in CI; a live `gh pr list` for finding 10 (mocked).
