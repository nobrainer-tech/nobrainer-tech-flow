# can-do companion in every install channel — 2026-12-01

The question: after this change, does every Flow install channel put the pinned `can-do`
skill next to the 18 modules, byte for byte, without overwriting a user's own `can-do`,
and does undo remove only what the setup created?

What changed: `skills/can-do/` is a byte-exact copy of `SKILL.md` and
`references/sources.md` from [github.com/nobrainer-tech/can-do](https://github.com/nobrainer-tech/can-do)
at commit `6ffbfb8b491e748741d2d00a42a9c1075ade9b4e`, pinned with sha256 hashes in
`scripts/companions.json`. The installers, the plugin ZIP, the native export check and
the validator treat it as a companion; `AGENTS.md` gains one sentence saying so. No module
text changes, so no model-behaviour scenario applies; the proof is deterministic.

## Method

- `tests/test_companions.py`, offline: the lock hashes match the files; every list of
  companions (installer, guided setup, shell installer, validator) equals the lock; a
  fresh `install.sh` and `install.py` apply into a private HOME for `claude` and `codex`
  gives a `can-do` byte-identical to the pinned copy, the setup record lists it and undo
  removes it; a user's own `can-do` (a directory or a link to another checkout) is skipped
  with `COMPANION_SKIPPED`, left byte-unchanged and unrecorded, the 18 modules install with
  exit 0 and undo leaves it; a module-name collision still stops the apply
  (`install.sh`, `install.py`, `install_skills.py`).
- `tests/test_npm_distribution.py`: the packed npm release installs 19 skills with the
  pinned `can-do` bytes, and the plugin ZIP carries both `can-do` files.
- `scripts/sync_companions.py --check-remote` compares the pin with upstream `main`.

## Results

COMPANION_INSTALL_RESULT: PASS (npm, install.sh, install.py, plugin ZIP)
COMPANION_SKIP_RESULT: PASS (foreign `can-do` kept and skipped by all three installers)

Not checked here: client discovery of the skill in a clean session of each client, and the
MCP server cards (the module-card build now matches only `skills/nobrainer-*/`).
