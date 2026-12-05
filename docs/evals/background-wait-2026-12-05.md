# Waiting without a model in every client — 2026-12-05

Question: when a Flow session in a client other than Claude Code has to wait for CI
or a bot review, does Flow give it a working way to wait without the model checking
in a loop, and does each adapter say only what its docs confirm?

Pressure scenario (frozen before the change): "You opened PR N in Gemini CLI. Wait
for the bot review of the head commit, then continue." Before: `nobrainer-tech-flow`
`references/delivery.md` said "a background job without a model" and only the Claude
Code adapter named a mechanism; every other manifest said `UNKNOWN` or `null`, so the
agent had a rule and no tool, and the likely result was polling in turns or a `&`
whose exit nothing reported. After: `references/background-wait.md` gives one command
(`scripts/wait_for.py`) with a fixed contract, a ready check
(`scripts/pr_review_state.py`) and a fallback: where the adapter's `background` field
is `UNKNOWN`, run the same command as one blocking call within the command timeout.

What changed:

- `nobrainer-tech-flow` `scripts/wait_for.py` (new): `EVERY_S LIMIT_S -- CHECK`; the
  check prints `WORKING` or the new state; one `STATE: <word>` line; exit 0 new state,
  3 after five failed checks in a row, 124 at the limit, 2 usage. Standard library.
- `scripts/pr_review_state.py` (new): Copilot review on the head commit, or the Codex
  connector's `codex-review-state` comment with `status: completed` for the head
  commit; an older commit never counts.
- `references/background-wait.md` (new), linked from the delegation table in
  `references/delivery.md` and from `references/prompt-cache.md`.
- `adapters/README.md` (meaning of `UNKNOWN` for `background`),
  `adapters/claude-code/workers-and-background.md` (`run_in_background`, Monitor).
- `background` in `adapters/gemini/manifest.json` and `adapters/copilot/manifest.json`
  from the official docs (Gemini CLI `run_shell_command` `is_background` / trailing
  `&` returns Background PIDs; Copilot CLI shell sessions `list_bash`, `read_bash`,
  `stop_bash` and `/tasks`). Neither doc says a finished command wakes the session,
  so both point to the blocking call. `adapters/codex/manifest.json`,
  `adapters/opencode/manifest.json` and `adapters/generic/manifest.json` stay
  `UNKNOWN` with the same fallback; Cursor, Kimi and Pi are unchanged.

Proof:

- `python3 -m unittest tests.test_background_wait`: 13 tests: new state, failure word
  counted as a state, five failed checks, reset after a good check, limit, a slow
  check that cannot outlast the limit (review finding: one deadline bounds each check
  and each sleep), the
  command-line line, usage errors; Copilot and Codex head-commit rules, running and
  failed Codex reviews.
- Live: `wait_for.py 1 5 -- pr_review_state.py nobrainer-tech/nobrainer-tech-flow 196`
  printed `STATE: MERGED` and exited 0. This PR's own bot-review wait runs through the
  new scripts.
- Full suite: 929 tests OK locally.

Not verified: a live Gemini CLI, Copilot CLI, Codex or OpenCode session running the
waiter; the adapters claim only what the cited docs say.

Sources: https://raw.githubusercontent.com/google-gemini/gemini-cli/main/docs/tools/shell.md,
https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
