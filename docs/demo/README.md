# Done-gate demo

The animation at the top of the [README](../../README.md) shows Flow refusing a
"done" that the evidence does not support. This page records what was run, under
which conditions, and how to repeat it.

## The task, fixed before the run

- Outcome: `parse('2026-02-30') raises ValueError for library users`.
- Definition of Done: one item, `AC01`, "new unit test for 2026-02-30 passes",
  proved by a test.

Both are sent in the first call (`start_flow_task`), before any evidence exists.

## What happens

| Step | Call | Input | Flow's answer |
|---|---|---|---|
| 1 | `start_flow_task` | outcome and DoD above | path `QUICK`, item `AC01` (test, local) |
| 2 | `check_flow_evidence` | `pytest -q`, exit `0`, log ends `1 failed, 4 passed` | `REJECTED`, `EXIT_OUTPUT_CONFLICT` |
| 3 | `check_flow_done` | none | `NOT_DONE`, missing `AC01` |
| 4 | `check_flow_evidence` | `pytest -q`, exit `0`, `5 passed` | `ACCEPTED` |
| 5 | `check_flow_done` | none | `DONE` with a receipt |
| 6 | `draft_flow_handoff` | the receipt | the handoff below |

Every answer is stored verbatim in
[`done-gate-transcript.json`](done-gate-transcript.json); only signed tokens are
shortened to `nbf1.<token>` and `nbr1.<receipt>`.

The handoff Flow drafts from the receipt lists the proof, what was not checked
and where the evidence came from (an excerpt; the full text, with its empty
"Delivered", "Decisions left to you" and "Next action" sections for the agent to
fill, is the last call in the transcript):

```text
## Proof
- AC01 test, local, accepted (digest 13848f53): <command and result>

## Not checked
- Nothing

Contract 2fbe69cd, Flow 2.15.5. Evidence was reported by the agent; the server
checked consistency, not truth.
```

## Run conditions

| | |
|---|---|
| Server | `https://mcp.nobrainer.tech/mcp`, free, no sign-in, read-only tools |
| Server version | `1.0.0+flow.2.15.5` (Flow 2.15.5) |
| MCP protocol | `2025-06-18` |
| Captured | 2026-12-11 (UTC), stored in the transcript |
| Model | none |

No model runs in this demo. The two "agent" lines and the reported test runs are a
fixed script in [`done_gate_demo.py`](done_gate_demo.py) (`STEPS`, `FAILING_RUN`,
`PASSING_RUN`), so the verdicts depend only on Flow's rules, and anyone who sends
the same calls gets the same verdicts. The contract id changes with the Flow
version; the verdicts above have been the same since Flow 2.11.0.

## Repeat it

Python 3 with the standard library only:

```bash
python3 docs/demo/done_gate_demo.py capture   # calls the live server, rewrites the transcript
python3 docs/demo/done_gate_demo.py render    # rebuilds assets/done-gate-demo*.svg from it
```

`render` reads only the transcript, so the images can be rebuilt offline.

## What it does not show

- The gate checks that the evidence is consistent with itself (here, exit `0`
  against a log that says `1 failed`). It cannot tell whether a log was made up;
  the handoff says so in its last line.
- It compares nothing. A measurement of agents with and without Flow needs real
  model runs on equal terms and is not part of this demo.
