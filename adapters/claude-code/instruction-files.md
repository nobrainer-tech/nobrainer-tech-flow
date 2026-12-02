# Instruction files for current Claude models

Current Claude models (Fable 5.2, Opus 5.5) follow every line of `CLAUDE.md`, skills,
agent definitions and memory closely. Lines written for weaker models now cost tokens
or block routine work. Fixing a file is mostly removing and sharpening lines. Use
`nobrainer-context` to find which files load and `nobrainer-skill-doctor` for the
portable audit; this page adds what is specific to these models. Source: Anthropic's
prompting guides for Fable 5.2 and Opus 5.5, read 2026-12-02 ([sources](sources.md)).

## Remove or rewrite

| In the file | Effect on these models | Change |
|---|---|---|
| "Answer directly", "think less" | No effect at medium effort and above | Remove; lower the effort instead. |
| A token budget shown to the model | The size changes spend; removing a large one lowered cost at equal quality | Remove, then measure. |
| A request to write the reasoning into the answer | Can trigger a refusal | Remove; read the summarized thinking instead. |
| "Treat earlier answers as final" | The model stops pointing out its own earlier mistakes | Leave out where re-examination matters. |
| Effort settings copied from an older model | Levels do not transfer between models | Choose effort again per model ([models and effort](models-and-effort.md)). |

The portable checks (absolute "never" lines without scope or reason, stale cautions in
memory, vague autonomy, broad approval categories, standing "always delegate" lines,
hard style limits, files that contradict each other) are in `nobrainer-skill-doctor`
and `nobrainer-context`.

## Tested additions

Anthropic publishes short system-prompt passages with measured effects. Add one at a
time, measure tokens and early stops, and keep your own confirmation step for risky
actions.

- **Ownership.** A sentence telling the model it owns and maintains the codebase and
  its design consolidated duplicated code in about 75% of small coding runs (under 10%
  without), at about 70-80% more output tokens and with unrequested changes. Use it
  only in repositories where the agent is the long-term maintainer; leave it out in
  code that belongs to an employer or client, in minimal-diff tasks and in hotfixes.
  Pair it with "review the diff, not the summary".
- **Finishing work.** A passage asking the model not to stop while it still owes work,
  to continue the parts that do not depend on the user, and to leave real blockers
  alone halved the sessions that ended early at medium effort, for about 30% more
  output tokens.
- **Progress updates.** A line before a long run of tool calls, brief updates while a
  person follows, and a closing recap that stands on its own.
- **Reports for a reader with no context.** Lead with the result, avoid terms invented
  during the work, and say what was not checked.
- **Unattended runs.** Tell the model no person will answer: make reasonable
  decisions, record assumptions in the tracker, and stop only at a real gate. Flow's
  issue autopilot and routines put this in the launcher's prompt.

## Apply safely

Changes take effect in new conversations. Change one thing at a time and check it in a
fresh session (`claude -p "<small real task>"` in the project) before relying on it.
Re-read each edited file and review the diff.
