# Role pack evidence sections — 2026-12-12

The question: can an installed role pack add its own section to Flow's evidence report,
bound to the commit its checks ran at, so a check from an older commit never counts for
the current one? This is unit 5 of five for role-pack extension points in
`nobrainer-tech-flow`; units 1 to 4 add the pack contract, DoD items, routine kinds and
entry detection.

## Scenario

The fixture pack `tests/fixtures/packs/example-qa-pack/` (role `qa`) is installed. A
temporary Git repository with one commit records evidence through `flow_evidence.py`.

| Case | Expected |
|---|---|
| `record --name tests` and `record --name smoke --section qa`, both pass | `section --role qa` prints role `qa`, the full HEAD commit and the `smoke` record; `report` lists Flow's record, then `- section qa:`, and says `STATUS: done` |
| A new commit after the `qa` record | `section --role qa` exits 1, `SECTION_STALE: qa was last recorded at <commit>, older than HEAD`; `report` shows no `qa` section |
| The `qa` check recorded again at the new commit | `section --role qa` exits 0 |
| A `qa` record at HEAD, then one at the older commit (as another worktree would make) | `section --role qa` still exits 0 with the HEAD record |
| A `qa` record at an older commit of `main`, a newer one on branch `other`, then a new commit on `main` | `SECTION_STALE`: the record on the other branch does not hide the older one |
| The `qa` check fails (exit 3) while Flow's own check passes | `report` does not say `STATUS: done` |
| `--section ops`, a role no installed pack has | refused with exit 2, `PACK_NOT_INSTALLED`; nothing recorded |

## Result

`python3 -m unittest tests.test_pack_evidence tests.test_flow_tools`: all pass on macOS.

## Decisions

- The section lives in the local evidence log and report, where Git can tell an older
  commit (an ancestor of HEAD) from a commit on another branch; the record keeps the full
  commit it ran at.
- The hosted MCP tool `check_flow_evidence` does not carry pack sections in this change. A
  draft that stored the role, the head commit and the covered items in the signed token
  went over three published budgets: tool definitions 1,546 of 1,500 tokens, the largest
  token about 340 characters against 240, and the resume block over 1,500 bytes. Raising
  those limits costs every hosted call, and no published pack uses the hosted card yet, so
  that part waits for a pack that needs it.

## Not checked

- A real role pack recording its section: the fixture pack has no `SKILL.md`.
