# Context window policy and launcher — 2026-12-02

The question: does Flow carry its own context-window policy (a 400k window by default,
up to 600k for a large task, compaction at a task boundary above about 200k), still
overridable per project, and can a person or a runner apply that window to the next
run of each tool without the agent changing a running session?

What changed:

- `schemas/flow.schema.json` and `nobrainer-tech-flow` `scripts/flow_config.py`:
  `context` gains `large_task_window_tokens`; the defaults are 200000 / 400000 /
  600000 and must keep `compact < window <= large`. An early v2 file without the new key
  reads as the host policy (`null`). `flow_init.py` shows the policy in its preview.
- `scripts/flow_launch.py`: `window --task-size small|large [--tool T] [--apply]`
  prints the setting per tool or `export` lines to eval; `run --task-size ... -- <cli>`
  starts Claude Code with `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (a value the user exported
  is kept) or Codex with `-c model_auto_compact_token_limit=<tokens>`. Other tools get
  `UNKNOWN` and the task-boundary rule.
- `references/config.md` ("Context window"), `init.md`, `tools.md`, `delivery.md`;
  `adapters/claude-code/context-and-compaction.md`, new
  `adapters/codex/context-and-compaction.md`, both manifests, `adapters/README.md`;
  `docs/COMPATIBILITY.md` row "Context-window setting at launch".

## Method

`tests/test_flow_launch.py` runs the launcher against a temporary project: the defaults
with no config, a project override, `null` giving `HOST_DEFAULT` and no export, an early
v2 file, an invalid file refused (exit 2) rather than replaced by defaults, `--apply`
for Claude Code and Codex, the note inside a running Claude Code session, `run` with a
fake `claude` (environment set, user value kept) and a fake `codex` (override inserted
after the program), and agreement between the launcher's table, the adapter manifests
and the schema defaults. `tests/test_flow_config.py` covers the new ordering rules.

Tool facts were read on this machine, not from memory: `claude --help` (2.1.334) lists
`--autocompact <auto|tokens>` (at least 100k) and the binary carries
`CLAUDE_CODE_AUTO_COMPACT_WINDOW`; `codex --help` (0.169.0) lists the global
`-c key=value` override and the binary carries `model_auto_compact_token_limit`;
`codex -c model_auto_compact_token_limit=400000 exec --help` exits 0.

## Results

CONTEXT_WINDOW_RESULT: PASS (deterministic; 9 launcher tests, config tests updated)

Not checked here: a long run that shows either tool compacting at the set value. The
Codex row stays below `RUNTIME_VERIFIED` until such a run is recorded. OpenCode, Pi,
Cursor, Gemini CLI, Kimi Code and Copilot CLI stay `UNKNOWN`.
