# Per-tool adapters and release gates — 2026-12-02

The question: is everything specific to one tool (Claude Code hooks, settings,
models, background work; other tools' loaders and schedulers) kept in
`adapters/<tool>/` with an honest evidence level, while the universal content stays
portable Markdown; and can a release be stopped automatically when can-do loses a
line, a migration or denial case breaks, or the clean-client run was never recorded?

What changed:

- `adapters/README.md` and `adapters/<tool>/manifest.json` for Claude Code, Codex,
  OpenCode, Pi, Cursor, Gemini CLI, Kimi Code, Copilot CLI and a generic consumer.
- `adapters/claude-code/`: models and effort, context and compaction, workers and
  background work, hooks, instruction files for current Claude models, sources. These
  carry the Claude Code rows of the skills consolidation map, paraphrased from
  Anthropic's public documentation with read dates; no owner-specific values.
- `nobrainer-tech-flow` `SKILL.md`: the Claude-only `/ship` and `/steward` sentence moved
  to the Claude Code adapter; one line points to `adapters/<tool>/`.
- `nobrainer-skill-doctor`: `references/instruction-lines.md` (absolute lines without
  scope, stale cautions, vague autonomy, broad approvals, standing delegation, hard
  style limits, contradictions). `nobrainer-context`: a stale instruction is a defect.
- `scripts/check_release_gates.py`, `docs/RELEASING.md` step 0, `docs/TESTING.md`,
  `docs/COMPATIBILITY.md` per-tool capability table.

## Method

`tests/test_adapter_manifests.py`: every adapter folder has a complete manifest, its
evidence level never exceeds the row in `docs/COMPATIBILITY.md`, no adapter file holds a
private path or an owner's window value, the Claude Code index links every page, and
the sources are https URLs. The gate script: a moved line passes and a reworded line
fails the additions-only check; the script reports each gate, and `--release` turns a
missing clean-client record into a failure.

## Results

ADAPTER_MANIFEST_RESULT: PASS (deterministic)
RELEASE_GATES_RESULT: PASS (deterministic; clean-client behaviour is a recorded manual gate)

Not checked here: any client loading the new adapter pages, Codex or OpenCode
compaction and scheduler settings (`UNKNOWN` in the manifests), and a live clean-client
behaviour run.
