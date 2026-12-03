# Routines setup: PR review and issue review — 2026-12-02

The question: can Flow set up the PR-review and issue-review routines for a repository
on each tool, once per repository and kind, as a dry run by default, only with the
user's recorded consent, with a readback, and without storing a secret?

What changed:

- `nobrainer-tech-flow` `scripts/flow_routines.py` (`plan` / `apply`),
  `scripts/routine_templates.py` (what each target installs) and
  `scripts/routine_run.py` (one run of a routine).
- Targets: `github` (an Actions workflow per kind, triggered by pull-request or issue
  events with a daily fallback, Flow pinned to the release tag); `claude-code` and
  `codex` (a crontab line that runs the tool headless under caps: Claude Code with
  `--max-turns` and `--max-budget-usd`, Codex with a time cap only); `cron` (the
  deterministic checks for any other tool).
- New consent scope `routines` (`flow_config.py`, `references/config.md`);
  `references/routines.md` "Set up"; `tools.md`; adapter manifests (`scheduler`);
  `docs/COMPATIBILITY.md`; the `scheduler-dedupe` release gate includes the new tests.

## Method

`tests/test_flow_routines.py` runs the scripts against a temporary repository with a
fake `gh` and a fake `crontab` on `PATH`:

- `plan` writes nothing; issue review is skipped unless the tracker is `issues`;
- `apply` without the consent exits 3 and writes nothing;
- `apply` with the consent writes the workflow, reads it back, names
  `ANTHROPIC_API_KEY` without a value, and a second `apply` reports `EXISTS`; an edited
  workflow is `EXISTS_DIFFERENT` and left alone; a crontab target for the same kind is
  `EXISTS_ELSEWHERE`;
- a crontab routine is tagged with the project and kind and never doubled;
- no template holds a secret value; write permission only with an agent;
- `routine_run.py pr-review` checks the linked issue's DoD on the PR head in a
  temporary worktree (removed afterwards; the main checkout is untouched), skips a PR
  from a fork, posts one comment and leaves it when unchanged;
- `issue-review` lists issues without a DoD and does not comment over a pending
  DoD proposal; the headless commands carry their caps, and a fake `claude` started by
  the routine receives `--max-turns`, `--max-budget-usd` and the project's launch window
  (`flow_launch.py`, stacked on G1).

The flags were read on this machine: `claude --help` 2.1.334 (`-p`, `--max-turns` in
the binary, `--max-budget-usd`, `--permission-mode auto`), `codex exec --help` 0.169.0
(`--sandbox workspace-write`, `-c`; the binary carries
`sandbox_workspace_write.network_access`). Neither CLI has a scheduler subcommand.

Bot review of the first push found three gaps, each with a failing test first
(`tests/test_routine_review_fixes.py`, 5 tests): a workflow already at the path without
the marker in its first lines was overwritten; `--comment` posted without the `issues`
consent; `--issue N` read a list capped at 200 issues. Now the file is kept
(`EXISTS_DIFFERENT`), comments need the consent (a workflow comments only when it was
recorded at install, otherwise it asks for read permission only), and a named issue is
read directly.


The second review found three more, again failing first: a comment by someone else that
quoted the Flow marker was taken for Flow's own and edited; Flow's comment beyond the
first 100 was missed and posted again; and at the time cap the agent's child processes
kept running. Now Flow edits only a marked comment written by its own login (the token's
user, else the Actions bot), reads every page, and runs the agent in its own process
group that is stopped whole at the cap.

The third review: an item event and the daily run used different concurrency groups and
could post two comments. Both now share one group per repository and kind (test failing
first).


The fourth review: an event from a fork gives a read-only token, so a comment was refused
and the whole run failed. The workflow now marks such events (`FLOW_READ_ONLY`) and the
run only reports; any refused comment is reported for its item and the run goes on
(test failing first).

## Results

ROUTINES_SETUP_RESULT: PASS (deterministic, 19 tests, fake gh, crontab and claude)

Not checked here: the workflow running on GitHub, a real crontab firing, and a real
Claude Code or Codex routine run. Those stay `NOT_VERIFIED` until a recorded run.
