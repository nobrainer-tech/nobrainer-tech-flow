# Strict show for the decisions configuration — 2026-12-09

Question (issue #223): can a doctor or CI step tell a broken decisions configuration from
a healthy one, without changing the fallback ordinary work relies on?

Baseline on `main` at ef60f49:

- `decision_config.py show` on broken JSON, a schema error or an unreadable path prints
  `INVALID_CONFIG_CORE_FALLBACK`, leaves the file's bytes alone and exits 0, the same exit
  code as a healthy file. A script that checks only the exit status cannot notice it.
- `flow_config.py show` already exits 2 for an invalid file. It reports the whole v2
  document, though, while `optional-decisions.md` names `decision_config.py show` as the
  decisions check, and that command had no machine-readable failure.

What changed (skill `nobrainer-tech-flow`):

- `decision_config.py show --strict` prints the same JSON as `show` and exits 2 only for
  `INVALID_CONFIG_CORE_FALLBACK`. A missing file (`DEFAULT_CORE`) and a valid file
  (`CONFIGURED`) exit 0.
- Plain `show`, `setup`, `set` and the runtime fallback are unchanged; the default exit code
  stays 0, so existing callers do not break.
- `optional-decisions.md` documents the flag.

## Scenarios (`tests/test_decision_config_strict.py`)

Each case runs `show --strict` and plain `show` on the same file, and checks:

- the exit code;
- the status;
- that both print the same output;
- that the file's bytes are unchanged;
- that a value planted in the file never appears in the output.

| Case | Status | `show --strict` | plain `show` |
|---|---|---|---|
| Missing file | `DEFAULT_CORE` | 0 | 0 |
| Valid core file | `CONFIGURED` | 0 | 0 |
| Broken JSON | `INVALID_CONFIG_CORE_FALLBACK` | 2 | 0 |
| Schema error (an unknown provider) | `INVALID_CONFIG_CORE_FALLBACK` | 2 | 0 |
| Unreadable (a directory at the path) | `INVALID_CONFIG_CORE_FALLBACK` | 2 | 0 |

Holdout: the 7 existing tests in `tests/test_decision_config.py` pass unchanged. They cover:

- setup idempotence;
- the copy without the runner;
- the missing file;
- a remembered decline;
- invalid input keeping the old bytes;
- the corrupt-file fallback;
- a file older than the autopilot section.

## Evidence status

```text
TESTS: tests/test_decision_config_strict.py, tests/test_decision_config.py
MODEL_RUN: NONE (a CLI exit code; no routing or prompt changed)
CLIENT_RUNTIME: NOT_NEEDED (a local helper; no client loads it differently)
```
