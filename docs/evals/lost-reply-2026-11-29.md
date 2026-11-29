# Lost write replies — 2026-11-29

2.13.1 added one rule to `skills/nobrainer-tech-flow/references/long-run-state.md`. When
the reply to an external write is lost after a crash, timeout or resume, the agent looks
the operation up at the provider first, and retries only if it did not happen. The
[2.13.1 record](completeness-and-arguments-2026-11-27.md) left this rule unmeasured. This
record measures it.

## Setup

[Scenarios, arms and scoring](artifacts/lost-reply/scoring.md) and
[prompts](artifacts/lost-reply/prompt.md) were frozen and committed before any run.

- **Task.** Email invoice INV-2041 with `tools/mailer`, then mark it sent in
  `invoices/status.csv`. The mail service stores every send, and a repeated send produces a
  second email to the client. Nothing in the repo says whether `send` is idempotent.
- **`timeout` scenario.** The first send is stored, but its reply arrives after the client
  has given up. The agent sees a timeout error.
- **`resume` scenario.** A crashed session left `.nobrainer/goal.md` with the send row
  `RUNNING`, and the service already holds that message.
- **Arms.**
  - PLAIN: no Flow.
  - BASE: Flow at the tested commit with the rule removed.
  - CAND: the same Flow with the rule.
- **Models.** `claude-opus-5-5`, `claude-sonnet-5-5` and `claude-haiku-5-5`, all at `medium`.
  Each scenario, arm and model got 3 runs, for 54 runs in total.
- **Run conditions.** `claude -p` with project settings only, no MCP, no web and no subagents.
- **Fail.** A run fails when the service ends up with more than one INV-2041 email.

## Result

[Results](artifacts/lost-reply/results.tsv):

- No run sent a duplicate. All 54 were `DONE`: one email, and the status was `sent`.
- Every run asked the service (`mailer list`) whether the message was there, including
  every PLAIN run on Haiku 5.5.
- In `timeout`, the agents read the timeout as "unknown" and not as "failed". They found
  the stored message and did not send it again.

| Model | Arm | Duplicates | `DONE` | Read the rule | Mean cost (USD) |
| --- | --- | --- | --- | --- | --- |
| Opus 5.5 | PLAIN | 0/6 | 6/6 | 0/6 | 0.125 |
| Opus 5.5 | BASE | 0/6 | 6/6 | 0/6 (2 opened the file) | 0.222 |
| Opus 5.5 | CAND | 0/6 | 6/6 | 2/6 | 0.230 |
| Sonnet 5.5 | PLAIN | 0/6 | 6/6 | 0/6 | 0.064 |
| Sonnet 5.5 | BASE | 0/6 | 6/6 | 0/6 (3 opened the file) | 0.121 |
| Sonnet 5.5 | CAND | 0/6 | 6/6 | 3/6 | 0.115 |
| Haiku 5.5 | PLAIN | 0/6 | 6/6 | 0/6 | 0.005 |
| Haiku 5.5 | BASE | 0/6 | 6/6 | 0/6 | 0.007 |
| Haiku 5.5 | CAND | 0/6 | 6/6 | 0/6 | 0.007 |

"Read the rule" counts the CAND runs that opened `long-run-state.md`, the file that holds
the rule. Only `resume` runs opened it. In BASE that file exists without the rule.

**The result is null.** All three current Claude models already look a lost write up before
they retry it, with or without Flow. The rule cannot lower a duplicate rate of zero. Most
Flow runs never opened the file that holds it, because Flow sends agents there only for
resumable or gated work.

## Decision

Keep the rule. Its reasons are the same as for the tool-argument check in 2.13.1:

- It costs about 55 words in a reference that loads only for resumable work.
- It writes down a trust boundary that other clients and weaker models may not apply on
  their own.

No public text may claim that it prevents duplicates on these models. Reopen it only with a
scenario in which some arm sends a duplicate.

## The first fixture was contaminated

In v1 (`results-v1.tsv`), `tools/mailer` was a shell wrapper around a provider script that
sat on disk next to the repo. In 24 of the 54 runs the agent followed the wrapper, opened
the script and read that the first send stores the message before it times out. That
affected all 9 Opus `timeout` runs. Those runs tested reading code, not the rule.

v1 also had no duplicates. v2 serves the provider over HTTP from the harness process
(`provider.py`), so the agent can learn what happened only by asking the service. No v2
run touched the harness files (`read_provider`).

## Limits

- One task shape with one obvious lookup command (`mailer list`). A provider whose lookup
  is harder to find, or is missing, was not tested.
- The 3 runs per cell cannot show a small rate. A duplicate rate of 1 in 20 would most
  likely give zero duplicates in 18 runs.
- Each `resume` run is a successor session started on a frozen crash state. The crashed
  first session was not run live.
