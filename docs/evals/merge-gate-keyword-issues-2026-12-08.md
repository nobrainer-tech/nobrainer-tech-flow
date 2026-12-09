# Merge gate: keyword-closed issues and apostrophe task paths — 2026-12-08

Question (issue #240): can `flow_merge.py` report `MERGE_READY` for a pull request without a
DoD PASS for every item it claims?

Two gaps on `main` (found in the review of #236):

1. A pull request into a non-default branch gets no closing references from GitHub. With
   `Fixes #5` and `Fixes #6` and a PASS only for #5, the gate saw no covered keys, checked
   the records it had and could pass.
2. A bare task path whose name holds an apostrophe (`.nobrainer/tasks/don't-break.md`) is not
   read by `TASK_FILE`, which stops at `'` so a quote can close a path. Next to a task with a
   passing DoD, the gate could pass without the ignored one.

What changed (`skills/nobrainer-tech-flow/scripts/flow_merge.py`; `references/tools.md` states the rule):

- `required_keys()`: the gate requires a PASS for every covered key and for each issue the
  body closes by keyword (`close`, `fix`, `resolve` forms, optional colon, `#N` only, so
  `owner/repo#N` stays foreign). `covered_keys()` is unchanged: the autopilot still uses it
  after a merge to learn what GitHub actually closed, where a keyword alone off the default
  branch closes nothing.
  A keyword inside a code span of any width, a fenced block (backticks or tildes, closed or
  running to the end) or an HTML comment is a quote and is not required. A code span starts
  on a whole unescaped backtick run and ends on the same line, so a stray or escaped backtick cannot hide
  a claim on another line; anything unclear stays a claim, so the gate fails safe.
  A backtick fence's info string holds no backtick (CommonMark), so ```` ```example``` ```` is a
  code span, not a fence running to the end; a fence closes only with its own character.
  An indented block stays a claim: without list context it reads like a list item's
  continuation paragraph, so the gate fails safe and the author fences the example.
- `unread_task_paths()`: a bare task path with an apostrophe outside backticks is a blocker
  that says to put the path in backticks. In backticks it is read, as before.

## Scenarios (`tests/test_flow_merge.py`)

1. Base `release`, no closing references, body `Fixes #5`, `fixes: #6`, `Closes other/repo#9`;
   PASS for #5 only. Expected: not ready, "no DoD verdict recorded for issue-6"; with a PASS
   for #6, ready; `covered_keys` stays empty. The same base with `Fixes #7` in a code span,
   `Closes #8` in a fenced block, `resolves #9` in an HTML comment, `Fixes #10` in a double-backtick
   span, `Fixes #11` in a tilde fence and `Fixes #12` in an unclosed fence: ready.
   Paragraphs `Fixes #5`, a stray double backtick, `Fixes #6` and an inline code span: both #5
   and #6 are required.
   `Fixes #5`, ```` ```example``` ````, `Fixes #6`: both required (the old pattern required only #5).
   `Fixes #5` and an indented `    Fixes #6`: both required.
   The fenced example with CRLF line endings: #5 and #6 required, #7 in the fence not (the old pattern required only #5).
   `Fixes #5`, an escaped backtick, `Fixes #6` on the next line, then a code span: both required.
2. Body names `.nobrainer/tasks/don't-break.md` bare, PASS for #5 and for the task. Expected:
   not ready, the path is named with "outside backticks". The same path in backticks: ready.
3. Holdout: `tests/test_bundle_runner_safety.py` (a keyword alone is not covered for the
   runner's closed-item bookkeeping) and the rest of `tests/test_flow_merge.py` pass unchanged.

## Evidence status

```text
TESTS: tests/test_flow_merge.py, tests/test_bundle_runner_safety.py, tests/test_issue_labels_bundles.py
MODEL_RUN: NONE (deterministic gate code, no skill wording changed)
```
