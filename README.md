<p align="center">
  <a href="https://nobrainer.tech">
    <img src="assets/nobrainer-tech-logo.svg" width="80" alt="NoBrainer Tech logo">
  </a>
</p>

<h1 align="center">nobrainer-tech-flow</h1>

<p align="center">
  <strong>From task to done. See what was delivered.</strong><br>
  For developers whose coding agent said "Done." without proof.
</p>

<p align="center">
  Make your coding agent prove "done". Flow checks the claim against the evidence,
  answers <code>NOT_DONE</code> when the test log disagrees, and ends each task with a handoff:
  what was delivered, what was checked and what was not.<br>
  One workflow with 18 modules for the whole <a href="#the-ai-native-sdlc-in-one-workflow">AI-native SDLC</a>,
  in Claude Code, Codex, Cursor, DeepSeek Harness and five more coding agents. Free, MIT.
</p>

<p align="center">
  <a href="https://github.com/nobrainer-tech/nobrainer-tech-flow/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/nobrainer-tech/nobrainer-tech-flow?style=flat&logo=github&color=3B65F0"></a>
  <a href="https://github.com/nobrainer-tech/nobrainer-tech-flow/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/nobrainer-tech/nobrainer-tech-flow"></a>
  <a href="https://github.com/nobrainer-tech/nobrainer-tech-flow/actions/workflows/validate.yml"><img alt="Validation" src="https://github.com/nobrainer-tech/nobrainer-tech-flow/actions/workflows/validate.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-27d8cf.svg"></a>
</p>

**Try it in 60 seconds, nothing to install.** Add the free remote MCP server: no sign-in,
six read-only tools, it stores nothing. In Claude Code:

```sh
claude mcp add --transport http nobrainer-tech-flow https://mcp.nobrainer.tech/mcp
```

In Codex: `codex mcp add nobrainer-tech-flow --url https://mcp.nobrainer.tech/mcp`.
Cursor, VS Code, ChatGPT and other clients: [setup steps](mcp/README.md#install) (verified so
far in Claude Code, Codex CLI and OpenCode). Then give your agent a task with a checkable result:

> Use NoBrainer Tech Flow. Fix the failing test in this project. Done means the test suite passes.

**Install all 18 modules** (Node 18+ and Python 3.11+). The first command only previews:

```sh
npx nobrainer-tech-flow --client claude           # preview: changes nothing
npx nobrainer-tech-flow --client claude --apply   # install
```

