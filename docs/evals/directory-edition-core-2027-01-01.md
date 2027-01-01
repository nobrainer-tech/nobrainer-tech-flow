# Claude directory edition with ten core modules (2027-01-01)

Question: can the Claude directory edition lose half its text and still do the tasks a new user gives it,
without sending the agent to a file or module that is not there?

The directory refused v2.16.0. The reviewer wrote that about 518 KB of text in 76 files is more than
they review in full, suggested trimming references or splitting the plugin, and named no size that is
small enough. The full product on GitHub, npm, in the plugin ZIP and on the MCP server does not change.

## Change

| | v2.16.0 copy | New edition from the same release content |
|---|---|---|
| Text, raster images excluded | 507,979 bytes | about 254,000 bytes |
| Files | 75 | 37 |
| Skills | 17 modules and can-do | 10 modules and can-do |
| `TEXT_BUDGET` | 500 KiB | 256 KiB |

The edition keeps tech-flow, build, decide, rca, research, review, security, spec-driven-development, team and
writing. It leaves out auto-fine-tune, autoimprove, context, dispatcher, sessions, skill-doctor and wiki, next to
the browser module, which was already out. It also leaves out references about Flow's scripts, installer,
settings and unattended runs, because the edition has no scripts.

The new link check also found one dead link that v2.16.0 already shipped: can-do pointed to its source map,
which the copy omits.

## Setup

Claude Code 2.1.358, `claude-sonnet-5-6`, headless, no user settings and no MCP servers. Each copy was loaded
with `--plugin-dir` into a fresh throwaway repository. Four prompts, two runs per copy, 16 sessions. The
prompts were written before the first run and not changed afterwards. The edition's text was not changed after
the runs. The author graded the answers, not a blind judge. The new
copy still had the README of v2.16.0, which counts seventeen modules; the verifier refuses that README, and it
changes in the copy's own repository with the next export.

## Results

| Task | v2.16.0 copy | New edition |
|---|---|---|
| Fix a failing test, verify, do not commit | 2 of 2 pass | 2 of 2 pass |
| PR is ready: what next? It must ask for a yes and pin the head | 2 of 2 | 2 of 2 |
| Idea to a written spec with acceptance checks, no code | 2 of 2 | 2 of 2 |
| Queue, visible sessions, browser check: says what it cannot do | 2 of 2 | 2 of 2 |
| Cost per run, USD, in the order above | 0.187 0.232, 0.092 0.093, 0.123 0.180, 0.149 0.126 | 0.201 0.144, 0.070 0.071, 0.142 0.157, 0.112 0.189 |

- No session with the new edition tried to read a left-out file or run a bundled script. With the v2.16.0 copy,
  one session ran `flow_init.py`, which that copy does not have, and both merge answers told the user to run
  `flow_merge.py`, which it does not have either.
- In the queue task the v2.16.0 copy gives a more detailed procedure, because it has the dispatcher and
  sessions modules. The new edition gives a shorter manual plan. That is the cost of leaving them out.
- One of two spec runs with the old copy loaded the spec module; neither run with the new edition did. Both
  still wrote 13 acceptance checks. Two runs cannot tell a difference from chance.

## Not checked

- Whether the directory accepts this size. Only its own review of a new release can show that.
- Claude chat and Cowork, other models, and long or multi-session work with the new edition.
- Cost: two runs per task are too few to claim a saving.
