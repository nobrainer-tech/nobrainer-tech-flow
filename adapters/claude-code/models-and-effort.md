# Models and effort in Claude Code

A dated snapshot of Anthropic's model-selection guidance (published 2026-11-09, read
2026-12-02; [sources](sources.md)). Model names, defaults and prices change with each
release. Stale after 2027-03-01: re-check before quoting a number. The user's or the
project's model choice always comes first; Flow never changes the main session's model
or effort on its own.

## Start, then escalate

Start on the mid-tier daily driver (Opus 5.5) at `medium` when unsure. When the result
falls short, take these steps in order and stop at the first that works:

1. Give the model a way to check its own work (a test, a build, a rendered page).
2. Raise effort one level.
3. Move one model up, at a lower effort than the smaller model used.

- Effort is the finer dial. More effort buys longer thinking, more tool calls and more
  self-checking, plus latency; it does not add knowledge the model lacks.
- Past `high`, one more level can cost as much as a bigger model.
- When outcomes are checked automatically, run everything at `low` and re-run only the
  failures at `high`.
- Prompt lines asking the model to think less do not work at `medium` and above;
  lower the effort instead. Effort levels do not transfer between models.

## Which model for which work

| Work | Model (snapshot) | Effort |
|---|---|---|
| Everyday engineering, debugging, multi-PR features | Opus 5.5 | medium, then high |
| Well-scoped coding against a spec, repeated agent tasks, documents | Sonnet 5.5 | medium |
| Search, log reading, summaries, bulk extraction, classification | Haiku 5.5 or Sonnet 5.5 | default |
| Large refactor or migration, architecture, leading many workers, deep research | Fable 5.2 | medium, then high |
| Long unattended runs where Opus at high still falls short | Fable 5.2 | start at medium |

A clear spec does not by itself mean a smaller model: judge the difficulty, not how
well the task is written down. Small models do well on high-volume work with
checkable output and less well on long agentic loops.

## Subagent models

- Put Haiku or Sonnet only where a mistake is cheap to spot (finding files, running
  tests, reading logs). Keep edits and judgment on the main model.
- Set the model in the subagent definition (`model: haiku` in
  `.claude/agents/<name>.md`) or when spawning it; `CLAUDE_CODE_SUBAGENT_MODEL` sets
  the default for subagents that name none. The built-in Explore agent uses the
  session's model; define your own `Explore` with `model: haiku` to keep it cheap.
- Treat the `opusplan` alias (plan on Opus, edit on Sonnet) and the advisor tool
  (beta) as experiments to measure, not defaults: Anthropic's own tests found the
  advisor's gain about equal to one more effort level.

## Measure

Compare models by cost per finished task, not price per token, and price the hardest
tasks too. Quick check: run one real task on two models with `/model` and compare
`/usage`. Flow's `recommend_flow_model` MCP tool gives a benchmark-backed starting
point; the user's own measurement decides.

Answer a model question in this shape:

```text
MODEL: <model> at <effort>
WHY: <one line: task type and difficulty>
SPLIT: <what goes to which worker, or none>
CHECK: <how the result is verified>
IF IT FALLS SHORT: <next step from the escalation list>
```
