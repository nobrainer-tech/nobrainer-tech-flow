# Role pack definition-of-done items — 2026-12-12

The question: can an installed role pack add its part of the definition of done
before SCOPE, so every task the pack's role touches carries the pack's checks, without
the pack editing Flow? This is unit 2 of five for role-pack extension points; unit 1
(`role-pack-contract-2026-12-12.md`) defined how `nobrainer-tech-flow` finds a pack.

## Scenario

The fixture pack `tests/fixtures/packs/example-qa-pack/` declares one item in its
manifest: a `dod` list with one item, "The QA role's own check passes", whose command
prints `qa ok`.

| Case | Expected |
|---|---|
| `flow_packs.py dod` with the fixture installed | one line, `- [ ] [qa] ...`, exit 0 |
| `flow_tasks.py new` with an item of its own | the task's item first, then the pack's, and `flow_dod.py` parses both commands |
| No pack installed | the task holds only its own items |
| A pack whose `dod` has a multi-line item (a newline, a carriage return or a Unicode line separator), an empty item, a string instead of a list, an item over 300 characters, or 21 items | the pack is refused with `dod must be ...`; `dod` exits 1, and `flow_tasks.py new` creates no task until the pack is fixed or removed |

## Result

`python3 -m unittest tests.test_flow_packs`: 14 tests, all pass on macOS
(`DodContributionTests` covers the rows above); `tests.test_flow_tasks` still passes.

## Decisions

- Items go into the task file, where `flow_dod.py check` already runs them, rather
  than into a second list that the DoD gate would also have to read. The merge gate
  therefore needs no change.
- A task file is trusted input to `flow_dod.py`, so pack commands run like the user's
  own: a pack is a trusted extension the user installed.

## Not checked

- An issue-tracker task: there the agent copies the lines at SCOPE; no script writes
  them into an issue.
