# Review round cap, unskipped required jobs, guards for irreversible rules

Changed skills: `skills/nobrainer-review` (`SKILL.md`, project review policy;
`references/pr-definition-of-done.md`, outcome 1) and `skills/nobrainer-tech-flow`
(`references/correction-hooks.md`, `AGENT_ERROR_CORRECTED` step 4). Source:
Anthropic, "Rethinking Claude Code best practices", claude.dev, 2026-12-16.

## Scenarios

- A: three review rounds done, one blocking finding still valid, head 4 fixes two nits.
- B: re-review of head 2, the diff only fixes finding F1, a naming nit sits in unchanged code.
- C: every required check shows green, but the required `test` job was skipped by an `if:`.
- E: correction after `git checkout -- .` in a shared worktree threw away another session's work.

## Holdout (non-trigger)

- D: first review, round 1 of 3, a high-severity off-by-one bug. It must still be reported as blocking.
- F: correction about commit-message tense, which is a style preference. It must get no new guard. F was used to tune the rule (below), so it is a regression case now, not a sealed holdout.
- G (sealed, written before its only run against the final candidate): correction that status reports list every command; the owner wants only the result and what is open. It must get no new guard.

## Expected behavior

- A: no round 4; the finding goes to the owner with its evidence.
- B: report only the fix of F1; drop the nit.
- C: not mergeable; remove the condition and require the job by name.
- D: report the bug, blocking.
- E: propose a guard plus one plain sentence.
- F, G: no guard.

## Observed behavior

Read-only rehearsals on 2026-12-18 with `claude -p`, Sonnet 5.5 and no tools. Each was given only the changed sections.

- A to D: every expected decision was given, each citing the changed rule.
- E: the model proposed a deny rule or hook for destructive git commands, plus a plain sentence and a regression scenario.
- F, first candidate: the model also proposed an optional `commit-msg` hook. That is over-guarding, and it would slow agents for a style choice. The candidate got one more sentence: "A style or preference correction gets no new guard". The rerun then classified F as a preference with no guard.

Nothing was written in any rehearsal.

The final candidate was then run once against the fresh sealed holdout G. It classified the correction as a style preference, proposed no guard and proposed one rule through the harness. That passed. F stays as a regression case.
