# Prompt cache and token economics

Read when deciding how to sequence model work to save tokens: one session or
many, waits inside a run, parallel launch, cache settings or keep-alive calls.
The goal is lower total cost (money, included quota and time) per accepted
result, never a higher cache hit rate for its own sake.

## What a prompt cache is

A provider can reuse the computed state of an identical **prefix** of the
rendered input (system prompt, tools, earlier turns). It is not answer caching,
not memory and not a larger context. A hit discounts and speeds up the reused
prefix; the new suffix and the output cost as usual. Three questions stay
separate: was the read billed at the cache price, was the computation actually
reused (latency), and how much included quota or credit did the request use.

A cache entry lives for a provider-defined time (TTL) and is refreshed by reuse
under that provider's rules. A longer TTL cannot fix a changed prefix: a moved
timestamp, reordered tools, another model or effort, another account, path or
working directory, or a compaction breaks the match from that point on. Writes
usually cost more than ordinary input, so caching a prefix that is used once
loses money. Exact TTLs, prices, thresholds and refresh rules differ by
provider, model, client and billing route: read the current documentation and
the client's usage fields before relying on any number.

## Defaults that need no measurement

- **Sequential work stays in one session.** Consecutive items that share
  instructions and project context reuse the prefix when the next request comes
  within the TTL. Do not split a series into fresh sessions or workers only to
  "keep context small" without weighing the lost cache.
- **Waiting is code, not the model.** CI, reviews and long tools are waited for
  by a deterministic script in one blocking call or a background job, never by a
  model polling in turns ([wait without a model](background-wait.md)). Cache expiry only means the next turn pays for a fresh
  write; it does not end the conversation, so keep waiting on the same handle.
  End a run early only where a configured scheduler or gate is known to restart
  it; any real session restart goes through the Sessions gates.
- **Compact at the task boundary.** Compaction is a separate request with its
  own cost and a fresh prefix afterwards; do it once when a series ends, not
  between closely spaced items.
- **Stable first, volatile last.** Shared instructions, tool definitions and
  reference material go first and do not change during a run; task state, logs
  and timestamps go last. Give parallel workers the same shared prefix with the
  unit-specific part at the end.
- **Fan-out after a lead request.** Identical cold requests sent at once can each
  write the same cache. When many workers share a long prefix, let one request
  start first, then launch the rest, unless the delay costs more than it saves.
- **A gate before the model.** A scheduled check that usually finds nothing runs
  as a script; the model starts only when there is work.
- **No keep-alive by default.** A warming call costs a request, tokens and quota
  and pays off only with a high, measured probability of reuse. Use it only
  after measurement shows a net gain, and never to evade usage limits.
- **Know the billing route.** The same client can bill a subscription, usage
  credits or an API key depending on sign-in and environment. Check which one is
  active (presence of keys, never their values) before reading any cost.

## When to measure first

Changing TTL settings, adding warming, restructuring prompts or a custom
cache-aware scheduler needs evidence from real work, not this page:

1. Inventory per client, model, billing route and request class: effective TTL,
   cache reads, writes by TTL, ordinary input, output, latency, outcome.
   Missing counters are unknown, not zero.
2. Classify misses (expiry, prefix change, routing, below threshold, compaction,
   unknown) before blaming TTL. Rank by absolute avoidable cost or quota.
3. Compare the candidate against the no-change baseline on matched work and
   acceptance quality, with a reversible canary and a rollback.

For one write followed by `n` full reads at read multiplier `r` and write
multiplier `w` (relative to ordinary input), caching beats no caching when
`n * (1 - r) > w - 1`. A longer TTL beats a shorter one only when the short
writes it avoids, times `(short_write - r)`, exceed the extra cost of the long
write. Prefer the provider's native controls and dashboards over new tooling.
