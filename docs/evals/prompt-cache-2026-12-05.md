# Prompt cache and token economics reference — 2026-12-05

Question: does `nobrainer-tech-flow` give an agent a clear, provider-neutral rule for
sequencing model work to save tokens (one session for a series, waits in code, compaction
at the task boundary, a gate before the model, no keep-alive without measurement), without
fixed provider numbers that go stale?

What changed:

- `nobrainer-tech-flow` `references/prompt-cache.md` (new): what a prompt cache is and is
  not, defaults that need no measurement, when to measure first, and the break-even rule
  `n * (1 - r) > w - 1`.
- `references/model-routing.md` and `references/issue-autopilot.md`: one link each to the
  new reference where they decide how to split or wait.

No script, hook or skill entry point changed; the skill loads the reference only when the
decision comes up.

## Method

Reading review against the source research brief (a prompt-cache qualification brief,
revision R2 of 2026-12-04) and against one live check on Claude Code:

- every default in the reference is either provider-neutral or marked as needing the
  current provider documentation; no TTL, price or threshold is stated as a fact;
- the wait rule matches observed behaviour: a headless Claude Code session waited 11
  minutes in one blocking script call and continued; cache expiry only made the next turn
  pay a fresh write;
- the text holds no private paths, names or accounts.

Bot review of the first push: the wait bullet told agents to end a run when the cache
would expire, which could drop a conversation that should continue. It now says expiry
only costs a fresh write, keep waiting on the same handle, and end a run early only where
a configured scheduler or gate restarts it. The second review found nothing.

## Results

PROMPT_CACHE_REFERENCE_RESULT: PASS (reading review, one live wait check)

Not checked here: measured cache read and write counts across providers; the reference
itself says to measure before changing TTL or adding warming.
