# Leaner skills: two of four parts passed — 2026-12-22

The question: do the steps, passes and report forms in Flow's skills still earn their place, or does a
current model do as well without them? Flow's own skill doctor lists such text as something to remove.

Answer: in writing and deciding the shorter text did as well, so it ships. In building and reviewing the
shorter text did **not** pass the rules set before the runs, so the old text stays. A second attempt later
that day measured the entry skill's progress text alone; it passed, so that part ships too.

## Method

`artifacts/leaner-skills/compare.py` ran both versions on the same tasks: all skills of `4c1d1d6` (old)
against `96d6d8e` (new), Claude Code `2.1.355`, `claude-opus-5-6` at medium effort. The pass rules stand
in the script's first lines and were written before any run. A part that does not pass keeps the old text.
Costs are list-price estimates. Every run is in `artifacts/leaner-skills/results.tsv`.

| Part | Old | New | Rule | Result |
|---|---|---|---|---|
| Writing: 2 texts, 2 runs each | 54 of 54 facts kept, $0.60 | 54 of 54, $0.58 | loses no more facts | **pass** |
| Deciding: 2 choices with a hard limit, 2 runs each | 4 of 4, $0.60 | 4 of 4, $0.61 | feasible option as often | **pass** |
| Building: 10 tasks, 2 runs each | 18 of 20, $10.02, 250 turns | 18 of 20, $10.93, 268 turns | at least 19 of 20, at most one below old, cost per solved task not higher | **fail** |
| Reviewing: 9 planted defects, 4 runs | 8, 8, 8, 8 | 8, 0, 7, 8 | mean at most 0.5 below old | **fail** |

**Building.** Both versions failed the same task twice (D8, a flaky test), so no version could reach 19. The
cost rule failed too: $0.61 per solved task against $0.56. One task, D6, accounts for $0.86 of the $0.91
difference; the other nine together are level. So the shorter text showed no saving here, and two runs per
task cannot tell a small difference from noise.

**Reviewing.** The run that scored 0 had reported 12 defects, then ran one more check and ended with a
short closing message without them. The grader reads the last message only, as does a script that
calls the agent. So the 0 does not show that the review missed the defects. It was not graded again: the rule
was fixed before the run. A repeat should grade the whole transcript and count a report that is missing
from the last message as its own failure.

## What happened to each rule

| Skill and rule | Outcome |
|---|---|
| `nobrainer-writing`: "six passes" | replaced by "What good text does", the same six aims without an order |
| `nobrainer-writing`: eight-line `PASS`/`FAIL` form | replaced by one check of the finished text; the density test stays |
| `nobrainer-decide`: three mechanisms, blind attacker, cold reviewer | only for `deep decide`, the costly or hard-to-reverse choice; `decide` answers two questions about its leader |
| `nobrainer-tech-flow`: progress template and update line | shortened after the second attempt, below |
| `nobrainer-tech-flow`: "Work to done" beside `can-do` | kept: where `can-do` is not installed, this is the only text that says it; not measured alone |
| `nobrainer-build`: diff re-read, backward trace, simplification pass, seeded fault | kept: the comparison did not pass |
| `nobrainer-review`: predictions, name and path audit, second pass | kept: the comparison did not pass |
| `nobrainer-security`: one more independent pass before `CLEAN` | kept and not measured: a missed vulnerability costs more than the pass |

## Second attempt: the progress text of the entry skill

The new text drops the drawn checklist and replaces "give a one-line update every few tool calls" with "say what
changed when it matters to the user". Nothing else differs between `5ada763` (old) and `73cecff` (new).
`artifacts/leaner-skills/compare_entry.py` holds the rule, committed before the runs: five tasks (D1, D3, D5, D7,
D9), four runs each per version; new may solve one run fewer and cost 5% more per run. Client, model and
effort are those above. Every run is in `artifacts/leaner-skills/results-entry.tsv`.

| | Old | New |
|---|---|---|
| Solved | 20 of 20 | 20 of 20 |
| Cost, turns | $7.74, 240 | $7.91, 245 |
| Runs with a line before the first tool call | 0 of 20 | 0 of 20 |
| Median longest series of tool calls without a word | 5 | 7.5 |

**Pass**: as many tasks solved, 2.2% more cost. Read it with two reservations:

- **It saved nothing.** The gain is a shorter text in every session, not a cheaper task.
- **The user hears less.** The old line was added to shorten silences (`progress-updates-2026-11-12.md`), and
  without it they grew by half. The rule set no limit on this. It ships because clients show each tool call
  themselves; if users report runs that go quiet, bring the old line back.

Neither version made the agent open with a line of text, although both ask for it. That sentence stays and is an
open question: these tasks solve everything, so they cannot show a gain in quality either.

## Limits

- Two runs per case and one model. "As good" here means no difference on small samples, not proof of equality.
- The decide tasks used the standard depth. `deep decide` was not run.
- The writing tasks compress short notices. Long documents, briefs and other languages were not run.
- The cost of the kept steps in the build and review skills is still open. A new attempt should change one skill
  at a time, as the second attempt did.
