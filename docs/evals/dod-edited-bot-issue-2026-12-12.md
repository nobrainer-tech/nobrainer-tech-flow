# DoD of an issue a workflow opened — 2026-12-12

The question: a routine opens an issue as `github-actions[bot]`, and a maintainer then
writes a checkable DoD into its body. Can `flow_dod.py check --issue N` reach `PASS`, so a
pull request that says `Fixes #N` can reach `MERGE_READY`, without trusting text a
workflow wrote? Before this change it could not: the verdict depended only on the
issue's author, so every such pull request stayed `MERGE_NOT_READY`.

## Change

`nobrainer-tech-flow`'s `flow_dod.py`: when the author is not confirmed as a writer, one
GraphQL read returns the issue body and its last `editor`. The body counts as trusted
only when that editor has write, maintain or admin permission (the same
`collaborators/<login>/permission` check as for authors). Body and editor come from the
same read, so they describe one version. `flow_merge.py` already refuses a pass whose
DoD fingerprint changed, so a later edit cannot reuse it.

## Scenario and result

`python3 -m unittest tests.test_dod_edited_issue` (fake `gh`), all pass on macOS:

| Case | Expected | Observed |
|---|---|---|
| Bot author, body last saved by a user with write access | trusted | trusted |
| Bot author, body last saved by the bot (`github-actions`) | `UNTRUSTED` | untrusted |
| Bot author, body never edited | `UNTRUSTED` | untrusted |
| Bot author, body last saved by a user without write access | `UNTRUSTED` | untrusted |
| The GraphQL read fails | `UNTRUSTED` | untrusted |

`tests.test_safety_gates` (author-based trust) still passes unchanged.

Readback of the field on GitHub: the query used here returns `editor { login }` for a
real issue through `gh api graphql -F owner='{owner}' -F name='{repo}'`.

## Not checked

- A full routine-filed issue merged through `flow_merge.py` on GitHub: that comes with
  the first such pull request after this change.
