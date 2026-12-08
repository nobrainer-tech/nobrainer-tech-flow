# NoBrainer Sessions receive audit

MAIN runs this audit on every worker report from the [protocol](protocol.md)
before any state advance, and keeps the retry record below for a failed unit.

## RECEIVE_AUDIT checklist

MAIN verifies from independent readback:

1. expected session and completed turn;
2. registry identity, CHECKOUT, base and HEAD;
3. task, allowed transition, write scope and changed paths;
4. frozen inputs, exact context source/hash/readback, start manifest and close evidence;
5. reproducible test, verifier, build/runtime and quality evidence;
6. `SESSION_HEALTH_GATE` is recorded for required events; `UNKNOWN` or
   `UNSUPPORTED` lowers health proof but missing optional telemetry does not
   block safe work. Missing enforcement of an explicitly required hard budget
   blocks the dependent action. `WARNING` restricts dispatch, and a
   `ROTATE_REQUIRED` checkpoint ends the turn;
7. `RUNTIME_RELEASE` is independently read back; `NOT_RELEASED` or active
   owned workers blocks a clean-release claim;
8. no hidden writer, task, side effect, secret, or scope expansion;
9. lease passes: `RELEASED`, or independently verified `NOT_HELD` or
   `UNSUPPORTED`; `NOT_RELEASED_WITH_REASON` always blocks advancement; when
   fencing is supported, the fencing epoch must also be valid;
10. message and payload identity, idempotency ID, delivery receipt and ACK, or
   honest `UNSUPPORTED`/`NOT_SENT`; uncertain delivery blocks retry and advance.

Only MAIN updates canonical execution state. A worker's `NEXT_ACTION` is a
recommendation, not a command.

## Retry and recovery record

```text
ATTEMPT_NO: <integer>
LAST_BLOCKER_FINGERPRINT: <stable fingerprint>
LAST_BLOCKER_EVIDENCE: <path/reference>
SESSION_HEALTH_GATE: <last event/result/evidence pointer>
RUNTIME_RELEASE: <result/evidence pointer>
NEW_EVIDENCE_REQUIRED: YES | NO
RECOVERY_OWNER: <owner/session>
RETRY_BUDGET: <integer>
CHECKPOINT: <path/reference or NONE>
ROLLBACK: <procedure>
ROLLBACK_READBACK: <evidence pointer>
USER_REMEDIATION: <one action or NONE>
```

Do not repeat an unchanged failure after the retry budget or without new
evidence. A timeout, partial output, dead session, or exhausted retry is not
success.
