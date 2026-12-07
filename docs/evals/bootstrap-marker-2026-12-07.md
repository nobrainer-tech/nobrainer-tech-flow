# Bootstrap marker in OpenCode and Pi — 2026-12-07

Question (issue #227): do the OpenCode and Pi adapters still add Flow's routing context
when a user's prompt only mentions or quotes its marker, `NOBRAINER_BOOTSTRAP_V1`?

Before: both adapters took any text containing the marker as proof that the bootstrap
was already there. Reproduced on `942506d` with Node 26: "hello" got the bootstrap in
both adapters; "What does NOBRAINER_BOOTSTRAP_V1 mean?" and a quoted
`<!-- NOBRAINER_BOOTSTRAP_V1 -->` got none in either.

What changed:

- `.opencode/plugins/nobrainer-tech-skills.js` counts only the block it added: a text
  part of the first user message that starts with the whole bootstrap, or its own
  synthetic part (same id it creates after a compaction).
- `.pi/extensions/nobrainer-tech-skills.js` counts only a user message whose text starts
  with the whole bootstrap; a compaction summary never counts, even when it quotes it.
- `docs/COMPATIBILITY.md` states the rule; `RELEASE-NOTES.md` has an Unreleased entry.

The bootstrap is advisory context, not a security boundary: a user who pastes the whole
block at the start of a message already has it in the request, so it is not added again.

## Scenarios (`tests/test_adapter_bootstrap_marker.py`)

1. Plain prompt "hello". Expected: bootstrap once, user text kept after it.
2. Bare marker in a question. Expected: bootstrap added once, question unchanged.
3. Quoted HTML marker in a sentence and in a Markdown quote. Expected: same as 2.
4. Repeated transform of the same request (OpenCode) and a second `context` call on the
   returned list (Pi). Expected: no second block.
5. Pi message content as a string and as text parts. Expected: same result.
6. After a compaction: OpenCode's first message has no text part, so the synthetic part
   is added once and recognised on the next transform; Pi with a compaction summary that
   names the marker or holds the whole block. Expected: exactly one added block, after
   the summary.
7. Holdout, existing behaviour: `tests/test_adapters.py` (inject once, per-request Pi
   injection, synthetic part, missing bootstrap file) passes unchanged.

Both new tests fail on `942506d` (OpenCode exit 21: the marker question kept without the
bootstrap; Pi exit 11) and pass with the change.

## Evidence status

```text
TESTS: tests/test_adapter_bootstrap_marker.py (new), tests/test_adapters.py
ADAPTER_FUNCTIONS: run directly with Node, as the existing adapter tests do
REAL_CLIENT: NOT_RUN (a real run means loading the plugin into an installed client and
       calling a model; check OpenCode and Pi separately, as the issue asks)
MODEL_RUN: NONE (the change is in adapter code, not in skill wording)
```
