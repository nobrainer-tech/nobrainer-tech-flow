# Opt-in scenario check for spec acceptance criteria — 2026-12-09

Question (issue #225): can a deterministic, report-only check find acceptance criteria
that lack a stimulus or an observable result, in specs that opt in, without false
alarms and without migrating existing specs?

Changed skill: `nobrainer-spec-driven-development` (`scripts/spec_lint.py`,
`references/spec-template.md`, one line in `SKILL.md`).

## Baseline on `main` at ba56ef8

- The SDD skill requires every criterion to name reproducible evidence, but no script
  checks a spec file. The MCP `start_flow_task` lint sees only short DoD texts (vague,
  duplicate, missing target); it cannot read a spec and has no stimulus or result field.
- The repository's own specs (`docs/specs/`) use three shapes:
  - a REQ/ACC ledger table with evidence per row but no separate stimulus;
  - bulleted `AC01:` lines whose prose holds both trigger and result;
  - no acceptance list at all.
  None declares a profile.

## Change

- New `spec_lint.py`, standard library only.
- It acts only on `ACCEPTANCE_PROFILE: scenario` outside code blocks. It reads the
  table with the columns `ACCEPTANCE_ID | Stimulus | Expected result | Evidence`.
- It flags each empty, `<placeholder>` or filler-only cell ("and", "TBD", "-") as
  `MISSING_STIMULUS`, `MISSING_RESULT` or `MISSING_EVIDENCE`.
- Cells are judged by column, never by keywords, so no Gherkin and no English is
  required.
- Exit 0 always, 1 with `--strict` on findings, 2 for an unreadable file. Every report
  says a clean result is not ACCEPTED.

## Scenarios (`tests/test_spec_lint.py`)

| Fixture | Expected | Result |
|---|---|---|
| Complete scenario row | OK, no findings | pass |
| Empty stimulus; placeholder result | one finding each, named by AC | pass |
| Cells holding only "AND", "and TBD", "-" | three findings | pass |
| Table, or the profile line, only inside a code block | NO_SCENARIO_TABLE; SKIPPED | pass |
| Another profile; no profile with empty cells | SKIPPED | pass |
| A fully empty row | three findings for `row N`, not skipped as a separator | pass |
| A ``` block holding a ~~~ line; a ```` block holding a ``` line | a block closes only on a bare fence of its own character, at least as long | pass |
| A row written without outer pipes (`AC02 \| \| \|`) | still checked, three findings | pass |
| A cell holding an escaped pipe `a\|b` | stays one cell; a missing evidence cell is still found | pass |
| `**<stimulus>**`, `**TBD**`, `_TODO_` | three findings: emphasis is not content | pass |
| Evidence given as an autolink `<https://...>`; evidence `<evidence>` | OK; MISSING_EVIDENCE | pass |
| Polish criterion text | OK | pass |
| Every spec in `docs/specs/` | SKIPPED (no migration) | pass |
| `--strict`, clean spec, missing file | exit 1, 0, 2 | pass |

All seeded gaps were found and the correct rows raised no findings.

## Not measured

- Whether teams write better tests with the profile: the fixtures show the fields are
  filled, not that the test behind them is good.
- MCP: the remote server keeps its current lint; a spec file never reaches it.
