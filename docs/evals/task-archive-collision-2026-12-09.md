# Failed task close keeps the earlier record — 2026-12-09

Question (issue #230): when resuming or closing a task fails, do Flow's own tools leave the
goal file, the evidence and the existing archive record exactly as they were?

Changed skill: `nobrainer-tech-flow` (`scripts/flow_tasks.py`, `references/tools.md`).

## What was checked on `main` at 8f63e51

- `flow_guard.py` (the session hook that lists active goal files after compaction or
  resume) and `nobrainer-sessions/scripts/restart_gate.py` (the takeover decision) only
  read. Neither opens a file for writing, so a failed resume through them cannot change a
  goal file, its CHECKPOINT or its NEXT_SAFE_ACTION.
- Matching the GOAL_ID on resume is the model's step ("verify takeover by ID"). No
  deterministic tool compares a resumed GOAL_ID with the file, so that part needs a
  model-run scenario and is not measured here.
- `flow_tasks.py close` is the one tool that archives task state. It deleted the
  registered temporary paths first, then wrote `tasks/archive/<id>.md` and
  `<id>.temp.json` with no check for an existing record.

Reproduction on the old code, in a temporary repository: an archive record
`GOAL_ID: earlier / NEXT_SAFE_ACTION: earlier record` under the task's id, then
`close <id>`. Result: exit 0, the registered scratch folder deleted, the earlier record
replaced by the new task text, no warning.

## Change

`close` now checks both archive slots before anything else. When either exists it stops
with exit 2 and `TASK_NOT_CHANGED: archive slot taken by an earlier record: ...; nothing
deleted or moved`. `--dry-run` reports the same. `new` already skipped ids present in
the archive, so the slot is only taken when a task file was restored or copied by hand.

## Scenarios (`tests/test_flow_tasks.py`)

| Fixture | Expected | Old code | New code |
|---|---|---|---|
| Archive holds `<id>.md` | exit 2; earlier record, task file and registry byte-identical; scratch kept | exit 0, record overwritten, scratch deleted | pass |
| Archive holds `<id>.temp.json` | same | registry overwritten | pass |
| Same two with `--dry-run` | exit 2, nothing changed | exit 0 | pass |
| Slot freed again | close succeeds | - | pass |
| The ten existing close and register scenarios | unchanged | pass | pass |

## Not measured

- The GOAL_ID mismatch on resume in a real client (model behavior).
- Atomicity under a crash between the scratch deletion and the archive write: one
  fixture of one tool, not a guarantee for every failure.
