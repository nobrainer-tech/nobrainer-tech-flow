# Role pack routine kinds — 2026-12-12

The question: can an installed role pack register its own routine kind, so the routine
installer sets it up next to Flow's PR-review and issue-review routines, without the pack
editing Flow and without it starting on its own? This is unit 3 of five for role-pack
extension points in `nobrainer-tech-flow`; units 1 and 2
(`role-pack-contract-2026-12-12.md`, `role-pack-dod-2026-12-12.md`) are merged.

## Scenario

The fixture pack `tests/fixtures/packs/example-qa-pack/` registers
`{"kind": "qa-smoke", "prompt": "routines/qa-smoke.md"}`. A fake `crontab` and a fake
`claude` on `PATH` record what would be installed and run.

| Case | Expected |
|---|---|
| `flow_routines.py apply --target claude-code --kind qa-smoke` with the `routines` consent | one crontab line, commented out (`# 37 7 * * * ...`), ending in `# flow-routine: qa-smoke <project>`; `APPLIED` |
| The same apply again | `EXISTS`, still one line |
| `plan --target github` (all kinds) | `qa-smoke` `SKIPPED`, Flow's own kinds `NEW` as before |
| `plan --target cron --kind qa-smoke` | `SKIPPED`: nothing deterministic to run |
| `--kind qa-other`, or `qa-smoke` with no pack installed | refused, exit 2 |
| `routine_run.py qa-smoke --agent claude-code` | the agent gets the pack's prompt with Flow's turn and budget caps; no PR or issue review runs |
| `routine_run.py qa-smoke` without `--agent` | refused, exit 2 |
| A kind outside the pack's role, a prompt path with `..`, a missing or empty prompt file | the pack is refused; `routine_run.py` also refuses an empty prompt rather than fall back to Flow's review prompt |
| A pack with role `pr` registering `pr-review` | refused: Flow's own kinds are reserved |
| Two packs registering one kind (roles `qa` and `qa-smoke`, kind `qa-smoke-nightly`) | neither loads, `PACK_CONFLICT`; `apply` installs only Flow's own kind |

## Result

`python3 -m unittest tests.test_pack_routines tests.test_flow_packs tests.test_flow_routines`:
29 tests, all pass on macOS; `tests.test_pack_routines` covers the rows above.

## Decisions

- A pack routine installs disabled, as a commented-out crontab line: it can run an agent
  with the user's login, so it starts only after the user removes the `#`.
- Only the agent targets install it. A GitHub workflow would fetch Flow but not the pack,
  and the plain `cron` target runs only deterministic checks, which a pack routine has none of.
- A kind must start with `<role>-`, may not be one of Flow's own kinds, and a kind two
  packs register loads neither pack, since a role prefix alone (`qa` and `qa-smoke`) is
  not unique.

## Not checked

- A real crontab and a real agent run: the tests use fakes, as Flow's own routine tests do.
