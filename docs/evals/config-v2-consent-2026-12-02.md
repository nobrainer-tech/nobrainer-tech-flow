# Flow config v2 and the consent store — 2026-12-02

The question: can a project keep one Flow configuration that works from every
worktree, upgrade an existing v1 file without losing the decisions answer, keep task
files out of Git, and refuse actions that write outside the working copy unless the
user allowed them in a store the repository cannot forge?

What changed in `nobrainer-tech-flow`:

- `scripts/flow_config.py`: the v2 document (init, project, wiki, tracker, pr,
  context, workers, decisions, consents), strict validation, atomic writes, `migrate`,
  `set`, `exclude` and `paths`. State resolves to the main checkout through
  `git rev-parse --git-common-dir`.
- `scripts/consent_store.py`: per-user consent records outside the repository, with
  the user's words as required evidence, scope checks and `check` exit codes.
- `scripts/decision_config.py` and `typed_decisions.py` read v1 and v2 and default to
  the main checkout's config.
- `schemas/flow.schema.json` documents the format; `references/config.md` explains it;
  `optional-decisions.md` and `long-run-state.md` point to it.

No model-behaviour text changes beyond pointers, so the proof is deterministic.

## Method

`tests/test_flow_config.py`:

- the default document validates and leaves context thresholds to the host (`null`);
- the JSON schema's keys and enums equal the reference validator's;
- eight invalid documents are refused with a reason (unknown version, unknown key,
  bad tracker, priorities without issues, window bounds, a consent inside the repo,
  worker bounds);
- v1 -> v2 migration keeps the decisions, writes a byte backup, is idempotent, and
  `decision_config.py setup` does not ask again afterwards (ask once);
- invalid, unknown-version and non-JSON files are never overwritten by `migrate`,
  `set` or `decision_config.configure`;
- in a real repository with a linked worktree, both resolve the same config, the
  exclude is idempotent and `.nobrainer/` stays out of `git status`;
- consents: missing denies, a user grant allows, a changed target or branch denies,
  deny and revoke work, a grant without the user's words is refused, terminal
  evidence without a terminal is refused, CLI `check` exits 0 or 3.

Existing gates: `tests/test_decision_config.py`, `tests/test_typed_decisions.py`.

## Results

CONFIG_V2_RESULT: PASS (deterministic)
CONSENT_STORE_RESULT: PASS (deterministic)

Not checked here: a client session that runs init and then hits the consent gate;
both arrive in later changes (init wizard, hooks).
