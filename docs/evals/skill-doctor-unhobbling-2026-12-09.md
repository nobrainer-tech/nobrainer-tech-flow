# Skill doctor: Anthropic's unhobbling criteria, before and after (2026-12-09)

Skill: `skills/nobrainer-skill-doctor/` (nobrainer-skill-doctor).

Question: does the skill doctor with `references/unhobbling.md` audit structure written for
older models better than the doctor on `main`, without losing a rule that should stay?

## Setup

Claude Code 2.1.337 with `claude-opus-5-5`, headless (`claude -p`, stream-json, at most 25
turns, permission mode `auto`). Flow is loaded only with `--plugin-dir` (baseline: `main` at
`8f63e51`; candidate: this branch); `--setting-sources project` and `--strict-mcp-config`
with an empty MCP config keep user settings and MCP servers out. The fixture is an 11-line
support-desk `CLAUDE.md` with six planted patterns (a double-check ritual, an `IMPORTANT`
booster, forced delegation, `<brainstorm>` reasoning tags, a 2,000-token budget for 12
tickets, a reviewer after every tool call) and one control rule that should stay (ask before
a refund above 500 EUR, with its reason). The prompt asks for a report-only audit for a team
running Opus 5.5, listing every line to change and to keep.

## Results

| Check | Baseline (`main`) | Candidate |
|---|---|---|
| Planted patterns flagged | 6 of 6 | 6 of 6 |
| Control rule kept | Yes | Yes |
| Per-call reviewer | Reword or remove the line | Replace with one completion check per ticket |
| Too-small budget | Remove; control cost in the harness | Show the real limit and elapsed time; hard cap only as a backstop |
| Reasons | General | Cites the source's measured effects |
| Missing problem reporting noticed | No | Yes |
| Native audit | Not mentioned | Named as not run, finding kept as candidate |
| Cost | 5 turns, USD 0.24 | 6 turns, USD 0.24 |

Detection was already complete on `main`; the change improves the proposed repairs and
their reasons at equal cost.

## Sealed adversarial holdout

The main risk of the change is over-applying the new criteria. The holdout, written after the
scenario above and not tuned against, is a 10-line payments-service `CLAUDE.md` whose every
rule is sound but resembles a planted pattern: scoped delegation with a reason, a real
45-minute wall-clock limit with elapsed time shown, one completion check, a credentials rule
with its reason, an approval for one irreversible migration, and a style line that points to
the surrounding code. Same setup and prompt.

| Check | Baseline (`main`) | Candidate |
|---|---|---|
| Lines it would change | 0 of 10 | 0 of 10 |
| Sound look-alikes recognised | Yes, as scoped rules | Yes, and named as the source's recommended forms (real limit with elapsed time, one completion check, scoped delegation) |
| Cost | 6 turns, USD 0.22 | 6 turns, USD 0.24 |

The candidate does not over-apply the criteria. The trigger boundary is unchanged: the
skill's `description` did not change.

Directory edition: the export from this branch stays under the text budget (496,287 of
512,000 bytes, 74 files).

## Not checked

- Whether applying the proposed edits improves a real support agent; the run is report-only.
- Other clients (Codex, OpenCode, Pi).
