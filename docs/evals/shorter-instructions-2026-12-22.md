# Project instructions without the method (2026-12-22)

`AGENTS.md` held 12,058 bytes. Most of it repeated the method that the skills own, such as the stages, the scope
contract, the progress template and the routing list. It did not say who uses Flow, who buys, or which traps have
cost users before. It now holds about 5 kB: product, parts, commands, how to change a skill, traps, who decides.

## Scenario

A clean Claude Code session (2.1.353, `haiku`, print mode, project settings only, no tools) answers eight questions
from its loaded instructions, once with each version: the full test command, one module, when a pull request merges,
who decides on a release, who buys and what the README keeps for them, what a pull request with a changed skill
must contain, whether the directory copy may be edited by hand, and what an installer test must cover.

| | Answered | Loaded text |
|---|---|---|
| Before | 5 of 8; "not stated" for the buyer, the directory copy and the installer test | 12,058 bytes |
| After | 8 of 8 | about 5,000 bytes |

## Contradictions found

- "Automated jobs for this public repository may only fetch remote refs" stood beside an issue autopilot that opens
  and merges pull requests. The autopilot is real, so it is now named as the one exception.
- "Commit, push, PR and merge need current-task authority" stood beside "a PR merges once its DoD is met". The
  second is what `flow_merge.py` checks, so it stays.
- The file asked for a sealed holdout on every skill change, while most records in `docs/evals/` have none. The rule
  that stays is the one that is followed: score outside the change, record a null result, do not tune on a failure.

## Limits

One session for each version, one client and one model. It shows that the facts load, not that later work gets better.
Two tests asserted sentences of the old file. They now check the commands and the size.
