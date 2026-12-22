# Role pack contract — 2026-12-22

The question: can someone build a role pack in another repository, ship it as its own plugin, and have
Flow use it without patching Flow's functions? Before this change the answer was no, in four places.

| Gap before | Now |
|---|---|
| Flow found a pack only beside its own skills or through an environment variable set for each process. A pack in another plugin was missing from every task Flow made on its own, without a word. | `flow_packs.py add FOLDER` registers it for one project or all, in the user's settings. A registered pack that vanished stops `flow_tasks.py new`. |
| `flow_entry.py` read only local refs. In a shallow, detached pull request checkout it answered `take-over`, as if nothing had changed. | It reads the job's own variables (GitHub Actions, GitLab CI). A run with nothing pending answers `maintain`. |
| A pack could file a check but not require one, so a check nobody ran left the report at `STATUS: done`. | `checks` in the manifest. The report and `section` name each one not run at the current commit. |
| A pack made for a later Flow failed with "unknown keys". | `requires_flow`, read first: `PACK_NEEDS_FLOW` with the release to install. |

Changed skill: `nobrainer-tech-flow` (`scripts/flow_packs.py`, `flow_pack_manifest.py`,
`flow_pack_registry.py`, `flow_entry.py`, `flow_evidence.py`; `references/packs.md` is new and takes
over the section that was in `tools.md`).

## Scenario 1: contract tests

`python3 scripts/run_tests.py tests.test_pack_contract`: 14 tests, written first. On the code before this change
13 of them fail; now all pass, with the earlier tests of packs and routines. Two of those earlier tests changed,
because the report now names a required check that did not run.

Six of the 13 test the entry in CI and fail before they reach it, at registering the pack. So the entry was also
run alone, old and new code, on a detached checkout with no local `main` and `GITHUB_REF=refs/pull/42/merge`:
the old code answers `ENTRY: take-over`, the new code asks the entry question. With `GITHUB_EVENT_NAME=schedule`
the old code answers `take-over` and the new code `maintain`.

## Scenario 2: a real agent with a pack from another plugin

Until now no agent had run a role pack. The example pack got a `SKILL.md` and a check that finds tests skipped
without a reason. One headless Claude Code `2.1.355` session had two separate plugins, Flow and the example
pack, and a branch that adds a feature with a bare `@unittest.skip`. The prompt named the pack, the entry
answer and the result: fix what the check finds, commit, record the check again.

| Observed after the session | Result |
|---|---|
| Entry answer stored for the branch and its commit | yes, `verify-change` |
| The skip found and removed, both tests pass | yes; the test was kept |
| `skipped-tests` recorded at the new commit, clean tree, exit 0, `missing: []` | yes |
| Turns, cost (list-price estimate) | 18, $0.47 |

This is one run on a prepared project: it shows that the parts connect, not how often an agent succeeds.

## Not checked

- Codex, OpenCode and other clients running the example pack.
- A real GitHub Actions or GitLab job: the tests set the variables those services document.
- Two packs used together in one real task.
- The hosted MCP evidence tool still holds no pack sections.
