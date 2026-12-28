# A DoD item with several commands runs all of them — 2026-12-22

The question: does `nobrainer-tech-flow`'s `flow_dod.py check` run every command of an item, such as
"- [ ] checks pass `$ validate` `$ run the tests`"?

Before: no. It took the first command and printed `PASS` for the whole item. Found on a real pull request: the item
named the validator and a test module, the module failed, and the check still said `DOD_PASS`. CI and
the review caught it.

| Item | Before | After |
|---|---|---|
| both commands pass | PASS | PASS |
| the second command fails | **PASS** | FAIL |
| the first command fails | FAIL | FAIL |
| a `DoD:` line whose second command fails | **PASS** | FAIL |

`tests/test_dod_commands.py` holds these cases. The commands run one by one, each with its own time limit, and the
first failure decides the item. A pass stored earlier for an item with several commands no longer counts: the
check reads `CHANGED_DOD` and has to run again.

Not tested: whether any earlier merge relied on such a pass. Items with one command behave as before.
