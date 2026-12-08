# Model readback mismatch — 2026-12-08

Question (issue #228): does Flow detect a silent fallback of model settings, where a host
accepts a delegated unit but runs it on another model or setting?

Baseline on `main` at 7e4a8a5, the three cases from the issue:

1. Supported setting, readback matches: covered. The worker report has
   `MODEL_READBACK: VERIFIED`, and `model-routing.md` counts only a readback as proof.
2. The host does not expose the setting: covered. `UNKNOWN` or `UNSUPPORTED` keeps the
   claim `UNVERIFIED`; Sessions and Dispatcher forbid a silent substitution.
3. The host accepts the call but reads back another model (a retired model ID that a
   provider keeps accepting and routes to its successor): gap. `MODEL_READBACK` had only
   `VERIFIED | UNSUPPORTED | UNKNOWN`, so a worker had no value for a readback that disagrees,
   and `VERIFIED` ("a readback was made") was the easy wrong pick. Nothing said not to send
   a setting the host is known not to support when the model is a hard requirement.

What changed:

- `nobrainer-sessions/references/protocol.md`: `MODEL_READBACK: VERIFIED | MISMATCH |
  UNSUPPORTED | UNKNOWN`. The file was 341 lines, over the repo's 300-line limit; its
  RECEIVE_AUDIT checklist and retry record moved unchanged to `references/receive-audit.md`,
  linked from the protocol and from the skill.
- `nobrainer-sessions/SKILL.md`: a readback that names another model or setting than
  requested is `MISMATCH`, never proof.
- `nobrainer-tech-flow/references/model-routing.md`: the same rule, "even when transport
  succeeded", and under a hard model requirement a configuration the host is known not to
  support is not sent.

No dispatcher, flag, model table or adapter change: the issue asks for none, and a fixed
table of host capabilities would go stale.

## Scenarios (`tests/test_model_readback.py`)

1. The worker report's `MODEL_READBACK` field lists exactly `VERIFIED`, `MISMATCH`,
   `UNSUPPORTED`, `UNKNOWN`.
2. The model policy and the Sessions skill both say a mismatch is never proof; the policy
   says a known-unsupported configuration is not sent under a hard requirement.
3. The RECEIVE_AUDIT checklist and the retry record are in `receive-audit.md`, linked from the
   protocol and the skill; every Sessions file stays under 300 lines.
4. Holdout: the existing model-policy, session-lifecycle and session-restart assertions in
   `tests/test_suite.py` and `tests/test_session_lifecycle.py` pass unchanged against the
   shortened protocol.

## Evidence status

```text
TESTS: tests/test_model_readback.py, tests/test_suite.py, tests/test_session_lifecycle.py
MODEL_RUN: NONE (a reporting value and two policy sentences; no routing behavior changed)
CLIENT_RUNTIME: NOT_VERIFIED (no real host was asked for a mismatching readback)
```
