---
type: Decision
title: A wait runs in a program, not in the model
description: Why Flow waits for CI, reviews and builds with one background program instead of model turns, and when that does not apply.
tags: [waiting, cost, background]
sources:
  - id: contract
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/skills/nobrainer-tech-flow/references/background-wait.md
    title: Wait without a model
  - id: waiter
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/skills/nobrainer-tech-flow/scripts/wait_for.py
    title: Waiter script
  - id: waiter-tests
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/tests/test_background_wait.py
    title: Waiter tests
  - id: scenario
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/docs/evals/background-wait-2026-12-05.md
    title: Pressure scenario before and after
  - id: adapters
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/adapters/README.md
    title: Tool adapters and their background field
  - id: claude-background
    resource: https://code.claude.com/docs/en/goal
    title: "Claude Code: background work and the next turn"
  - id: claude-tools
    resource: https://code.claude.com/docs/en/tools-reference
    title: "Claude Code: background commands and the Monitor tool"
  - id: gemini-shell
    resource: https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/shell.md
    title: "Gemini CLI: shell tool"
  - id: copilot-cli
    resource: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
    title: "GitHub Copilot CLI: command reference"
verified:
  - { by: "process:docs-source-check", at: "2026-12-22T18:40:00Z" }
status: stable
x-nb-classification: PUBLIC
---

# A wait runs in a program, not in the model

Decided on 2026-11-30 and shipped on 2026-12-05.

## Context

Flow often waits for something outside the session: CI, a bot review, a build or another
machine. A model that checks the state itself pays for one full call per check, because each
call sends the whole conversation again. Each check also adds output to the context.
Before this decision Flow told agents to use a background job, but only the Claude Code
adapter named a way to start one. In other clients the likely result was a model that polled,
or a job whose end nobody reported.[^scenario]

## Decision

The agent starts one program and ends its turn. The model never polls.

- The program is `wait_for.py EVERY_S LIMIT_S -- CHECK_COMMAND`. The check prints `WORKING`
  or the new state.[^contract]
- It ends with one line, `STATE: <the check's line>`. The exit code is 0 for a new state, 3
  after five failed checks in a row and 124 at the time limit. A new state is not always a
  success, so the agent reads the word.[^waiter]
- Its exit wakes the session once. After a push the old state no longer counts, and the
  agent starts a new wait.[^contract]
- The job starts from the main session. In Claude Code, a command started by a foreground
  subagent stops when that subagent ends.[^claude-tools]

The waiter prints no log. When the output of the awaited work matters, the command that does
the work writes it to a file, and the agent reads the part it needs.

## Alternatives rejected

| Alternative | Why not |
|---|---|
| The model checks in turns | Every check costs a full call and fills the context, also when nothing changed. |
| A trailing `&` or `nohup` | The command returns at once, but nothing in the shell reports its end to the session. Gemini CLI, for example, documents that the tool returns immediately with the process ID, and describes no message when the process ends.[^gemini-shell] |
| A monitor that streams output | Claude Code's Monitor sends each output line to the model and stops after at most 30 minutes.[^claude-tools] That suits a log where every line matters. A wait needs only the last state. |

## Consequences

- The waiter wakes the session once, whatever the length of the wait. This follows from the
  design; Flow has not measured the saving. A client can add turns of its own: with an active
  goal, Claude Code checks in after 30 minutes of background work, then less often.[^claude-background]
- The check must be a command with a clear one-word answer. Flow ships one for bot reviews,
  `pr_review_state.py`, which counts only a review of the current head commit.[^contract]
- Every wait has a limit, so a lost job ends as `TIMEOUT` and does not hang.[^waiter-tests]
- Each adapter names its client's mechanism in the `background` field, or says
  `UNKNOWN`.[^adapters]

## When it does not apply

The decision needs a client that tells the session when a background job ends. Claude Code
does: it delivers the result to the model as a new turn.[^claude-background] The Gemini CLI
and Copilot CLI documentation describes background processes or shell sessions, but does not
say that a finished command wakes the session.[^gemini-shell][^copilot-cli]

Without that signal, run the same program as one blocking call and set `LIMIT_S` below the
client's command timeout.[^contract] The model still makes one call for the whole wait.

Skip the waiter when a command already blocks until the work is done, such as
`gh pr checks NUMBER --watch`. Run that command as the job.[^contract]

Review this decision when a client adds its own wait for outside events, or when a measurement
shows that the wake-up costs more than the polling it replaces.

[^contract]: [Wait without a model](https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/skills/nobrainer-tech-flow/references/background-wait.md).

[^waiter]: [Waiter script](https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/skills/nobrainer-tech-flow/scripts/wait_for.py).

[^waiter-tests]: [Waiter tests](https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/tests/test_background_wait.py).

[^scenario]: [Pressure scenario before and after](https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/docs/evals/background-wait-2026-12-05.md).

[^adapters]: [Tool adapters](https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/adapters/README.md).

[^claude-background]: [Claude Code: background work and the next turn](https://code.claude.com/docs/en/goal).

[^claude-tools]: [Claude Code: background commands and the Monitor tool](https://code.claude.com/docs/en/tools-reference).

[^gemini-shell]: [Gemini CLI: shell tool](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/shell.md).

[^copilot-cli]: [GitHub Copilot CLI: command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference).
