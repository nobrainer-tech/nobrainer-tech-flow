# Role pack entry detection — 2026-12-12

The question: when a role pack (QA, Dev, Business) starts work in a project, can Flow tell
it whether it is starting from zero, taking over existing code, verifying one change or
maintaining what it already knows? It should ask the user only when the signals conflict,
ask once, and keep the answer in the pack's own state folder. This is unit 4 of five for
role-pack extension points in `nobrainer-tech-flow`; units 1 to 3
(`role-pack-contract-2026-12-12.md`, `role-pack-dod-2026-12-12.md`,
`role-pack-routines-2026-12-12.md`) are merged.

## Scenario

The fixture pack `tests/fixtures/packs/example-qa-pack/` (role `qa`) is installed. A fresh
Git repository with branch `main` is changed step by step, and
`flow_entry.py --role qa` is asked each time.

| Case | Expected |
|---|---|
| No commits; then only `README.md` and `.gitignore` committed | `ENTRY: from-zero` |
| `app.py` committed, no `.nobrainer/qa/state.json` | `ENTRY: take-over`; nothing written |
| The role has a state file, the tree is clean (the untracked `.nobrainer/` folder aside) | `maintain` |
| Same, on a branch with a commit not on `main` | `verify-change` |
| No state file, `app.py` edited and not committed | exit 3, `ENTRY_QUESTION: take over the whole project, or verify only the change on branch main?`, `OPTIONS: take-over verify-change`; nothing written |
| `--answer take-over` | `ENTRY: take-over (answer)`; `state.json` holds `entry` with the mode, branch and head |
| Asked again on the same branch with the change still pending | `take-over (answer)`, no second question |
| The change committed on `main` | `maintain`: the answer applied only while that change was pending |
| Then an unrelated edit on `main` | `verify-change`: the old answer does not come back |
| `take-over` answered on branch `feature`; one more commit there | still `take-over (answer)` |
| `feature` merged into `main`, deleted and started again with a new commit | `verify-change`: a new change |
| A new branch `feature` with uncommitted edits answered `take-over`, then those edits committed | still `take-over (answer)`: the change is not on `main` yet |
| Only `README.md` committed, a new untracked `app.py` | the question: untracked code counts as code |
| `--answer` with no open question | refused, `ENTRY_NO_QUESTION` |
| The pack added its own key to `state.json` | the key is kept; the stored answer still applies |
| `state.json` is a JSON list | refused, `ENTRY_STATE_INVALID`; the file is left as it is |
| `--role ops`, which no installed pack has | refused, `PACK_NOT_INSTALLED`; no `.nobrainer/` folder created |

## Result

`python3 -m unittest tests.test_pack_entry tests.test_flow_packs`: all pass on macOS;
`tests.test_pack_entry` covers the rows above.

## Decisions

- Signals are local Git facts only (tracked files, `git status`, commits ahead of the
  default branch from `origin/HEAD`, else `main` or `master`), so detection works offline
  and costs no model call.
- Only "a role new to the project meets a pending change" is a conflict: every other
  combination has one sensible mode. A repository with uncommitted code and no commits is
  `take-over`, because that code may predate the repository.
- The answer is bound to the change it was given for: the same branch, still pending,
  and either the same commit or commits on top of it whose first one the default branch
  has not taken in (the answered commit itself may already be on it, as on a new branch).
  Once that change is committed on the default branch or merged into it, the ordinary
  signals decide again. Detection never writes; only
  `--answer` writes, through the same `.nobrainer/<role>/` boundary as `flow_packs.py write`.

## Not checked

- A real role pack calling the script at entry: the fixture pack has no `SKILL.md`, so
  the call that a real pack makes at entry is documented in `references/tools.md`, not run here.
