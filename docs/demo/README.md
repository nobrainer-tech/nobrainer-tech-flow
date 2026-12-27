# Done-gate demo

The animation at the top of the [README](../../README.md) shows Flow refusing a
"done" that the evidence does not support. This page records what was run, under
which conditions, and how to repeat it.

## The task, fixed before the run

- Outcome: `parse('2026-02-30') raises ValueError for library users`.
- Definition of Done: one item, `AC01`, "new unit test for 2026-02-30 passes",
  proved by a test.

Both are sent in the first call (`start_flow_task`), before any evidence exists.

## Why the exit code is 0

The tests in [`sample/`](sample) run for real. `test_feb_30` fails, because
`dates.py` accepts any day up to 31. Agents often shorten the output with a pipe:

```console
$ pytest -q | tail -1
1 failed, 4 passed in 0.28s
$ echo $?
0
```

A shell returns the exit code of the last command in a pipe, here `tail`. Without
the pipe the same run exits with `1`; the transcript holds both. In your own
scripts, `set -o pipefail` (bash and zsh) keeps the failure.

## What happens

| Step | Call | Input | Flow's answer |
|---|---|---|---|
| 1 | `start_flow_task` | outcome and DoD above | path `QUICK`, item `AC01` (test, local) |
| 2 | `check_flow_evidence` | `pytest -q \| tail -1`, exit `0`, `1 failed, 4 passed` | `REJECTED`, `EXIT_OUTPUT_CONFLICT` |
| 3 | `check_flow_done` | none | `NOT_DONE`, missing `AC01` |
| 4 | `check_flow_evidence` | the same after the fix, exit `0`, `5 passed` | `ACCEPTED` |
| 5 | `check_flow_done` | none | `DONE` with a receipt |
| 6 | `draft_flow_handoff` | the receipt | the handoff below |

Every run and answer is stored verbatim in
[`done-gate-transcript.json`](done-gate-transcript.json); only signed tokens are
shortened to `nbf1.<token>` and `nbr1.<receipt>`.

The handoff Flow drafts from the receipt lists the proof, what was not checked
and where the evidence came from (an excerpt; the full text, with its empty
"Delivered", "Decisions left to you" and "Next action" sections for the agent to
fill, is the last call in the transcript):

```text
## Proof
- AC01 test, local, accepted (digest 31442ded): <command and result>

## Not checked
- Nothing

Contract dbe97322, Flow 2.16.0. Evidence was reported by the agent; the server
checked consistency, not truth.
```

## Run conditions

| | |
|---|---|
| Server | `https://mcp.nobrainer.tech/mcp`, free, no sign-in, read-only tools |
| Server version | `1.0.0+flow.2.16.0` (Flow 2.16.0) |
| MCP protocol | `2025-06-18` |
| Captured | 2026-12-27 (UTC), stored in the transcript |
| Model | none |

No model runs in this demo. The two "agent" lines and the fix are a fixed script in
[`done_gate_demo.py`](done_gate_demo.py); the test runs are real. The verdicts depend
only on Flow's rules, so anyone who sends the same calls gets the same verdicts. The
contract id changes with the Flow version; the verdicts above have been the same since
Flow 2.11.0.

## Repeat it

Python 3; `capture` also needs `pytest` on the `PATH`:

```bash
python3 docs/demo/done_gate_demo.py capture   # runs the tests, calls the live server
python3 docs/demo/done_gate_demo.py render    # rebuilds assets/done-gate-demo*.svg from it
```

`render` reads only the transcript, so the images can be rebuilt offline.

## What it does not show

- The gate checks that the evidence is consistent with itself (here, exit `0`
  against a log that says `1 failed`). It cannot tell whether a log was made up;
  the handoff says so in its last line.
- It compares nothing. A measurement of agents with and without Flow needs real
  model runs on equal terms and is not part of this demo.
