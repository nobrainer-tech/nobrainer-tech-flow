# Unhobbling: Anthropic's harness review criteria

Primary source: [Anthropic, Lance Martin, "Unhobbling agent harnesses", 2026-12-08](https://claude.dev/blog/unhobbling-agent-harnesses/).
These are the latest recommendations from the Claude team for prompts, skills and agent
harnesses running on current Claude models (Opus 5.5, Fable 5.2). Refresh this reference
when a material revision changes the guidance.

The source argues that structure added to patch weaknesses of older models now holds
newer models back and adds cost without adding accuracy. Remove it on a schedule, keep
what still enforces a real boundary, and measure each change. Its numbers come from the
authors' own small support-desk benchmark, so treat them as direction, not as a standard.

| Pattern in a prompt, skill or harness | What the source reports | Recommended change |
|---|---|---|
| Verification ritual ("double-check your work", re-read after every step) | Current models check their own work; one such rule raised cost about 23% with no accuracy gain | Check the finished work once against clear completion criteria, send back specific failures, cap retries. |
| Review after every step or tool call | A per-call reviewer raised cost about 89% with no accuracy gain | One final completion check (a goal or DoD gate). |
| Scripted reasoning (`<brainstorm>` tags, a "think" tool, "write out your reasoning") | Interleaved thinking made it unnecessary; on Opus 5.5 a request to write reasoning out can be declined | Remove; use the effort setting. |
| Fixed process steps whose order or completeness does not matter | Claude Code removed over 80% of its system prompt for Opus 5 and Fable 5 with no measured coding loss | Give the goal, the reasons and the completion criteria; for each kept rule say when it applies and why. |
| Narrow or overlapping tools that become a ceiling | A general shared tool (SQL) let a large agent team coordinate faster with a third of the output tokens | Offer general tools with simple interfaces; keep a narrow tool only where it enforces a boundary or testing shows it helps. |
| Mandatory delegation or fixed sub-agent roles that mirror an org chart | A forced specialist raised cost about 55%; one agent with skills often beat a fixed team | Say when delegation pays; let the agent split work by the context each part needs. |
| A token budget smaller than the task, or a hidden limit | A too-small visible budget dropped late work from 100% to 41% resolved | Show real limits; keep hard limits only as backstops. |
| No time signal on long runs | Opus 5.5 paces work and parallel workers better with real elapsed time against the limit | Show elapsed time against the real limit; say whether to finish fast or use the resources. |
| Booster words (IMPORTANT, MUST, CRITICAL, "be extra careful") | An uncalibrated effort signal; one raised cost about 11% | Remove; if the work looks shallow, raise effort before adding instructions. |
| Unattended run with no way to report a problem | Faults (missing file, failing credential, silent tool) stay hidden | Give the agent a way to report problems; read the reports as harness bugs. |

If the agent stops too early, name the kinds of stop to avoid, but keep the required
approvals.

## Native audits

Use the host's own audit when it has one, and keep this skill's checks for the others:

- Claude Code: `/doctor prompt-audit` (2.1.283 or later) reviews the instruction files a
  session loads; it also ran headless as `claude -p "/doctor prompt-audit"` on 2.1.337.
- Custom harnesses on the Claude Platform: `/claude-api prompt-audit` and
  `/claude-api harness-audit` from the `claude-api` skill.

In the source, these audits found eight planted anti-patterns and cut cost per ticket
about 23% while accuracy rose slightly. The source also warns that the guidance may not
fit every harness: run a frozen before/after scenario for each applied change
(`nobrainer-autoimprove`), and treat an audit finding as a candidate until it passes.
