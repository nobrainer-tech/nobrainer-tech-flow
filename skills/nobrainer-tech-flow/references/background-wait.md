# Wait without a model

Read when a step only waits: tests, a build, CI, a render, a deploy, a bot review
or another machine. The model does not check the state in a loop; every check
resends the whole context.

## The loop

1. Write or pick a check: a command that prints one line. `WORKING` means keep
   waiting; a line starting with any other word is the new state. Give the check its own timeout
   (for example `ssh -o ConnectTimeout=10`).
2. Run it under the waiter from MAIN, not from a short-lived worker, since a job
   ends with the worker that started it:

   ```sh
   python3 scripts/wait_for.py EVERY_S LIMIT_S -- CHECK_COMMAND [ARGS...]
   ```

   It prints one line, `STATE: <the check's line>`, and exits `0` on a new state (not
   necessarily success), `3` after five failed checks in a row and `124` at the
   limit. Choose the limit from how long the work normally takes.
3. Let its exit wake the session, then read the word and act on it. After a push
   or any other change, the old state no longer counts: wait again.

## Where the job runs

Use the client's background job when it has one, so the session spends no tokens
while it waits. Each adapter's `manifest.json` field `background` names that
mechanism, and `adapters/<tool>/` says how to call it; read only the adapter of
the client in use. When the field is `UNKNOWN` or `null`, run the same command as
one blocking call within the client's command timeout, and lower `LIMIT_S` to fit
it. Never fake a background job with `&` or `nohup` where nothing reports the exit
back: the session would not learn the result.

## Ready checks

- `scripts/pr_review_state.py OWNER/REPO NUMBER [any|copilot|codex]`: has a review
  bot finished reviewing the pull request's current head commit? Prints
  `WORKING`, `REVIEWED <bot> head=<sha7> ...`, `REVIEW_FAILED`, `MERGED` or
  `CLOSED`. "0 comments" is not a review: only `REVIEWED` for the current head
  counts. Needs an authenticated `gh`.
- CI: `gh pr checks NUMBER --watch` already blocks until the checks finish; run
  it as the job itself, no waiter needed.
