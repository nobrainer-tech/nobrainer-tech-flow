# Plugin directory blockers — 2026-12-06

Question: what keeps the Claude plugin directory from listing Flow, and does the next
export avoid it?

Observed in the directory's submission page on 2026-12-06: v2.14.0 at `6bbe70a` and again
at `86a5361` of `nobrainer-tech-flow-plugin` were refused by the automatic policy:

1. "Files outside the allowed list accepted only from Verified organizations": the copy
   held `AGENTS.md` (kept by `export_native.py`) and later `CLAUDE.md`.
2. "May use a credential from the user's machine" in `skills/nobrainer-sessions/SKILL.md`,
   which reads no credential. The skill called a lease fencing value a "token" and a
   delivery identifier an "idempotency key".

What changed:

- `scripts/export_native.py` no longer keeps `AGENTS.md`; agent instruction files in the
  current copy are dropped by the in-place export.
- `scripts/verify_native_export.py` refuses `AGENTS.md`, `CLAUDE.md`, `CLAUDE.local.md`
  and `.claude/rules/` files anywhere in the copy, so its CI fails if one comes back.
- `nobrainer-sessions` (SKILL.md, `references/protocol.md`, `references/transport.md`)
  says "epoch number" for the fencing value and "idempotency ID" for the delivery
  identifier. Model-token wording elsewhere is unchanged.
- `docs/RELEASING.md` step 4 matches the exporter.

## Scenarios

1. Export from a copy that holds `AGENTS.md` and `CLAUDE.md`.
   Expected: the output holds neither and passes the verifier.
2. Someone adds `AGENTS.md`, `CLAUDE.md`, `CLAUDE.local.md` or `.claude/rules/x.md` to the copy.
   Expected: the verifier names each as an agent instruction file.
3. A reader follows the lease and transport rules of `nobrainer-sessions`.
   Expected: the same rules as before; only the names of the fencing value and the
   delivery identifier changed.

## Evidence status

```text
TESTS: tests/test_native_export.py covers 1 and 2
DIRECTORY_RESCAN: NOT_RUN until the 2.15.0 copy is pushed; finding 2 is a probable trigger, not a confirmed one
MODEL_RUN: NONE
```
