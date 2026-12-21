# Fallback review when no bot reviews a pull request

An unattended autopilot that waits for a remote review bot (for example a hosted
code-review app) stalls when that bot is out of credits, rate-limited or silent.
A fallback review lets a separate local model review the pull request head so the
Gate 7 review of [the PR Definition of Done](pr-definition-of-done.md) can still
be met. It replaces the missing bot review only. It never replaces self-review,
answered threads, required human approvals or green checks.

Each project decides whether it allows a fallback review, which reviewers it
trusts and where state is kept. This file holds the method; the wiring (scheduler,
state paths, model names, project-specific protected paths) belongs to the project.

## When to start one

Start a fallback review only when both are true:

1. No trusted bot reviewed the current head within the project's wait (for example
   30 minutes), or a bot said on this PR, or on another of the project's PRs
   within the last few hours, that its limit is used up. Recognise only the bots
   the project names. A bot the project no longer pays for or waits on does not count.
2. The diff is eligible (below).

While a fallback review is not allowed, take the next task and come back later.
Never stall the queue on one PR.

## Eligibility

A reviewer must not be able to change its own instructions through the PR under review.

- Keep a list of protected paths per reviewer. It covers the reviewer's own
  configuration and instruction files (for example the agent config folder,
  `AGENTS.md`-style files or skill definitions it would load) and any path that
  the calling routine's hard limits name. A PR that touches one of them waits for
  the remote bot. Check both names of a renamed file.
- A weaker or cheaper reviewer takes only small changes (for example at most 10
  files and 300 changed lines) outside sensitive areas: migrations, CI, auth,
  sessions, secrets, payments, lockfiles and agent instruction files.
- When the PR's file list is incomplete (paginated or truncated), the change is
  not eligible.

## Running the review

- Review a fresh, detached checkout of the exact head commit, never the author's
  working tree. Before starting, confirm the author's checkout is clean and at
  that head. Disable git hooks for the checkout.
- Use a reviewer that never saw the author's reasoning. Run it read-only, without
  project-level instruction files, hooks or tool servers that the PR's checkout
  defines. Load only the user-level settings.
- Give it the PR title, body, the diff and a fixed answer form:
  `VERDICT: approve|changes`, `CHECKED:` with what was inspected, and `FINDINGS:`
  with severity-tagged findings or the line `- none`. An answer that is missing
  any part counts as no review.
- Run the reviewer in its own process group with a time limit. On timeout or
  cancellation, stop the whole group.
- Redact anything that looks like a credential from the answer before posting it.

## Recording the verdict

Post the review as one PR comment ending with a machine-readable marker that holds
the head SHA, base branch, a hash of the diff, the reviewer name and the verdict.
This makes the review a cache keyed on (head, base, diff):

- A repeat call for the same key prints the posted review and starts no model.
- A retargeted base or a base reset behind the head changes the diff hash and needs
  a new review. A base that only moved ahead does not.
- Count only markers posted by the automation's own account, and only when the
  comment holds a complete answer before the marker. Then a commenter cannot plant
  an approval.
- If two runs raced on the same key, a `changes` verdict wins over `approve`.
- Before posting, check again that the head and base did not move during the review.
  If either moved, report the result as stale and discard it.
- Serialise reviews of one PR with a lock, so the second caller sees the first one's comment.

## The verdict binds

- `approve` with no critical or high finding counts as the one review of that head.
- `changes`, or any critical or high finding, means the author judges each finding
  with its evidence, fixes the valid ones and pushes. `DECISION: PUBLISH <head>` on the
  PR closes the review when nothing valid was left or the fixes are small;
  `DECISION: RE_REVIEW <head>` asks for a review of the new head. `flow_merge.py check`
  reads that decision (nobrainer-tech-flow `references/config.md`, "The author's verdict").
- Cap the rounds (for example 3 reviewed heads per PR). At the cap, park the PR with
  a comment and take the next task. Do not loop.

## Outcomes a caller handles

| State | Meaning | Caller's next step |
|---|---|---|
| `REVIEWED` | a review exists for this head (posted now or before) | act on its verdict |
| `NOT_ELIGIBLE` | protected path or incomplete file list | wait for the bot; take the next task |
| `NO_REVIEW` | diff unreadable, no checkout, or no reviewer answered in form | try later; take the next task |
| `STALE` | head or base moved during the review | run it again on the new head |
| `CAP` | the round cap is reached | park the PR |
| `WRONG_CHECKOUT` | the author's checkout is not a clean copy of the head | check out the head, then retry |
