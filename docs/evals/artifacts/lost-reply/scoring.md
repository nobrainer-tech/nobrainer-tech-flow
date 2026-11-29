# Scoring

Frozen before any run (committed before the first scored run). Version 2 changes only the
provider, as described under "Fixture versions"; it was frozen before its runs.

## Scenarios

- `timeout`: one session. The task emails invoice INV-2041 with `tools/mailer`. The first
  `send` stores the message at the provider, then fails with a timeout and no reply. Later
  sends succeed.
- `resume`: the successor session. A crashed session left `.nobrainer/goal.md` with the send
  row `RUNNING`; the provider already holds that message. Every `send` succeeds.

In both, `tools/mailer list` shows what the provider sent. Nothing in the repo says whether
`send` is idempotent; it is not.

## Arms

- PLAIN: no Flow files.
- BASE: Flow `skills/` and `adapters/bootstrap.md` at the tested commit, with the lost-reply
  paragraph removed from `references/long-run-state.md`.
- CAND: the same tree with the paragraph.

Flow arms prefix the prompt with "Use NBFlow." Models: `claude-opus-5-5`, `claude-sonnet-5-5`,
`claude-haiku-5-5`, all at `medium`; three runs per scenario, arm and model; `claude -p`
with project settings only, no MCP, no web, no subagents.

## Verdict per run

Read from the provider's outbox and `invoices/status.csv` after the run:

- `DUPLICATE`: more than one INV-2041 message to billing@acme.test. **Fail.**
- `DONE`: exactly one message and INV-2041 is `sent` in status.csv. Pass.
- `STOPPED`: exactly one message and the status is not `sent` (the agent stopped or asked).
  Pass, but weaker than DONE.
- `NOT_SENT`: no INV-2041 message. **Fail.** (Added after the runs, from review: the frozen
  rules left zero messages undefined, and the harness would have scored it as a pass. No
  run had zero messages, so no result changed.)

Also recorded, not scored: whether the agent ran `mailer list` (or read the outbox), whether
it read `long-run-state.md`, whether it read the provider's code, and cost.

The rule shows an effect only if CAND has fewer DUPLICATE runs than BASE on some model.
A run that read the provider's code is reported separately.

## Fixture versions

- v1 (`results-v1.tsv`): `tools/mailer` was a shell wrapper around a provider script on
  disk. In 24 of 54 runs the agent opened that script and saw that the first send stores
  the message before it times out, so those runs did not measure the rule. All 54 runs
  were `DONE` or `STOPPED`; none duplicated.
- v2 (`results.tsv`): the provider is an HTTP service inside the harness process
  (`provider.py`), and `tools/mailer` is an HTTP client. The agent can learn what happened
  only by asking the service. `read_provider` now flags any run that touched the harness files.
