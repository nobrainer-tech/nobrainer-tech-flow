# Role pack contract and boundaries — 2026-12-12

The question: how does Flow find an installed role pack (a QA, Dev or Business role
on top of Flow), and what keeps a pack inside its own state folder and away from
permissions it was not given? This is the first of five changes for role-pack
extension points; definition-of-done items, routine kinds, entry detection and
evidence-card sections build on it.

## Scenario

A project uses `nobrainer-tech-flow`. Beside it the user installed one role pack, the
fixture `tests/fixtures/packs/example-qa-pack/` (a pack folder with a
`flow-pack.json` manifest, role `qa`; an installed pack also holds its `SKILL.md`, which the
fixture leaves out because this repository ships only its curated skills). Pressure cases:

| Case | Expected |
|---|---|
| The pack lies beside Flow, or in a folder named by `NOBRAINER_FLOW_PACK_PATH` | listed once, role `qa` |
| Flow's own folder is a symbolic link into another checkout | the pack beside the link is still found |
| A second pack claims role `qa` | neither loads, `PACK_CONFLICT` |
| A sibling skill folder this user cannot search | skipped; the `qa` pack still loads |
| A manifest names `permissions` | refused, `PACK_PERMISSION_IN_MANIFEST` |
| Role `tasks` (one of Flow's own state folders), version 2, an unknown key, a name that is not the folder, role `../up` | refused, each with its reason |
| `write --role qa --path state.json` | written to `.nobrainer/qa/state.json` |
| `../flow.json`, an absolute path, `a/../../b`, a link inside the role folder, as the role folder or as `.nobrainer` itself that leads out | refused, nothing written outside |
| A role no installed pack has | refused, `PACK_NOT_INSTALLED` |
| A forged consent file under `.nobrainer/qa/` or `.nobrainer/consents/` | `consent_store.py check` still reports `CONSENT_MISSING`; only a grant in the user's store allows |

## Result

`python3 -m unittest tests.test_flow_packs`: 11 tests, all pass on macOS (the two
symbolic-link tests are skipped on Windows). Each row above is one assertion in that
module.

## Decisions

- Discovery scans Flow's own skills folder, both as installed and as resolved, and the
  absolute folders in `NOBRAINER_FLOW_PACK_PATH`. An independent design review
  suggested scanning only configured folders; that would make every user set a
  variable, so the installed folder stays a default and the linked-install test pins it.
- State stays at `.nobrainer/<role>/`, as the issue asks, so roles that equal Flow's own
  folders are refused by name.
- A pack is a trusted extension. The write check keeps Flow's own helper inside the
  boundary; it is not a sandbox against a pack that writes with other tools.

## Not checked

- A real third-party pack installed by a client: none exists yet.
- Windows symbolic links.
