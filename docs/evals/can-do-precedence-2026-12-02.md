# can-do precedence in Flow — 2026-12-02

The question: when both `can-do` and Flow are installed, does every entry surface tell
the agent the same order of precedence (user and host instructions, then can-do on
behaviour, then Flow on procedure), and does Flow still carry a minimum contract when
can-do is absent?

What changed:

- `skills/nobrainer-tech-flow/SKILL.md` gains a short "Working method: can-do" section
  with the order and the soft "when installed" wording; "Work to done" says can-do owns
  that behaviour and stays as the fallback minimum. The entry skill has a hard budget
  (1600 words, 200 lines), so the pointer is paid for by dropping six sentences that
  can-do now owns: naming a safe assumption, pausing only invalidated work, asking only
  result-changing questions, summaries are not proof, the list of evidence levels, and
  timeouts never prove completion (can-do sections 3, 6, 11 and 15). Every sentence a
  test freezes stays.
- `references/delivery.md` and `references/communication.md` defer their behavioural
  prose to can-do and keep their procedural contracts (blocker format, status codes).
- `adapters/bootstrap.md` and the managed block of both installers name can-do softly.
  The bootstrap stays within its 220-word budget.
- `docs/SKILL_CURATION.md` records the ownership decision and its layers.

The pinned can-do bytes do not change in this PR (`scripts/companions.json` still points
at `6ffbfb8b`). The upstream additions in nobrainer-tech/can-do PR 8 are not merged yet;
the pin moves in a later change once they are.

## Method

- `tests/test_can_do_wiring.py` checks the order in `nobrainer-tech-flow`, the fallback
  wording, the bootstrap line, the identical managed-block line in `install_personalization.py`
  and `install.sh`, the curation record and that the delivery status codes remain.
- The existing gates still pass: `tests/test_work_to_done.py` (the fallback contract),
  `tests/test_adapters.py` (bootstrap budget and contracts), `tests/test_shell_installer.py`
  (both installers write the same block), `tests/test_personalization.py`.

## Results

CAN_DO_PRECEDENCE_RESULT: PASS (deterministic, all entry surfaces)

Not checked here: a clean session in each client that loads both skills and follows the
order under a real conflict. That is a model-behaviour check for the release gate.