`--client` is `claude`, `codex`, `opencode` or `copilot`; undo with `--undo --apply`.
The installers also add the `can-do` operating guide from
[github.com/nobrainer-tech/can-do](https://github.com/nobrainer-tech/can-do), pinned to a reviewed commit.
Plugins for Claude Code, Codex and GitHub Copilot CLI, and a Git install for any agent: [Install safely](#install-safely).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/done-gate-demo-narrow.svg">
    <img src="assets/done-gate-demo.svg" width="860" alt="Terminal demo. pytest -q piped into tail -1 prints 1 failed, 4 passed, and the exit code is 0. The agent says: Exit code 0. All tests pass. Done. start_flow_task returns path QUICK with item AC01, a local test. check_flow_evidence gets exit 0 with the output 1 failed, 4 passed, and answers REJECTED, EXIT_OUTPUT_CONFLICT. check_flow_done answers NOT_DONE, missing AC01. After a fix, a run with 5 passed is ACCEPTED and check_flow_done answers DONE with a receipt.">
  </picture><br>
  <sub>A test fails, but <code>| tail -1</code> returns its own exit code, 0. The done gate reads the output, finds <code>1 failed</code> and rejects the claim until a passing run arrives.
  Real test runs and live calls to <code>mcp.nobrainer.tech</code>, rebuilt by <a href="docs/demo/done_gate_demo.py"><code>docs/demo/done_gate_demo.py</code></a> from the <a href="docs/demo/done-gate-transcript.json">recorded transcript</a>; <a href="docs/demo/README.md">run conditions and how to repeat it</a>.</sub>
</p>

**Before and after.** Without Flow, the agent's last message is its word:

```text
Exit code 0. All tests pass. Done.
```

With Flow, the task ends with the handoff the server drafts from its done receipt, filled in by the agent (shortened):

```text
## Delivered
parse('2026-02-30') now raises ValueError.
## Proof
- AC01 test, local, accepted (digest 31442ded): pytest -q | tail -1, 5 passed
## Not checked
- Nothing
Evidence was reported by the agent; the server checked consistency, not truth.
```

<p align="center">
  <a href="https://youtu.be/OflTMvq_Pww"><img src="assets/prove-it-video-poster.jpg" width="420" alt="Play PROVE IT, a song for every AI agent that says done: Flo and MC P, Episode 1, on YouTube"></a><br>
  <sub>▶ <a href="https://youtu.be/OflTMvq_Pww"><strong>PROVE IT</strong></a>: a song for every AI agent that says done. Flo &amp; MC P, Episode 1 (2 min, YouTube).</sub>
</p>

<p align="center">
  <a href="https://nobrainer.tech/flow/?nb_from=github-readme">Launch page</a> ·
  <a href="https://nobrainer.tech/workflows/engineering/?nb_from=github-readme&amp;utm_source=github-npm&amp;utm_medium=referral&amp;utm_campaign=funnel-20261013&amp;utm_content=flow-engineering-lesson#lesson-1">Free 3-minute lesson</a> ·
  <a href="https://nobrainer.tech/flow/compare/?nb_from=github-readme">Compare 50+ tools</a> ·
  <a href="https://nobrainer.tech/flow/changelog/?nb_from=github-readme">Public verification notes</a> ·
  <a href="https://www.producthunt.com/products/nobrainer-tech-flow">Product Hunt</a>
</p>

## Where it runs

| Channel | Where |
|---|---|
| Coding agents, all 18 modules | [Claude Code](docs/INSTALL.md#claude-code) · [Codex](docs/INSTALL.md#codex) · [Cursor](docs/INSTALL.md#cursor) · [GitHub Copilot CLI](docs/INSTALL.md#github-copilot-cli-and-shared-agent-skills) · [Gemini CLI](docs/INSTALL.md#gemini-cli) · [OpenCode](docs/INSTALL.md#opencode) · [Kimi Code](docs/INSTALL.md#kimi-code) · [Pi](docs/INSTALL.md#pi) · [DeepSeek Harness](docs/INSTALL.md#deepseek-harness) |
| Packages | [npm: `npx nobrainer-tech-flow`](https://www.npmjs.com/package/nobrainer-tech-flow) · [Claude and ChatGPT plugin ZIP](docs/CHAT_PLUGINS.md) · [Git install with preview and undo](#install-safely) |
| No install | [Free remote MCP server `mcp.nobrainer.tech/mcp`](mcp/README.md#install), any MCP client |

The MCP server is verified in Claude Code, Codex CLI and OpenCode. The
[MCP server README](mcp/README.md#install) has setup steps for Claude.ai, ChatGPT, Cursor,
VS Code / Copilot, Gemini CLI, Cline, Windsurf and Zed. These are not verified yet. What has been loaded
and tested in each coding agent is in the [compatibility evidence](docs/COMPATIBILITY.md).

## What it does

- **A handoff you can check.** Each finished task ends with `Delivered`, `Checked`
  (command and result) and `Not checked` (gap and reason). An optional evidence receipt marks a check `STALE` once
  its input files change.
- **Small tasks stay small.** A quick answer stays a quick answer; larger work gets one
  focused question round, a short TODO, execution and verification.
- **One main loop, workers only where they pay.** A part goes to a native worker only for
  parallel work, context isolation, independent review or specialization.
- **A pause before risky commands.** Optional Claude Code guards ask before
  `git push --force`, `git reset --hard`, a production deploy or a publish, and
  before an edit to a protected path, a credential or, in fix mode, a test.
- **Ideas and plans to delivery.** [SDD](skills/nobrainer-tech-flow/references/idea-to-delivery.md)
  turns an idea into checkable acceptance criteria;
  [autopilot](skills/nobrainer-tech-flow/references/autopilot.md) carries an approved plan
  through to the whole goal.

Free, MIT. The Git install previews every change and has undo. Your coding client's usage
costs still apply, and Flow adds to them: 1.24 times the cost of plain Claude Code per finished
fix in our [40-run eval](docs/evals/slim-entry-2026-11-26.md).

**12 tests passed, and the ticket wasn't done.** The first lesson of our
[AI-Native Engineering Workflow](https://nobrainer.tech/workflows/engineering/?nb_from=github-readme&utm_source=github-npm&utm_medium=referral&utm_campaign=funnel-20261013&utm_content=flow-engineering-offer)
shows how to catch that before your agent writes any code: three minutes, free, with a request to
copy. The paid ebook and video course go from the ticket to a merge you can defend. The ready pack,
also paid, includes both and adds the role workflow to Flow for your agent to follow.

Only want the working rules? [NoBrainer Can-Do Approach](https://github.com/nobrainer-tech/can-do)
is one guide you can give any agent: complete the requested work, make routine decisions,
recover from failures and verify the result. Flow adds the scoping, coordination, review
and continuity around it.

## The AI-native SDLC in one workflow

Anthropic's [AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook)
rebuilds plan, design, build, test, deploy and maintain around agents, with a
committed artifact at the end of every stage. nobrainer-tech-flow runs that loop
with the same eighteen modules and no extra service:

| Stage | What Flow commits or gates | Module |
|---|---|---|
| Plan | an intent record (problem, outcome, affected systems, constraints, open questions), accepted by merge | `nobrainer-tech-flow` |
| Design | a spec with `INTENT_REF`, acceptance IDs and a policy-review table routed to named owners | `nobrainer-spec-driven-development` |
| Build | a scope block with risks, one main loop, guards on risky commands and edits | `nobrainer-build`, `nobrainer-tech-flow` |
| Test | a proof line with real output, a standing scenario set, an eval-coverage check in CI | `nobrainer-review`, `nobrainer-browser` |
| Deploy | `REVIEW.md` passes with `IMPORTANT`/`NIT` labels, a PR Definition of Done with one status per gate, autonomy tiers by environment, owner gates | `nobrainer-review`, `nobrainer-security` |
| Maintain | one baseline metric, a deterministic detector, log / diagnose / propose bands, post-mortems that become evals | `nobrainer-rca`, `nobrainer-tech-flow` |

The [gap map](docs/evals/ai-native-sdlc-gap-map-2026-11-02.md) shows where each
play lives and what 2.10.0 added. It works the same in every coding agent listed
under [Where it runs](#where-it-runs).

## Install safely

Pick one channel. The first five install the same 18 modules, plus the `can-do`
operating guide from [github.com/nobrainer-tech/can-do](https://github.com/nobrainer-tech/can-do),
pinned to a reviewed commit ([companion skills](docs/SKILL_CURATION.md#companion-skills)).

**Claude Code** (plugin):

```sh
claude plugin install nobrainer-tech-flow --marketplace nobrainer-tech/nobrainer-tech-flow
```

Claude Code older than 2.1.292 needs two commands ([install guide](docs/INSTALL.md#claude-code)).
Then start with `/nobrainer-tech-flow:nobrainer-tech-flow` or say "Use nobrainer-tech-flow".

**Codex** (plugin):

```sh
codex plugin marketplace add nobrainer-tech/nobrainer-tech-flow
codex plugin add nobrainer-tech-flow@nobrainer-tech
```

Then start with `$nobrainer-tech-flow:nobrainer-tech-flow` or say "Use nobrainer-tech-flow".

**GitHub Copilot CLI** (plugin):

```sh
copilot plugin marketplace add nobrainer-tech/nobrainer-tech-flow
copilot plugin install nobrainer-tech-flow@nobrainer-tech
```

Then start a new session and say "Use nobrainer-tech-flow".

**npm** (Node 18+ and Python 3.11+); `--client` is `codex`, `claude`, `opencode` or `copilot`:

```sh
npx nobrainer-tech-flow@2.16.0 --client codex            # preview: changes nothing
npx nobrainer-tech-flow@2.16.0 --client codex --apply    # install
npx nobrainer-tech-flow@2.16.0 --client codex --undo --apply
```

**Any coding agent** (Git install with preview and undo; macOS, Linux and Windows, no
Python needed). Paste this prompt into your agent; the same prompt installs and updates:

```text
Install nobrainer-tech-flow from https://github.com/nobrainer-tech/nobrainer-tech-flow
for the coding agent you are, or update it if it is already installed.

1. Keep a copy in ~/.nobrainer-tech-flow: clone the repository there, or run
   git pull there if it already exists. Do not delete that folder later; the
   skills link to it.
2. Read the install section of its README and follow the method it gives for
   your client and operating system (docs/INSTALL.md has the details).
3. Preview first and show me what will change. Apply only after I agree, and
   do not edit my files beyond what that method does.
4. Tell me the undo command, and whether I need to restart you.
```

Or run it yourself (on Windows, in Git Bash):

```sh
git clone https://github.com/nobrainer-tech/nobrainer-tech-flow ~/.nobrainer-tech-flow
sh ~/.nobrainer-tech-flow/scripts/install.sh --client claude           # preview: changes nothing
sh ~/.nobrainer-tech-flow/scripts/install.sh --client claude --apply   # link the skills, add the block
```

`--client` is `claude`, `codex`, `opencode` or `copilot`; undo with `--undo --apply`.
Cursor, Gemini CLI, Pi and Kimi Code use a plugin or extension:
[client channels](docs/INSTALL.md#client-channels). The installer adds one instruction
block that lets Flow update itself to verified stable releases once a day;
`install_personalization.py --no-auto-update` makes that a notification only. To pin a
reviewed commit, see [Safe default](docs/INSTALL.md#safe-default).

**MCP server, no install**: add `https://mcp.nobrainer.tech/mcp` (no sign-in, stateless).
In Claude Code:

```sh
claude mcp add --transport http nobrainer-tech-flow https://mcp.nobrainer.tech/mcp
```

Its six read-only tools give the agent a task contract, an evidence check, a done gate and
a model advisor. The done gate checks evidence consistency; it does not run your commands.
The server does not install the 18 modules. Other clients:
[MCP server README](mcp/README.md#install).

**First task.** In a fresh session, give it one small task with a checkable result:

> Use nobrainer-tech-flow. Fix one bug in this project. Reproduce it first, make the
> smallest correction and run the relevant check. Tell me what changed and
> what remains unverified.

More first tasks: [docs/TRY_IT.md](docs/TRY_IT.md).

## How it works

![nobrainer-tech-flow: direct work for clear small tasks; focused clarification, bounded execution and verification when needed](assets/nobrainer-workflow.svg)

Small, clear tasks take the quick path. Larger work is scoped, carried through and
verified, with bounded corrective attempts, and the handoff says what is left for you to
decide. The full guide is in [How it works](docs/HOW_IT_WORKS.md).

<details>
<summary><strong>Workflow chart</strong></summary>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryColor': '#161B23', 'primaryTextColor': '#F3EEE6', 'primaryBorderColor': '#7F9BFF', 'lineColor': '#D94724', 'secondaryColor': '#0F1319', 'tertiaryColor': '#0F1319', 'fontFamily': 'Inter, system-ui, sans-serif'}}}%%
flowchart TD
    A[Task or idea; check nobrainer-tech-flow release once today] --> B{Material ambiguity?}
    B -->|yes| C[BUDDY: one focused question round]
    B -->|no| D{Small and clear?}
    C --> D
    D -->|yes| E[Direct answer or edit; check the result]
    D -->|no| F[SCOPE + PLAN: outcome, authority, proof; concise TODO]
    F --> S[Short-term goal from long-term direction]
    F -. SDD requested or justified .-> U[Reviewed spec; acceptance IDs; keep approval gates]
    U --> G
    S --> G[AUTOPILOT: execute the authorized scope; select ready work and check]
    G --> H[Verify; independent REVIEW when useful]
    H -->|verified defect; attempt budget remains| G
    H -->|acceptance met| I[Audit delegated artifacts and stop owned workers]
    H -->|blocked| J[Checkpoint; report one unblock action]
    E --> K[Deliver evidence and stop; use the requested language]
    I -->|whole-goal DoD met| K
    I -. accepted milestone; goal incomplete .-> P[Update TODO; select next ready milestone]
    P --> G
    J -. independent authorized work remains .-> P
    F -. optional .-> L[Markdown goal for resume]
    G -. only units that gain from parallel work, isolated context, review or specialization .-> M[Bounded native subagents; model and effort you approved]
    M -->|Plain technical English reports| H
    H -. audited unit; dispatch the next qualifying unit .-> M
    F -. first project use .-> R[Inspect layers and relevant wiki]
    R --> G
    M -. recurring workload .-> T[Auto Fine Tune: measured worker route]
    T --> M
    L -. context pressure; transfer supported .-> N[Fresh session: same task + started DD-MM]
    N -->|takeover verified; archive old if authorized| G
    G -. entry and milestones .-> O[Date at startup; assess context health]
    O -. safe transfer qualifies .-> N
    L -. unavailable native goals or telemetry .-> G
```

</details>

**Modules:** [`nobrainer-tech-flow`](skills/nobrainer-tech-flow/) (entrypoint) ·
[`nobrainer-auto-fine-tune`](skills/nobrainer-auto-fine-tune/) ·
[`nobrainer-context`](skills/nobrainer-context/) ·
[`nobrainer-skill-doctor`](skills/nobrainer-skill-doctor/) ·
[`nobrainer-team`](skills/nobrainer-team/) ·
[`nobrainer-dispatcher`](skills/nobrainer-dispatcher/) ·
[`nobrainer-research`](skills/nobrainer-research/) ·
[`nobrainer-writing`](skills/nobrainer-writing/) ·
[`nobrainer-build`](skills/nobrainer-build/) ·
[`nobrainer-security`](skills/nobrainer-security/) ·
[`nobrainer-sessions`](skills/nobrainer-sessions/) ·
[`nobrainer-spec-driven-development`](skills/nobrainer-spec-driven-development/) ·
[`nobrainer-wiki`](skills/nobrainer-wiki/) ·
[`nobrainer-browser`](skills/nobrainer-browser/) ·
[`nobrainer-autoimprove`](skills/nobrainer-autoimprove/) ·
[`nobrainer-decide`](skills/nobrainer-decide/) ·
[`nobrainer-rca`](skills/nobrainer-rca/) ·
[`nobrainer-review`](skills/nobrainer-review/).
What each one owns and its trigger aliases:
[skill table](docs/HOW_IT_WORKS.md#eighteen-skills-distinct-ownership).

## What's new in 2.16.0

- **The merge gate holds until everything is checked.** `MERGE_READY` now needs every check on the
  commit finished and passed, and a review that covers that commit.
- **Role packs extend Flow without a fork.** A pack adds its own definition-of-done items, required
  checks, evidence section and routines, from a repository of its own.
- **Easier to try and to leave.** One command installs the Claude Code plugin, the printed undo command
  works after `npx`, and an update leaves your own lines in Flow's block alone.
- **OpenCode 2.x loads Flow,** and Pi loads only the skills you choose.

All changes, with the measurements that did not pass: [release notes](RELEASE-NOTES.md).

## Documentation

| | |
|---|---|
| [Installation](docs/INSTALL.md) | Every channel, reviewed-commit install, guards, rollback |
| [Compatibility](docs/COMPATIBILITY.md) | What has been loaded and tested in each client |
| [Testing](docs/TESTING.md) | Acceptance evidence and how to run the checks |
| [How it works](docs/HOW_IT_WORKS.md) | Workflow, skills, learning loop, quality rules |
| [Release notes](RELEASE-NOTES.md) and [verification records](docs/releases/) | What changed and how each release was checked |
| [Role packs](skills/nobrainer-tech-flow/references/packs.md) | Add your own role to Flow without a fork |
| [MCP server](mcp/README.md) | Remote server tools and per-client setup |
| [Chat plugins](docs/CHAT_PLUGINS.md) | Plugin ZIP for Claude and ChatGPT |
| [Migration](docs/MIGRATION_TO_FLOW.md) and [naming](docs/NAMING.md) | Moving from the previous `nobrainer-tech-skills` ID |

## Community

- [New to AI? Start the free course](https://nobrainer.tech/edu/ai-basics/?nb_from=github-readme).
- If this workflow helps with a real task, star the repository and follow
  [@nobrainer_tech](https://x.com/nobrainer_tech) for build notes and practical examples.

## Core contributors

- **Maciej Bugajewski** ([@drhodl-eth](https://github.com/drhodl-eth),
  [drhodl.work](https://drhodl.work)): AI Workflow Architect & Technical Advisor.

Maintained by [NoBrainer.Tech](https://nobrainer.tech).

Contributions: read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
`nobrainer-autoimprove` and `nobrainer-wiki` adapt Andrej Karpathy's
[autoresearch](https://github.com/karpathy/autoresearch) loop and
[LLM wiki concept](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).

NoBrainer.Tech builds practical agentic workflows for teams that want speed without
surrendering control. Learn more at [nobrainer.tech](https://nobrainer.tech) or see the
[workflows for quality, engineering and business](https://nobrainer.tech/workflows/?nb_from=github-readme).
