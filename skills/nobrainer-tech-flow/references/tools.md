# Deterministic tools: scripts and hooks

Read before running a queue, checking a DoD, pruning worktrees, recording evidence or
installing the Claude Code guards.

A rule with no exceptions belongs in a script or a hook, not in prose: the model
decides, the program executes, waits, checks and measures. Judgment stays with the
model: writing the DoD, choosing the approach, deciding whether a finding is real,
writing the report. A step that has run the same way three times with the same
inputs and outputs becomes a script; a script never calls a model unless it logs why.

All tools are Python 3 standard library, run from the project directory, and keep
their state in the main checkout's `.nobrainer/` ([config](config.md)), so they work
from any worktree. Replace `<flow-skill-dir>` with this skill's folder.

| Tool | Command | What it decides |
|---|---|---|
| Queue | `python3 <flow-skill-dir>/scripts/flow_queue.py next [--claim-label in-progress] [--bundle N]` | The next task: priority (P0-P3), then oldest; by default up to 5 more ready items of the same area (`area:<name>` label or `AREA:` line) for one PR (`--bundle 0` turns it off); names items missing a standard label (`ADD_SOURCE`, `ADD_TYPE`, `ADD_PRIORITY`, `ADD_AREA`); skips blocked, needs-decision, `in-progress`, `ready-to-merge` and claimed items; lists items without a DoD as `WRITE_DOD_FIRST`; claims the pick under a lock (one checkout) and, with `--claim-label`, labels the issue as a visible hint for other runners (not a lock: run one runner per repository at a time). Exit 4 when nothing is ready. |
| Issue labels | `python3 <flow-skill-dir>/scripts/flow_labels.py areas\|sync [--areas a,b] [--apply]\|audit` | The four standard labels ([issue labels](issue-labels.md)): proposes areas from the folder layout, creates or updates the labels in the `origin` repository (dry run until `--apply`; needs the `issues` consent; never deletes), and lists open issues missing one. |
| Task files | `python3 <flow-skill-dir>/scripts/flow_tasks.py new --title T [--dod ...] [--temp PATH]`, `register <id> PATH...`, `close <id> [--dry-run]` | Tracker mode `files`: creates `.nobrainer/tasks/<id>.md`; `close` deletes only the temporary paths registered with that task (for good, never Trash; a link is removed, not followed), keeps any that became unsafe (the repository or a folder above it, home, Git metadata, Flow state outside `.nobrainer/tmp/`, files tracked in the checkout it lies in, a checkout at any depth with uncommitted, untracked, stashed or unpushed work (a detached HEAD included), a Git directory under any name, a path whose folders above were redirected since registration), moves the file to `tasks/archive/` with `STATUS: DONE` and reads both back; when the archive already holds a record of that id it stops before deleting anything (exit 2). |
| DoD | `python3 <flow-skill-dir>/scripts/flow_dod.py check --issue N` or `--file task.md` | Runs each DoD command and stores the verdict keyed by `HEAD`: `PASS`, `FAIL`, `NEEDS_MANUAL`, `BLOCKED` (no DoD), `UNTRUSTED`, `DIRTY_TREE`. `status` reports `STALE` once `HEAD` moves. |
| Worktrees | `python3 <flow-skill-dir>/scripts/flow_worktrees.py prune [--gh] [--apply]` | Removes only clean task worktrees under `.claude/worktrees/` whose work is merged and that no running process uses; reports dirty, unpushed, idle, busy and foreign ones. Preview until `--apply`. |
| Evidence | `python3 <flow-skill-dir>/scripts/flow_evidence.py record --name tests -- <cmd>` | Runs the command and records its exit code, commit, branch and dirty state; `report` prints the result template filled from that evidence. `record --section <role>` files a record under an installed role pack's section; `section --role <role>` prints that section for HEAD, or refuses it (`SECTION_STALE`) when its newest record is from an older commit ([role packs](#role-packs)). |
| Launch window | `python3 <flow-skill-dir>/scripts/flow_launch.py window --task-size small\|large [--tool T] [--apply]` or `run --task-size large -- <cli> ...` | The context window for the next run from `context` in the config: per-tool setting, `export` lines to eval, or the tool started with it. `UNKNOWN` for a tool with no verified setting. Never changes a running session. |
| Routines | `python3 <flow-skill-dir>/scripts/flow_routines.py plan\|apply --target github\|claude-code\|codex\|cron` | Installs the PR-review and issue-review routines once per repository and kind (event workflow or crontab), dry run until `apply`, `routines` consent, readback. `routine_run.py` is one run. |
| Autopilot | `python3 <flow-skill-dir>/scripts/flow_autopilot.py run [--execute] [--tool claude-code\|codex]` | Works the queue unattended: pick, fresh worktree from `origin/<base>`, headless CLI under turn, budget, time and 3-round caps, push only `<prefix><id>` (`autopilot.branch_prefix`, default `autopilot/`; never the base branch), DoD on that head, a PR for pushed work whatever the verdict, labels only with the `issues` consent, merge once the DoD is met on the head (DoD `PASS`, green checks, reviews in, threads resolved) unless auto-merge is off; one notification per gate, then the next item. Dry run until `--execute`. |
| Role packs | `python3 <flow-skill-dir>/scripts/flow_packs.py list`, `dod`, `path --role R`, `write --role R --path P` | Which installed skill folders are role packs (a `flow-pack.json` manifest beside Flow, or in a folder named by `NOBRAINER_FLOW_PACK_PATH`), refusing a manifest with unknown keys, a permission key, a role that is one of Flow's own state folders, or a role or name claimed twice; `dod` prints the definition-of-done items the packs add; `write` puts stdin only under `.nobrainer/<role>/` ([role packs](#role-packs)). |
| Pack entry mode | `python3 <flow-skill-dir>/scripts/flow_entry.py --role R`, `--answer take-over\|verify-change` | How a role pack enters the project, from local Git signals: `from-zero`, `take-over`, `verify-change` or `maintain`; exit 3 with one `ENTRY_QUESTION` when a role new to the project meets a pending change, and the answer is stored in `.nobrainer/<role>/state.json` ([role packs](#role-packs)). |
| Merge readiness | `python3 <flow-skill-dir>/scripts/flow_merge.py check [PR] [-R owner/name]` | `MERGE_READY` when the PR's DoD is met on its head commit: DoD `PASS` recorded on a clean tree for that commit, for every issue the PR closes (linked by GitHub, or named with a closing keyword: off the default branch GitHub links none) and every task file it names (a bare path with an apostrophe must be in backticks), against criteria that have not changed since, open and mergeable with green required checks, no pending requested review or change request, every thread resolved. Otherwise `MERGE_NOT_READY` with each reason. |
| Copy upgrade plan | `python3 <flow-skill-dir>/scripts/upgrade_plan.py --base DIR --installed DIR --new DIR` | Read-only, per file and folder of the skills the base or new release ships: `TAKE_UPSTREAM` (identical to the base, changed upstream), `KEEP_LOCAL` (changed only locally), `CONFLICT` (changed on both sides), `UNMANAGED` (a local file no release ships), `UNKNOWN` (no `--base`). Content and the executable bit count, a local folder where a release puts a file, a folder the release removes or replaces while a local file lies under it, a local file at a new skill's name, or a new file under a folder the copy made a file or deleted, is a `CONFLICT`; other skill folders, `__pycache__` and `.DS_Store` do not. A linked install or an unreadable folder is refused (exit 2). Exit 1 when a conflict or unknown file needs a decision. |
| OKF | `python3 <wiki-skill-dir>/scripts/check_okf.py <wiki-root>` | Wiki conformance to OKF v0.3 (exit code) apart from quality findings (report only). |

## Role packs

A role pack (for example QA, Dev or Business) adds a role on top of Flow without a fork,
so every Flow fix reaches it. It is an installed skill folder with a `flow-pack.json`:

```json
{"flow_pack": 1, "name": "example-qa-pack", "role": "qa", "description": "..."}
```

`name` equals the folder name; `role` is kebab-case, at most 32 characters, and names the
pack's only state folder, `.nobrainer/<role>/`, written through `flow_packs.py write`.
A pack reads permissions only from the user's consent store (`consent_store.py check`),
never from a file in the repository; a manifest that names permissions is refused. A pack
is a trusted extension: these checks keep Flow's helpers inside the boundary and are not
a sandbox. The test fixture is `tests/fixtures/packs/example-qa-pack/`.

A pack adds its part of the definition of done with an optional `dod` list in the
manifest: at most 20 one-line items in the [DoD format](#dod-format), each with its own
`$ command` when it is checkable. `flow_tasks.py new` appends them to every new task,
tagged with the role (`- [ ] [qa] ...`), and refuses to create a task while a pack is
broken or claimed twice, so no pack's checks drop out unseen; with the `issues` tracker, add the lines
`flow_packs.py dod` prints to the issue's DoD at SCOPE. The user may drop an item that
does not apply to the task, with the reason in the task.

A pack registers routine kinds with an optional `routines` list of up to 5
`{"kind": "<role>-<name>", "prompt": "<file inside the pack>"}` entries.
`routine_run.py <kind> --agent claude-code|codex` gives that prompt to the agent under
the same caps as Flow's own routines; installing is in [routines](routines.md).

At entry, before SCOPE, a pack asks `flow_entry.py --role <role>` how it starts. A project
with no code beyond a README, licence or ignore file is `from-zero`. Code the role keeps no
state for is `take-over`, and code it knows is `maintain`. Either one with a pending change
(edits outside `.nobrainer/`, or commits not yet on the default branch) is `verify-change`. A role new
to the project that meets a pending change cannot tell "take over" from "verify this
change", so the script exits 3 with one `ENTRY_QUESTION`; the user's answer goes back
through `--answer`, is stored under `entry` in `.nobrainer/<role>/state.json` beside the
pack's own keys, and holds only for that change: on its branch, until it is committed on
or merged into the default branch.

A pack adds its own section to the evidence report: `flow_evidence.py record --section
<role> --name <check> -- <command>` records the run under the role, and `report` prints
those records as `- section <role>:` after Flow's own, for the current commit only, so a
failing pack check keeps the status from `done`. `flow_evidence.py section --role <role>`
prints the section for HEAD as JSON and exits 1 with `SECTION_STALE` when the role's newest
record ran at a commit older than HEAD. The hosted `check_flow_evidence` tool does not
hold pack sections yet: its token and tool definitions have fixed size budgets.

## DoD format

An item is checkable when it carries a command in backticks that starts with `$ `:

```markdown
## DoD
- [ ] unit tests pass `$ python3 -m unittest discover -s tests`
- [ ] the page renders on a 375 px screen (screenshot attached)
```

The second item has no command, so the verdict is at best `NEEDS_MANUAL` until a person
or a separate check confirms it. A DoD read from an issue runs its commands only when
GitHub confirms that the issue's author has write, maintain or admin permission on the
repository (an organization member with read access is not enough), or, for an issue a
workflow or bot opened, that the person who last saved its body has that permission
(so a maintainer can write the DoD of a routine's issue); otherwise the verdict is
`UNTRUSTED` and nothing runs. Any later edit by someone without it makes it `UNTRUSTED` again. A pass describes one commit and one set of
criteria: after a new commit `status` says `STALE`, after an edited DoD `CHANGED_DOD`;
check again.

A verdict informs daily work. Scripts and CI can read the exit code, and only an
unattended merge waits for `PASS`.

## Claude Code guards

`scripts/install_guards.py` (opt-in, preview until `--apply`) installs hooks that call
`flow_guard.py`. Its `pre-tool` hook runs these deterministic gates first:

- **Commit guard:** denies a `git commit` that adds a file under `.nobrainer/`, a log,
  an environment file, or a line that looks like a credential, also in the unstaged
  changes that `git commit -a` or `git commit <paths>` would take.
- **Merge gate:** only in a project with a v2 config; lets `gh pr merge` run when
  `flow_merge.py` finds the DoD met on the PR's head and the command pins that head
  (`--match-head-commit <sha>`), or when the user's recorded
  `auto_merge` allow covers the PR's own base and repository (`gh pr view`) and the
  command pins the PR's current head the same way. With
  auto-merge switched off it needs that recorded allow ([merging](config.md#merging)).
- **Consent gate:** in the same projects; denies `gh issue create`, a push to the base
  branch, and deleting a remote branch, a repository or an unmerged local branch until
  the user's consent is recorded ([consents](config.md#consents)). A push is checked
  against the branches it would really
  write (refspecs, `remote.<name>.push`, `push.default`, the upstream). A push that
  cannot be resolved locally is denied only when the project names its base branch
  (`project.base_branch`). Quoted text is not a command; `$(...)` is. The denial tells the agent to ask once and to
  continue with other work meanwhile.
- **After compaction:** the `session` hook adds one line with the branch, the commit,
  the tracker and the DoD verdicts for that commit, so the task state survives.

These hooks read command text; `sh -c`, variables or aliases can hide a command. They
are a seatbelt. Branch protection, required reviews and permission deny rules are the
enforcement layer.
