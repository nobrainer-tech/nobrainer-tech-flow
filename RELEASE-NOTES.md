# nobrainer-tech-flow release notes

## v2.17.0 - 2027-01-02

- **GitHub Copilot CLI installs Flow as a plugin.** `copilot plugin marketplace add nobrainer-tech/nobrainer-tech-flow`,
  then `copilot plugin install nobrainer-tech-flow@nobrainer-tech`. Checked in Copilot CLI 1.0.129 with a local
  mock model: 19 skills listed and the entry skill loaded. No session hook, and no real model run yet:
  `docs/evals/copilot-plugin-2026-12-31.md`.
- **A smaller Claude directory edition.** The directory refused v2.16.0 because about 518 KB of text is more
  than it reviews in full. The edition now holds ten core modules and can-do in about half the text, and its
  check refuses a link or a route to anything it leaves out. GitHub, npm, the plugin ZIP and the MCP server
  keep all eighteen modules: `docs/evals/directory-edition-core-2027-01-01.md`.
- **The model advisor knows the OpenCode Go plan by its name.** `recommend_flow_model` read "OpenCode Go"
  as an unknown model; it now ranks the models of that plan.
- **A Definition of Done item passes only when all its commands pass.** `flow_dod.py check` ran only the first command of an
  item and reported the item as passed, so a failing second command could go unseen. Now they run in order, and the first failure fails the item.
- **Progress updates when something changed.** The entry skill no longer asks for a line every few tool calls or
  draws a checklist. Paired runs solved the same 20 of 20 tasks at level cost, with longer silences between
  updates: `docs/evals/leaner-skills-2026-12-22.md`.
- **A resumed task notices when its plan is not in the new worktree.** A worktree starts from the remote's
  default branch, so a plan committed only on a local branch was missing and no step said so. When the task
  names such a commit, Flow now checks for it before the first edit and reports what is missing.

## v2.16.0 - 2026-12-22

- **The merge gate waits for every check and for a review.** `flow_merge.py check` printed
  `MERGE_READY` while a test still ran, had failed or was cancelled, in any repository whose branch
  rules require no check by name. Now every check on the head must finish and pass. Name a helper job
  that tests nothing, such as one that posts a comment, in the new `pr.optional_checks`. Once a review
  bot has reviewed the pull request, the head also needs a review, a person's approval or the author's
  written verdict on the last findings (nobrainer-tech-flow#295, #299).
- **Role packs: extend Flow without a fork.** A skill folder with a `flow-pack.json` adds a role
  to Flow: items in every task's definition of done, checks that must run at the current commit
  before the report says done, its own section of the evidence, and routines. `flow_packs.py add`
  registers a pack that lives outside Flow's own skills, for one project or for all, in the
  user's settings and never in the repository. `flow_entry.py` tells the pack how it starts,
  also in GitHub Actions and GitLab CI. `requires_flow` names the oldest Flow a pack works with,
  so an older one says "update Flow" instead of failing on a key it does not know. Guide:
  `skills/nobrainer-tech-flow/references/packs.md`.
- **The undo command printed after `npx` works.** It named `scripts/install.py`, a file an npm user
  does not have. It now reads `npx nobrainer-tech-flow@<version> --client <client> --undo --apply`,
  and every command and document the installers print works from any folder.
- **The model advisor answers from an old snapshot.** Two weeks after its fetch date
  `recommend_flow_model` returned an empty list. It now ranks the models it has and marks the answer
  `expired: true` with the date. The snapshot is from 2026-12-22, and a measured model stays listed
  until its successor has scores.
- **One command installs the Claude Code plugin**: `claude plugin install nobrainer-tech-flow
  --marketplace nobrainer-tech/nobrainer-tech-flow` (Claude Code 2.1.292 or later).
- **Shorter writing and decision skills.** `nobrainer-writing` says what good text does instead of
  prescribing six passes and an eight-line form. `decide` asks two questions about its leading option;
  the blind attack and three mechanisms stay for `deep decide`. In paired runs both kept their results.
  The same treatment of the build and review skills did not pass its comparison, so those stay as they
  were: `docs/evals/leaner-skills-2026-12-22.md`.
- **Skill doctor checks for structure written for older models.** A new reference,
  `nobrainer-skill-doctor/references/unhobbling.md`, carries Anthropic's latest harness
  guidance ("Unhobbling agent harnesses", 2026-12-08): verification rituals, per-step
  review, scripted reasoning, booster words, fixed steps, forced delegation, narrow tools,
  too-small or hidden budgets, missing time signals and missing problem reports. The
  doctor also runs the host's native audit where one exists (Claude Code
  `/doctor prompt-audit`, the `claude-api` prompt and harness audits), and each applied
  change needs a before/after measurement.
- **Review rounds end.** `nobrainer-review` stops after three rounds unless `REVIEW.md` says
  otherwise, and a new round reads only what changed since the last one.
- **Your lines in Flow's block stay.** An update used to replace a rule you had written inside the
  managed block without a word. It now leaves such a block as it is, names the line and says how to
  update. A project can also opt out of the block for good (nobrainer-tech-flow#297).
- **OpenCode 2.x loads Flow.** The plugin's export was refused there and the session started without
  Flow. One package now works in 1.x and 2.x (nobrainer-tech-flow#277).
- **Pi keeps the skills you choose.** The Pi extension no longer adds the whole `skills/`
  folder through `resources_discover`, which Pi applies outside package filters: with
  `"skills": []` Pi loaded all 19 skills instead of none. Skills now come only from the
  package manifest; Pi `1.9.0`'s loader loads 0, 1 or 19 as the filter says.
- **Pi keeps its cache.** Flow's bootstrap no longer gets a new timestamp for every request.
- **Upgrade plan for a copied install.** `upgrade_plan.py` compares each file in three states, so an
  edit of yours is no longer mistaken for an upstream change. It only reads.
- **Safer unattended runs.** The issue autopilot waits for checks that have not started, takes in a
  moved base before a merge and trusts a bot-opened issue once a maintainer saved its text. Closing a
  task stops before it deletes anything when an archive with that name exists.
- **`deep decide` ranks its options,** states what it may decide and says what to do when an earlier
  attempt's outcome is unknown. A spec can opt in to `spec_lint.py`, which flags acceptance criteria
  without a stimulus or a result.

## v2.15.5 - 2026-12-09

- **Claude directory edition names no MCP server.** The directory refused v2.15.4 with
  "Plugin text adds a server the plugin does not declare": the copy's `docs/CHAT_PLUGINS.md`
  told the user to add the remote MCP server as a custom connector, and the copy declares no
  server. The edition now ships its own `docs/CHAT_PLUGINS.md` and drops the server paragraph
  from `docs/PRIVACY.md`; a new edition rule refuses the server's address, a custom-connector
  step or an MCP configuration anywhere in the copy. GitHub, npm, the plugin ZIP and the MCP
  server are unchanged.
- **Merge gate checks every claimed item.** `flow_merge.py check` no longer prints
  `MERGE_READY` while an issue the pull request closes by keyword off the default branch, or a
  bare task path with an apostrophe, has no DoD `PASS` (nobrainer-tech-flow#240).
- **A model readback that names another model is a `MISMATCH`.** `MODEL_READBACK` gains
  `MISMATCH` for a host that accepts one model and runs another, so such a run is never
  reported as verified (nobrainer-tech-flow#228).
- **npm readback waits out registry lag.** The `Publish npm` workflow reads the version back
  for up to 20 minutes, reports `PUBLISHED_NOT_YET_READABLE` instead of a plain failure, and a
  rerun from the same tag skips the publish (nobrainer-tech-flow#247).
- **`decision_config.py show --strict`** exits non-zero on a broken decisions configuration,
  so a doctor or CI step can notice it; ordinary work still falls back to core
  (nobrainer-tech-flow#223).
- **Bounded-runner tests pass as a background job.** The SIGINT test no longer fails when the
  suite runs with SIGINT ignored, as in `nohup ... &` or an autopilot (nobrainer-tech-flow#238).

## v2.15.4 - 2026-12-08

- **OpenAI plugin directory.** The plugin ZIP's `mcp.json` and `.mcp.json` declare the
  server's authentication as `extensions["com.openai"].auth.type: "none"`, as OpenAI's
  submission guide asks of a new public submission. Review cases P3 and P5 now state what
  the reviewer sees in every case: P3 records the failing run even when the agent sends no
  contradictory claim, and P5 names the result after the benchmark snapshot expires.
- **Model advisor reads app names as people write them.** `recommend_flow_model` folds
  spaces and underscores in provider and app names ("Claude Code", "claude_code"), and an
  unknown name beside a known provider, app or model is only noted instead of emptying the
  shortlist (nobrainer-tech-flow#249, live since 2026-12-08).

- **Fallback review when no bot reviews a PR.** A new Review reference,
  `fallback-review.md`, describes how a separate local model can stand in for a review bot
  that is out of credits or silent. It covers when to start one, which paths each reviewer may
  not review, a fresh checkout of the head, a fixed answer form, and a PR comment marker that
  caches the verdict on head, base and diff. The verdict binds and the rounds are capped.
  Gate 7 of the PR Definition of Done links it.
- **Four standard issue labels.** Every issue carries `source:<who>` (owner, agent, routine,
  review, customer, partner), `type:<kind>` (fix, feature, core, docs), `prio:P0`-`P3` and
  `area:<name>`. The new `flow_labels.py` proposes areas from the folder layout, creates the
  labels in a repository (dry run until `--apply`, `issues` consent) and lists open issues
  missing one; the queue names them (`ADD_SOURCE`, `ADD_TYPE`). Reference: `issue-labels.md`.
- **One area at a time by default.** `flow_queue.py next` now also takes up to 5 ready items
  of the picked item's area (`--bundle 0` turns it off), and the unattended runner works
  them as one branch and one PR with a `Fixes #N` line each; every item's DoD must pass on
  the head. The agent prints `UNBUNDLE: <id>` for an item that touches other files, and the
  runner releases it for a later run. Issues with an open PR are never bundled, the merge
  waits while the PR misses an item, and a dropped item's old DoD record no longer blocks
  the PR (`flow_merge.py` counts only the items the PR closes or names).

## v2.15.3 - 2026-12-07

A patch release for the Claude directory edition only. Flow itself works exactly as in
2.15.2 on GitHub, npm, the plugin ZIP and the MCP server.

- **The directory edition never updates itself.** The directory refused the 2.15.2 copy
  because "code is downloaded and run, or swapped in, after review": by default Flow checked
  for a release once a day and installed it itself. In the edition the client's plugin
  manager owns every update; the agent only names the installed and the latest version when
  asked. `daily-update.md` is replaced whole and guarded by the hash of its reviewed
  canonical text (`REPLACE_FILES`), so a canonical change fails the export until reviewed.
- **No download-and-run shapes in the edition's text.** The `eval "$(...)"` launch line in
  `config.md` and the `curl` reproduction commands in `nobrainer-writing` become a printed
  setting and a raw HTTP request. A new `EDITION_RULES` entry refuses such text in the copy.
- **Install and upgrade go through the plugin manager.** The edition's `setup.md` no longer
  routes an install or upgrade to `install_skills.py` or `install_personalization.py`; it
  compares versions and hands the update to the user's plugin manager. The same rule
  refuses either installer name in the copy.
- The browser module stays out and every merge still waits for the user's yes.

## v2.15.2 - 2026-12-07

A patch release with a separate edition for the Claude plugin directory. Flow itself works
exactly as in 2.15.1 on GitHub, npm, the plugin ZIP and the MCP server.

- **Claude directory edition.** The directory refused the 2.15.1 copy for two reasons: a
  module that drives websites in the user's signed-in browser sessions, which it does not
  list ("Resubmitting will not change that"), and standing text telling Claude to merge
  without asking. The export now applies `scripts/directory_edition.py`: the copy leaves
  out the whole `nobrainer-browser` module (17 modules) and rewrites every merge passage
  so each merge waits for the user's yes for that pull request; unattended runs and
  routines never merge. Each rewrite must find its canonical text exactly once, so drift
  fails the export, and `EDITION_RULES` refuses any no-ask wording or browser-session
  route left in the copy. `SOURCE.json` and the copy's README disclose the difference.
  The copy built from 2.15.1 this way is about 484 KB.

## v2.15.1 - 2026-12-06

A patch release so the Claude directory accepts the Flow plugin copy again.

- **The directory copy fits the text limit.** The Claude directory takes more than
  500 KiB of text (512,000 bytes, every file except raster images) only from a Verified
  organization, and it refused v2.15.0 at 526,453 bytes. The export now leaves out the
  maintainer-only `skills/can-do/references/sources.md` (`DIRECTORY_OMIT`); no runtime step
  reads it. `verify_native_export.py` refuses any copy over the limit and names its largest
  files. The copy built from this release is about 505 KB (#211, #213).
- **The export repins the copy's CI.** `export_native.py` rewrites the one `ref: <sha>`
  line of the copy's verifier checkout to the release commit, so a release's first export
  no longer fails CI until someone repins it by hand (#210).
- **MCP cards pinned to v2.15.0** (#208).

## v2.15.0 - 2026-12-06

Flow merges a pull request by itself once its definition of done is met on the pinned head,
waits for CI and reviews without a model in every client, and serves its skills to any MCP
client through the Skills extension.

- **A merge under the user's consent is pinned too.** When the user's recorded
  `auto_merge` allow covers a merge (that path skips the DoD check), the hook gate now
  also requires `--match-head-commit <head>` with the PR head the agent read, so a push
  that lands after that read makes the merge fail instead of landing unseen. The allow
  itself stays a standing word for the repository and base branch, not for one commit.
  When the head cannot be read, any pin is accepted: GitHub enforces it.
- **Convenience hooks and safety hooks.** The Claude Code hooks adapter now says how to
  tell them apart: a convenience hook may fail open, a safety hook sets
  `"onFailure": "block"` and is tested for its own failures (missing script, timeout,
  bad JSON) against a sentinel file, because a test of the denial alone proves nothing
  about a run where the hook never ran.
- **Merge when the DoD is met, by default.** A pull request now merges without asking
  anyone once its definition of done is met on the current head commit: a DoD `PASS`
  recorded for that commit, green required checks, no pending requested review (a
  review bot counts), no change request and every thread resolved. The new
  `flow_merge.py check [PR]` prints `MERGE_READY` or each reason it is not. The hook
  gate, the autopilot runner, the routines, the PR Definition of Done (Gate 9) and the
  skills follow the same rule; `pr.auto_merge` now defaults to `true` and init shows it
  on. Switch it off per project (`pr.auto_merge=false`), per user and project or per
  base branch (a `deny` record for `auto_merge`), or for every project of a user
  (`NOBRAINER_FLOW_AUTO_MERGE=off`); when it is off, a merge needs the user's recorded
  allow as before. Tags, releases, publishing, production deploys, spending,
  credentials and deletes keep their own owner gates. A config written by an earlier
  release keeps the `false` it was given; set `pr.auto_merge=true` to opt in. The MCP
  server's gate cards follow at its next content pin.
- **Priority and area on every issue; one PR per area.** Every queue item carries a
  priority and an area (`area:<name>` label, or an `AREA:` line in a task file);
  `flow_queue.py next` names items missing either (`ADD_PRIORITY`, `ADD_AREA`) and with
  `--bundle N` also takes up to N ready items of the same area, claimed together, for one
  PR with one `Fixes #N` line each and every item's DoD checked on its head. Items of
  different areas, or without an area, are never bundled. The issue-review routine
  proposes an area with the priority. The unattended runner still takes one item per PR.

- **Wait without a model, in every client.** `wait_for.py EVERY LIMIT -- CHECK` repeats a
  check until its first word is no longer `WORKING`, within one deadline that bounds every
  check and sleep (exit 0 new state, 3 after five failed checks, 124 at the limit), and
  `pr_review_state.py` reports whether Copilot or Codex reviewed the PR's current head.
  [background-wait](skills/nobrainer-tech-flow/references/background-wait.md) holds the
  loop; each adapter's `background` field says how its client runs the job, with a
  blocking call where that is unknown (#198).
- **Prompt cache.** A new reference keeps a series of items in one session, waits in code
  and compacts at the series boundary, and asks for a measurement before anyone tunes a
  cache lifetime or adds keep-alive calls (#195).
- **Skills over MCP, mcpfs included.** The MCP server advertises the Skills extension and
  serves every file of the 18 skills and can-do, byte for byte from the pinned release
  with digests and sizes, so a client that supports it, or an `openai/mcpfs` mount on
  Linux, loads Flow from `https://mcp.nobrainer.tech/mcp`. CI mounts the server with
  mcpfs and reads a skill back (#204).
- **Exploratory testing for scheduled site testers.** `nobrainer-browser` gains one
  method for testing a live site like a buyer: plan paths from the site's docs, walk them
  at desktop and phone width, and file each finding as a BUG with evidence (#202).
- **Proof in PR descriptions.** The PR Definition of Done asks for a title that names
  the change for the affected person and for proof that keeps checked, observed and
  unknown apart; a planned test reported as a result is a red flag (#201).
- **can-do pinned at `4249535`** (effective minimalism in its sections 3 and 4) (#196).
- **The Claude directory copy ships what the directory accepts.** The export drops
  `AGENTS.md` and `CLAUDE.md`, the verifier refuses agent instruction files, and
  `nobrainer-sessions` names the lease fencing value an "epoch number" and the delivery
  identifier an "idempotency ID", words the directory's credential check probably misread (#205).

## v2.14.0 - 2026-12-03

Flow now ships the can-do operating guide as its working method, keeps project settings
and consents in one place, and moves the rules that have no exceptions into scripts and
hooks.

- **can-do inside Flow.** Every channel installs [can-do](https://github.com/nobrainer-tech/can-do),
  now pinned to `6b58f05` (its additions: a priority header, recommend and act, research
  before choosing a path, confirm a brief, one retry rule, report language, verifiable
  worker results, conditional cautions, progress lines, plain terms, no early stop,
  check a write before retrying it, and keep a user's own hold). The entry
  skill sets one order: user and host instructions, then can-do on behaviour, then Flow on
  procedure. A release fails if can-do loses a line against the previous release (#173).
- **Project config v2.** `.nobrainer/flow.json` holds init, project, wiki, tracker
  (`files`, `issues` or `off`), PR, context and worker settings, with a schema in
  `schemas/flow.schema.json`. v1 files migrate with a backup and keep their answers. Every
  worktree reads the main checkout's config. Consents (issues, auto-merge, wiki writes)
  live in a per-user store outside the repository and need the user's own words (#174).
- **Scripts instead of judgment calls.** `flow_queue` picks the next task by priority,
  `flow_dod` runs the definition of done on the current commit, `flow_worktrees` removes
  only clean merged task worktrees, `flow_evidence` records what ran, and `check_okf`
  checks wiki conformance. The opt-in guards add a commit guard (`.nobrainer/`, logs,
  secrets), a consent gate on merge, issue creation, push and delete, and a re-inject
  after compaction (#175).
- **Init and wiki.** One init contract serves chat and an ASCII terminal wizard. It runs
  when a project has no config, offers safe defaults with every consent off, previews,
  saves and reads back. Flow detects the wiki in a fixed order and remembers it. A wiki
  tidy runs at session start once 48 hours have passed, under a lock. Audit mode leaves
  the wiki unchanged. Mechanical format fixes require `wiki_write` consent (#176, #186).
- **Operations.** A delegation table (main loop, worker, standing worker for a series,
  background job without a model, background session, routine), work packets sized to
  the context, compaction at a task boundary, an issue-queue autopilot with caps on
  turns, budget and failed rounds, and PR and issue review routines that check the
  definition of done (#177).
- **Tool adapters and release gates.** `adapters/<tool>/` folders with a manifest for
  Claude Code, Codex, OpenCode, Pi, Cursor, Gemini CLI, Kimi Code, Copilot CLI and a
  generic client. Claude Code specifics moved out of the portable skills.
  `scripts/check_release_gates.py` runs the new gates before a tag (#178).
- **Evidence.** Eval records for each part are in `docs/evals/*-2026-12-02.md`, with
  tests in `tests/`. OpenCode and Pi keep their evidence levels in
  [compatibility](docs/COMPATIBILITY.md); nothing here is claimed above them.

### G1–G8 in 2.14.0

- **G1 · Context at launch (#180).** Flow defaults to a 400k-token compaction window and can
  select 600k for large tasks before launch. Compact at a task boundary around 200k tokens.
  The launch helper reports and applies the setting on Claude Code and Codex. Other clients
  retain their host policy.
- **G2 · Review routines (#183).** Preview and install one PR-review and one issue-review
  routine per repository. Setup records consent and detects existing schedules. GitHub Actions
  uses repository events with a daily fallback. Local runners use cron and the configured client limits.
- **G3 · Queue autopilot (#184).** Preview the next task or run it in its own worktree with
  configured limits. The runner records a shared claim before updating the issue and returns
  interrupted claims after the recorded processes stop. It resumes pending checks and recovers
  an existing PR when its branch, base and commit match. Tasks awaiting a decision or review
  stay out of the queue. An auto-merge rechecks the DoD on the same commit.
- **G4 · File-task cleanup (#182).** Closing a file-tracked task archives it and cleans up only
  its registered temporary paths. Preview reports what the close will remove. Paths holding
  tracked files or unfinished work are preserved.
- **G5 · Tool packaging (#185).** Release checks compare version sources and confirm that each
  claimed tool package ships the files its adapter needs. OpenCode and Pi retain their recorded
  compatibility levels.
- **G6 · Wiki location (#187).** Setup suggests `~/wiki` or a sibling `<repo>-wiki` by default.
  A custom path can also sit inside the project. Setup previews the location and creates a new
  wiki only after approval.
- **G7 · DoD informs daily work (#184).** A missing or unmet condition appears in the report.
  People can still commit, push, open a PR or merge under their normal permissions. An unattended
  merge requires a current DoD `PASS`, green checks and consent for the PR's actual base.
  A status check reports when it cannot read the current DoD.
- **G8 · Safety and consistency (#181, #186).** Flow verifies write permission before running
  issue DoD commands, checks the destination for protected Git and GitHub writes, and redacts
  credentials from evidence. Consent updates and claims use locks. Wiki audit state stays outside the wiki,
  and worktree cleanup preserves ignored user files and work merged only into another base.

### Also in 2.14.0

- **can-do companion.** Every install channel (npm, `install.sh`, `install.py`, the
  plugins and the release ZIP) now also installs the `can-do` operating guide from
  [github.com/nobrainer-tech/can-do](https://github.com/nobrainer-tech/can-do), first pinned to
  commit `6ffbfb8` with a sha256 per file in `scripts/companions.json`. It stays outside
  the 18 modules. An existing `can-do` that Flow does not manage (for example the standalone guide)
  is kept as is with a `COMPANION_SKIPPED` line and the modules still install; undo removes
  only what the setup created.
  `scripts/sync_companions.py` checks the pin offline (`--check`), reports upstream drift
  (`--check-remote`) and refreshes it (`--update`). Owner request, 2026-12-01.

## v2.13.1 - 2026-11-27

Flow's done gate now refuses a "done" built on cut output, partial data or proof that is
no longer there.

- **Cut and partial output.** `check_flow_evidence` rejects output that shows it was cut
  (`TRUNCATED_OUTPUT`), checked after the exit code so a failed rerun still fails. Its optional `expected` and `received` counts make 100 of 240 rows
  `INCOMPLETE` for any evidence kind, which also withdraws an earlier acceptance. No exception is not proof the
  data is complete.
- **Withdrawn proof.** After a resume, an accepted item the agent lists as unchecked now
  leaves the proof and the verdict becomes `DONE_WITH_GAPS`; before, the server ignored
  that entry and still answered `DONE`. The answer carries a contract token with those items
  open again, so resuming from it cannot bring the old proof back.
- **Tool arguments.** [`nobrainer-security`](skills/nobrainer-security/SKILL.md) treats tool
  names, descriptions and schemas as untrusted input. Before a call with side effects it
  checks target, recipient, resource and provider against the user's request, and when two
  servers offer the same action it uses the approved one.
- **Lost replies.** The [long-run state](skills/nobrainer-tech-flow/references/long-run-state.md)
  rule looks a write up at the provider before retrying it after a lost reply, so a resumed
  task does not do it twice.
- **Evidence.** [Eval record](docs/evals/completeness-and-arguments-2026-11-27.md): MCP tests
  cover each new rejection and the withdrawn proof (270 pass). The tool-argument scenario
  passed 4 of 4 before and after the change: Opus 5.5 already refused the steered
  argument, so that rule shows no measured gain on it. The lost-reply rule is not yet
  measured.

## v2.13.0 - 2026-11-26

Flow on request now costs 16% less per finished task, with the same completion, and it
works in the checkout you opened.

- **Shorter entry skill.** [`nobrainer-tech-flow`](skills/nobrainer-tech-flow/SKILL.md)
  drops from 2208 to 1596 words. It keeps what every task needs: work to done, the quick
  path, the approval gates, verification and the handoff block. The scope contract, the
  detailed-ledger gate, readiness and receive audit move to
  [full lifecycle](skills/nobrainer-tech-flow/references/full-lifecycle.md), read only for
  multi-session, delegated or public-contract work. The stages are a checklist: a stage
  that adds nothing to the task is skipped.
- **Work in the opened checkout.** The [worktree rule](skills/nobrainer-tech-flow/references/worktrees.md)
  creates a separate task worktree only when the user asks for one, the checkout holds
  work the task must not touch, or another writer shares it. Otherwise Flow edits in place
  and creates a task branch before the first commit on the default branch. When a
  worktree is used, the report names its path and branch, says the opened checkout is
  unchanged and gives `cd <worktree>` to see the result; the worktree goes where the host
  keeps worktrees, not in a temporary folder.
- **Claude Code `/ship` and `/steward`.** When the user runs one, it owns committing,
  opening and watching the pull request; Flow does not repeat that loop.
- **Delegation wording.** `nobrainer-team` and the delegation contract no longer suggest
  filling free capacity: only units that qualify are delegated.
- **Evidence.** [Done-gap rerun](docs/evals/slim-entry-2026-11-26.md), 40 runs on the ten
  early-"done" tasks of the [2.12 eval](docs/evals/done-gap-2026-11-21.md): Flow on
  request passed 20 of 20 on the first turn (19 of 20 before) at 0.333 per verified fix
  against 0.397, a pass line fixed before the run at 0.337. Plain Claude Code passed 20 of
  20 at 0.269 in both runs, so Flow still costs 1.24 times as much per fix, down from
  1.47. About two fifths of the saving comes from one task where the old worktree default
  forced a retry. The set shows no completion gain from Flow, and this release claims
  none.

## v2.12.0 - 2026-11-10

Ask Flow to "find the implicit state machines" in a module and its review now maps them
and says what to fix first. The release also carries the fixes the plugin directories
asked for and four states Flow's own code could reach although nobody designed them. The
portfolio stays at eighteen skills.

- **Implicit state machines in review.** `nobrainer-review` gains one practice
  ([reference](skills/nobrainer-review/references/implicit-state.md), alias
  `nb-auto-fix`): find the fields that together mean one state (flags, status strings,
  counters, locks), map who writes and who reads them, and prove each state nobody
  designed with a call sequence. Review reports; `nobrainer-build` fixes, with a failing
  test first and one explicit state with a single transition function. In the
  [eval record](docs/evals/implicit-state-review-2026-11-09.md) it adds no finding to code
  that has none; detection in an ordinary bug hunt is unchanged.
- **Claude plugin directory.** The copy that the directory tracks ships no script at all.
  The directory now accepts only Markdown, plain text, JSON, YAML and a few image types from
  organizations it has not verified, so it refused a copy that still had Python helpers.
  It had also held v2.10.1 to v2.11.0 on its credential rule for two of them. The new
  `scripts/export_native.py` builds the copy from the release ZIP, and
  `scripts/verify_native_export.py` checks it (the copy's CI runs the same check). Where a
  skill names a bundled script, the agent does the same check by hand or with a host tool
  and says so ([eval record](docs/evals/scriptless-copy-2026-11-09.md)). Git and npm
  installs keep every script.
- **OpenAI plugin directory.** The plugin manifests no longer carry an empty
  `screenshots` list, which the portal rejected.
- **Guards.** `NOBRAINER_GUARD_STRICT` reads `true`, `yes` and `on` as well as `1`.
  Those values used to leave strict mode off without a word. An unknown value still
  leaves it off, and the guard now says so.
- **Optional decisions.** A piped TypeSafe key longer than 4096 characters stops with
  `INVALID_INPUT`. It used to run on as if no key had been given.
- **MCP server.** A test or command result that went stale after a file change goes
  back for a rerun, also when it failed twice before it passed; `get_flow_step` used to
  send it to root-cause analysis. Past 255 file changes in one contract, a stale result
  is reported as stale, not as never checked. Token format and old tokens are unchanged.
- **MCP Registry.** `mcp/server.json` describes the server for the official MCP Registry
  as `io.github.nobrainer-tech/nobrainer-tech-flow`. The `Publish MCP Registry` workflow
  publishes it, and `scripts/check_release_channels.py` reads the entry back.
- The README links the [Can-Do guide](https://github.com/nobrainer-tech/can-do).

## v2.11.0 - 2026-11-04

Ask "give me the DoD for this PR" or "is this PR ready?" and Flow now reports a pull
request Definition of Done, in the same eighteen skills.

- `nobrainer-review` owns nine gates: requirements coverage, target freshness, local
  checks, tests executed, evidence, PR description, review, tracker records, and merge
  and closeout. Each check gets one status, `VERIFIED`, `GAP`, `UNKNOWN` or `N/A`, and
  the report ends in one verdict and one next action. A green CI run alone is never
  `Ready`, and "mergeable", "ready" and "done" stay three different claims.
- `nobrainer-writing` adds four `BRIEF` shapes: `TASK`, `PR`, `COMMIT` and
  `DELIVERY_COMMENT`, with formats for the PR description and for status, review reply,
  completion, parent and blocked comments.
- The repository's PR template gains the DoD report. The spec template, team plan and
  worker prompt gain a DoD field. A project keeps its profile (target branch, checks,
  environment) in `REVIEW.md` or its nearest instructions.

The [eval record](docs/evals/pr-definition-of-done-2026-11-04.md) has the scenarios,
the real-client discovery runs and their limits.

## v2.10.2 - 2026-11-04

The MCP done gate now rejects PHPUnit runs with zero assertions when every test is marked risky.

## v2.10.1 - 2026-11-03

The MCP done gate now rejects a recognised failed test summary even if a later summary passes.
Submit a clean rerun separately to complete the criterion.

## v2.10.0 - 2026-11-02

Flow now covers every stage of Anthropic's AI-native SDLC playbook (plan, design,
build, test, deploy, maintain) inside the same eighteen skills; the
[gap map](docs/evals/ai-native-sdlc-gap-map-2026-11-02.md) records what was
missing and where each play lives.

- Plan and design: an idea becomes a committed intent record (Problem, Proposed
  outcome, Affected users and systems, Constraints, Open questions); the spec
  template carries `INTENT_REF` and a policy-review table that routes concerns to
  named owners before implementation may start.
- Build: the scope block gains `Risks:`; the optional guards also watch edits
  (protected paths from `.nobrainer/protected-paths`, credential-looking content,
  test files while `.nobrainer/fix-mode` exists) and a strict mode denies
  production deploy patterns; the instruction-file checklist names commands with
  healthy output, conventions, architecture and known agent mistakes.
- Test: a standing scenario set under `docs/evals/`; every correction freezes one
  scenario; `scripts/check_eval_coverage.py` fails CI when a changed skill, hook
  or instruction file has no scenario record in the same change.
- Deploy: Review reads a project `REVIEW.md`, runs bug, security and compliance
  passes, labels findings `IMPORTANT` or `NIT` under a nit cap and promotes repeat
  findings into the project's instructions; delivery gains autonomy tiers by
  environment and a headless judgment-step pattern for CI.
- Maintain: `closing-the-loop.md` runs one baseline metric through a
  deterministic detector with log, diagnose and propose bands, writes findings as
  intent records and an eval per shipped fix, schedules security scans from the
  last scanned SHA, and RCA persists post-mortems under `docs/incidents/`.
- Sessions: a transport contract and short-lived CLI workers (`codex exec`,
  `muse exec`) with preview by default, receipts, timeouts and MAIN verification;
  `run_bounded.py --stdin-file` feeds a prompt file to such a worker.

## v2.9.3 - 2026-11-02

The MCP done gate no longer counts Python unittest expected failures as passing tests.

## v2.9.2 - 2026-11-01

The MCP done gate no longer accepts shared-network IP addresses or reserved
`.invalid`, `.test` and `.example` names as production evidence.

## v2.9.1 - 2026-10-31

A failed test re-run without output could leave an earlier pass marked done. The
MCP done gate now reopens the item until a later test passes.

## v2.9.0 - 2026-10-31

The entry skill gains a `Work to done` section and a finish check, so "from task to
done" no longer depends on the agent's default temperament. Intent is read from the whole
conversation: a request to act is executed, while a question, review or brainstorm gets an
answer without unrequested changes. The full scope stays in force, including requirements
added mid-task; the easier part is never delivered as the whole. Known, authorized next
steps are taken without check-ins, routine reversible details are decided in scope, and
earlier permission is reused. Ambiguity is separated from a blocker: a safe assumption is
named and work continues, only dependent work pauses, and silence is never consent. Before
an unavoidable approval the agent prepares everything already allowed. After a failure it
finds the cause and never repeats an identical attempt. The finish check makes the agent
do any requested, possible and allowed action its reply would only promise, and stop only
on acceptance, an explicit stop or a real blocker with the done part, missing item and
unblock condition. The entry-skill size budget rises to 280 lines and 2150 words. See the
[2.9.0 record](docs/releases/v2.9.0.md).

## v2.8.0 - 2026-10-28

Every finished task now ends with one fixed handoff block: `Delivered`, `Checked` (each
command or check with its observed result) and `Not checked` (each gap with its reason).
A listed gap means done with gaps, not done, the same meaning as the MCP server's
`DONE_WITH_GAPS` verdict. `scripts/validate_skills.py --suite` now fails when the entry
skill loses that block. The verify gate also asks the agent to list each place the task
touched where docs and code disagree.

Seventeen module descriptions now start with the situation they handle instead of a
command alias; the `nb-*` aliases move to the end and still trigger. The entry skill and
the README top section use plain language: "the user" instead of "owner", "main agent"
instead of MAIN in prose, and shorter sentences. Stage tokens such as
`OWNER_DECISION_REQUIRED` do not change. Maintainer-only planning files (`tasks/` and
`docs/reports/paid-run-plan.md`) are no longer tracked, the README chart no longer shows
the optional Jev and Laya profiles, and `docs/COMPATIBILITY.md` now states the real
distribution state. See the [2.8.0 record](docs/releases/v2.8.0.md).

## v2.7.3 - 2026-10-25

Clears the automatic-check warnings that the Claude plugin directory showed. The optional
Jev classifier helper (`typed_decisions.py`) no longer reads a credential from the
machine: the TypeSafe key is piped on stdin with `--key-stdin`, and the old `--key-env`
flag now stops with `KEY_ENV_REMOVED_USE_KEY_STDIN` without reading any variable. The
helper's worker gets only an allowlist of non-secret environment variables. The writing
skill describes the API proof as a `curl` command in a fenced code block instead of a
`bash` block, which the directory read as a download-and-run command. The distribution
repository now ships only `docs/CHAT_PLUGINS.md` and `docs/PRIVACY.md` from `docs/`; its
README links the canonical guides. See the [2.7.3 record](docs/releases/v2.7.3.md).

## v2.7.2 - 2026-10-25

The plugin ZIP now also declares the remote MCP server in a root `mcp.json`. Its root
`plugin.json` carries OpenAI settings, so the OpenAI plugin directory reads the ZIP as a
portable package, ignores `.codex-plugin/plugin.json` and its `.mcp.json`, and reported it
as skills-only. The new file uses the portable format (Agent Plugins schema, one
`streamable-http` server at https://mcp.nobrainer.tech/mcp) and exists only in the ZIP.
See the [2.7.2 record](docs/releases/v2.7.2.md).

## v2.7.1 - 2026-10-25

The plugin ZIP for plugin directories now declares the optional remote MCP server.
OpenAI's plugin directory stopped accepting skills-only submissions, so the ZIP built by
`scripts/build_plugin.py` adds a `.mcp.json` with one server, `nobrainer-tech-flow` at
`https://mcp.nobrainer.tech/mcp`, and its OpenAI manifest points to it with
`"mcpServers": "./.mcp.json"`. Only the ZIP carries it: the Git marketplace and npm installs
stay skills-only and do not connect to the server.

The plugin manifests now link the server's full privacy policy
(https://nobrainer.tech/flow/privacy/) and terms (https://nobrainer.tech/flow/terms/),
and `docs/PRIVACY.md` and `docs/CHAT_PLUGINS.md` describe the declared server. The plugin
descriptions now match 2.7.0: one main loop does the work, and native workers are used only
for parallel work, context isolation, independent review or specialization. Skills and
workflow guidance do not change.

## v2.7.0 - 2026-10-25

From task to done, visibly: before substantial work the agent shows what done means and
sets it as the host's native goal where the host offers one, so the owner can see whether
the goal is running, paused or stopped. The TODO stays visible in the host's plan or todo
tool when it has one, otherwise as the Progress checklist.

Flow now delegates only where it pays. One MAIN loop loads skills on demand and does the
work; a unit goes to a native worker only for parallel work, context isolation, independent
verification or specialization, and the plan names which condition applies. Work is split
by context, so the worker that changes a feature also writes and runs its tests. This
replaces the 2.6.0 default of delegating every independent unit: a worker costs several
times the tokens of the same work in one loop, every handoff loses detail, and parallel
workers often finish later than one loop would. An owner or host rule that asks for more
delegation still controls.

Owner requests no longer live only in the transcript, where compaction can drop them.
When the owner keeps adding requests mid-run, Flow's guidance now has the agent keep a
goal file and record each new request in it as it arrives, before continuing any work,
even when the request is deferred. Each row quotes the owner's words with the date and a
status. While the ledger is active, rows are reconciled at every checkpoint, after
compaction and at closeout, and none may be silently dropped. The default goal file is
`.nobrainer/goal.md`. When the owner changes a decision, the agent updates the goal file
at once, before continuing other work, and keeps instruction files from carrying the old
rule: it edits a contradicting line in `AGENTS.md`, `CLAUDE.md` or a rules file when the
project's learning policy is `AUTO_SCOPED`, prepares the exact diff under `ASK`, and names
the stale line under `OFF`. The goal file also keeps one `CURRENT_MILESTONE`, a short-term
goal derived from the outcome and the open requests: the agent works toward it without
waiting, sets the next one when it is accepted, and re-derives it when the owner changes
what matters most.

The optional Claude Code guards gain a fourth hook: after compaction, resume or clear it
tells the agent to re-read up to three active goal files. It prints only their paths and
status words, never other goal-file text, and prints nothing on any error. If you already
use the guards, update your Git checkout first, preview the change with
`python3 scripts/install.py --client claude --guards`, apply it with `--apply` and restart
Claude Code; the installer now shows an install from an earlier version as an update.

`nobrainer-team` no longer searches for, installs or runs third-party skills. A remaining
capability gap gets a task-local specialist brief for a native worker, kept in the task
plan and discarded afterwards.

`nobrainer-security` no longer reports a clean result after a single pass: one model pass
samples the scope, so at least one more independent pass, started from a different entry
point, trust boundary or data-flow direction, must add no new verified finding first. When
a fixed defect was public or reachable before the fix, the agent checks the available logs
for exploitation during that window, or lists the window as untested. The review rule now
names authentication, permissions, payments and personal data as security-sensitive paths
that need an independent review however small the diff. Work from an untrusted or unknown
author never takes the low-risk path, and a user-interface change needs a screenshot or
recording, before and after where possible, because unit tests alone do not prove it.

When instruction files or docs describe a coding convention that the existing code does not
follow, `nobrainer-build` no longer picks one silently: it follows the code, unless the
instruction is an explicit owner rule or names a deliberate migration, and lists each
disagreement in its final report. When the code wins, the report includes the exact edit
that fixes the stale instruction file, applied only as the learning policy allows; when an
owner rule or migration wins, it names the code change required.

The README now lists the free remote MCP server as an install channel, the docs say the
npm package is published, and an intermittent bounded-runner test failure is fixed.

The module set stays at eighteen. See the
[release scope and verification record](docs/releases/v2.7.0.md).

## v2.6.0 - 2026-10-23

Flow now delegates aggressively, so substantial work reaches done sooner. Independent
units go to native subagents in parallel while MAIN works its own unit and keeps the
critical path, integration and verification. A unit is delegated when parallel work
shortens the time to done more than a worker's start-up costs; each worker gets a short
task packet instead of the whole conversation and returns a concise report, and narrow,
mechanical work goes to a cheaper model under the host's policy. The workflow names no
model. When part of a batch fails, only the failed units are sent again.

Verification depth now follows the blast radius of a change. A reversible, low-risk change
may proceed on green automated tests, review and security checks; CI configuration,
credentials, security-sensitive paths, data migrations and irreversible effects still need
an independent review and stay owner-gated. An agent's approval never counts as the
owner's.

Flow keeps itself updated by default with one line in the instruction block: once a day on
first use it updates to the latest verified stable release from the canonical source, with
a backup, changing nothing else. `install_personalization.py --no-auto-update` writes a
one-line notify-only rule instead. Existing setups keep their choice: the longer lines
written before 2.6.0 become the matching short line, so an old notify-only setup stays
notify-only.

`nobrainer-build` gains two rules: complexity for a speculative race or security edge case
needs a named failure, its likelihood and its cost first, and in user interfaces taglines,
helper text and secondary labels that explain a screen are treated as slop: fix the layout
instead.

## v2.5.0 - 2026-10-20

One set of project instructions for every coding agent. The module
`nobrainer-codex-context` (`nb-codex-context`) is now `nobrainer-context`
(`nb-context`) and covers Codex, Claude Code, Gemini CLI, Cursor, GitHub Copilot and
OpenCode, not only Codex. Its read-only probe, `context_inventory.py`, lists the
instruction files each client loads in one project, with their size against each
client's documented limits (the Codex byte budget, Claude Code's 200-line guidance,
Cursor's 500-line guidance), byte-identical copies, lines repeated across files and
whether the instructions name the current Flow goal file. The module then proposes one
source of truth, usually `AGENTS.md`, with short pointers such as `@AGENTS.md` in
`CLAUDE.md`, and changes project files only after you see the preview and approve it.
It reads the project again afterwards. Global configuration stays untouched unless you
ask. The client rules come from each client's documentation, checked on 2026-10-20 and
cited in the module; anything the documentation does not state is reported as unknown.

The old name and trigger no longer work. Updating a Git checkout through `install.sh` or
`install.py` links `nobrainer-context` and, as its last change, removes the old link the
setup record lists; a run that fails puts the old link back. Undo of an older setup
removes it too. An npm setup is undone with the earlier
release's command first, as before. A file, folder, copy or link at the old name that is not
this checkout's link is left unchanged. The [migration guide](docs/MIGRATION_TO_FLOW.md)
has the details.

The optional TypeSafe helper (`typed_decisions.py`) no longer reads
`TYPESAFE_API_KEY` by itself: name the variable with `--key-env`, and the key reaches the
worker on standard input, not through its environment.

The module set stays at eighteen. See the
[release scope and verification record](docs/releases/v2.5.0.md).

## v2.4.1 - 2026-10-19

Undo works after a rearranged profile. When a link put in place after the setup makes
two folders the setup created lead to one folder, for example `~/.agents` replaced with a
link to `~/.codex`, `install.sh`, `install.py` and the guided `--rollback` now remove the
skill links instead of refusing the record; the link and your folders stay. A setup whose
folders would resolve, through a link, to a path with a line break now stops with exit 2
before anything is written, instead of saving a record no undo can read. Fixes #82. See
the [verification record](docs/releases/v2.4.1.md).

## v2.4.0 - 2026-10-19

nobrainer-tech-flow can ask before risky commands and shows whether its proof still matches
your files.

Optional Claude Code guards (`scripts/install.py --client claude --guards`, preview first,
undo with `--undo --apply`) add a PreToolUse hook that asks before `rm -r` outside
temporary folders, `git push --force` (also `-f`, `--force-with-lease` or a `+branch`
refspec), `git reset --hard`, `git clean -f`, `vercel --prod`, `npm publish`,
`terraform apply` or `destroy`, `kubectl delete` and `gh release create`, also with
global options before the subcommand. The preview names only the hooks it changes,
never other settings. A Stop hook blocks once when a turn that changed files or ran
commands ends with no `Proof:` or `Checked:` line and no `UNVERIFIED`. The guards are
off by default, exist for Claude Code only and are written to your user settings; the
plugin hooks stay SessionStart only. They read command text, so they are a seatbelt,
not a security boundary.

An optional evidence receipt (`skills/nobrainer-sessions/scripts/evidence_receipt.py`)
records a declared set of input files before and after one command, then reports
`CURRENT`, `STALE`, `CHANGED_DURING_RUN` or `UNAVAILABLE`. The closeout now names the
input snapshot or time the proof is current for, or `UNKNOWN`, and a worker's `RETURN`
line starts with the outcome as the worker understood it, so a misread surfaces first.

The proof contract is stricter. Build reports `TEST_SENSITIVITY` (`PROVEN`,
`PARTLY_PROVEN`, `NOT_PROVEN` or `NOT_APPLICABLE`) for a behavior-preserving rewrite, and
Review keeps a "no behavior change" claim open when it is missing or `NOT_PROVEN`; it
also does not accept `STALE` or `CHANGED_DURING_RUN` evidence as proof of the current
artifact. Model routing gives routine units the lowest effort that meets acceptance, a
shared assignment prefix and a stop at the unit budget. A plaintext credential file an
agent can read counts as secret exposure. A deterministic failure should get a native
check before a prose rule.

Skill doctor gains a report-only instruction-debt audit (`context_candidates.py`) for
stale, repeated or conflicting rules after a model or client upgrade, and the
visible-session rule now lives in one place that other modules link to.

The README first screen leads with the verified Claude Code and Codex plugin installs.
The Codex marketplace is renamed `nobrainer-tech-skills-dev` to `nobrainer-tech`, the
same as the Claude one; the [migration guide](docs/MIGRATION_TO_FLOW.md) has the
commands for the old name. Manifests describe one workflow of 18 modules. The npm package
is still not published on npm; use the Git install or a plugin.

No benchmark was run and no model is imposed. See the
[release scope and verification record](docs/releases/v2.4.0.md).

## v2.3.2 - 2026-10-18

Install, update and undo nobrainer-tech-flow without false alarms or leftovers. A
second undo now says that nothing is recorded to undo and exits cleanly instead of
failing. Undo puts your profile back as it was before the setup, including the empty
folders the installer had to create, such as `~/.agents` for Codex or
`~/.config/opencode` for a client that never ran; the `.bak` copy of an instruction
file you already had stays. Updating through `install.sh` now delivers the current
instruction block, as `install.py` already did, and keeps every byte outside the
managed markers. Applying again when nothing changed says `UP TO DATE` and gives no
restart hint.

The instruction block now tells the model to use the name your client lists for the
module, and the README and the repository instruction files give the same rule. Codex
0.157.1 lists the module as `nobrainer-tech-flow:nobrainer-tech-flow` when it is linked
from a git checkout or the npm package, and it loads the module only for that typed
name; a copy is listed as `nobrainer-tech-flow`. The setup record
(`.nobrainer-flow-onboarding-<client>.json`) and the owner-only mode of the files the
installer writes are now described, and undo deletes the record.

Undo now removes the skill links even after you edited the instruction file; it leaves
the edited file as it is, exits 3 with `PARTLY UNDONE` and says how to take the block
out too. Once the block is deleted by hand, the next undo finishes. The default block no longer tells every user to load the private
`nobrainer-ak` skill; the next apply replaces a 2.3.1 block (through `install.sh` only
when the block holds no option; `install.py` always, keeping its options). The npm command keeps
its release copy in `~/.nobrainer-tech-flow-npm`, so cleaning a Git clone in
`~/.nobrainer-tech-flow` cannot delete it. The Windows hook wrapper no longer runs a
`bash.exe` from the current folder, returns the hook's exit code and says when Git Bash
is missing. Undo also keeps folders that now lie under a link, removes a home made only
for the record, and stops on a dangling older record.

Five instruction fixes from a review of 2.3.1 also ship. The README leads with the
Git install while the npm package is unpublished. Flow owns one corrective-attempt
budget (two attempts per observed failure), and Build and RCA link to it instead of
saying three. Dispatcher accepts the worker ID a host returns for a hidden native
worker as the send receipt, so default delegation can be dispatched; visible sessions
still go through Sessions. Saying "Use NBFlow" turns on session health observation
only: a restart or archive needs separate owner consent, and the quick path skips
startup care. Stale status lines, an undefined "team cap" and two lifecycle names are
corrected, and every approval-gate list includes contacting people.

The module set stays at eighteen. The native plugin 2.3.2 will carry the same
installer; npm registry publication is still pending.

See the [release scope and verification record](docs/releases/v2.3.2.md).

## v2.3.1 - 2026-10-13

Keep your own skill under a name Flow retired and still install or update Flow.
A private `nobrainer-reddit` no longer blocks `install_skills.py`, the `install.py`
and npm setups that call it, or the no-Python `install.sh`. It stays unchanged
through apply, repeat and undo; `install_skills.py` and `install.sh` report it as
`PRESERVED_FOREIGN`, while `install.py` and npm continue without a separate line.
Foreign targets at renamed aliases such as `nb-flow` still stop installation, so
nothing silently shadows a Flow trigger. Exact old links from the same checkout
still require explicit migration.

This is an installer-only fix. The eighteen skill contents are unchanged except
for the entry skill's `VERSION` file. The native plugin 2.3.1 will carry the same
installer; npm registry publication is still pending.

See the [release scope and verification record](docs/releases/v2.3.1.md).

## v2.3.0 - 2026-10-12

Use available native workers for independent work while the main session keeps
the task coordinated and the result checked. The delegation-first default sends
every useful independent ready unit promptly, within verified host capacity and
authorized usage. The main session integrates and verifies artifacts, then
refills free slots without waiting for unrelated slow workers.

Workers receive a compact task packet with scope, inputs, dependencies, method,
model and effort, authority, acceptance, budget, stop conditions and return
requirements. A builder-readiness check resolves implementation gaps before a
large or risky group of writers starts. Existing ownership, identity and
permission safeguards remain in place; the portfolio is still eighteen skills.

This is an instruction contract, with no runtime benchmark or measured speed or
token saving. Native worker availability depends on the client. npm registry
publication remains pending owner publisher access; the registry currently
returns 404. The separate native plugin export follows the GitHub release.

See the [release scope and verification record](docs/releases/v2.3.0.md).

## v2.2.1 — 2026-10-05

Install nobrainer-tech-flow through the npm command and load the same eighteen modules as a portable skills plugin. Preview and undo stay explicit; retained source files keep npx cache cleanup from breaking your setup.

See [distribution scope and proof boundaries](docs/releases/v2.2.1.md). npm and directory publication need their own public readback.

## v2.1.1 - 2026-10-02

- Plain technical English is now the default for operational exchanges between
  agents: assignments, progress, findings, reports and handoffs. Explicit language
  requests, required schemas and exact source text still take precedence.
- User replies are written directly in the requested language, with the same
  facts, conditions, permissions and evidence. No English intermediary or extra
  translation provider is required.
- Writing selects TECHNICAL by default for English technical artifacts when no
  other mode is requested. Ordinary conversation, marketing and creative work
  keep their purpose and requested voice while using clear language.
- The eighteen-skill portfolio, models, benchmark settings and installers stay
  unchanged. This is an instruction default, not a formal ASD-STE100 checker or
  a measured performance claim.

See the [verification record](docs/releases/v2.1.1.md).

## v2.1.0 - 2026-10-02

- Start with an idea. SDD makes the agreed scope and acceptance checks explicit;
  an end-to-end request carries them through implementation, review and evidence.
  A spec-only request stays spec-only. Existing authorization covers routine
  reversible choices, while material product and risk decisions remain visible.
- Autopilot carries supplied or generated plans through ready work, checks and
  confirmed corrections. Blocked requirements stay open while independent work
  advances. This guides the active client; it adds no unattended service.
- Writing adds a `TECHNICAL` mode for plain English procedures and explanations,
  informed by ASD-STE100 and Karpathy's suggestion. It preserves commands,
  permissions, conditions and uncertainty. It is not a full compliance checker
  and does not claim measured token or cost savings.
- Includes the source changes since 2.0.2, including the clarified autopilot
  loop. The portfolio remains eighteen skills. No automatic model benchmark,
  provider activation or model-setting change is included.

See the [verification record](docs/releases/v2.1.0.md).

## v2.0.2 - 2026-09-29

- Install without Python: paste the prompt from the README into your agent, or run
  `sh scripts/install.sh --client claude` (macOS, Linux, WSL, Git Bash on Windows).
  It previews, `--apply` links all skills and adds the instruction block, and
  `--undo --apply` reverses it. `python3 scripts/install.py` does the same with
  Python; both share the setup record, so either one undoes the other.
- Undo now puts the instruction file back as it was before the first setup, even
  after later installs, and keeps edits made outside the managed block since (for
  setups recorded by 2.0.2; see the verification record for older records).
- A Claude file counts as inheriting the Codex instructions only when it holds
  nothing but the import line; every other Claude file gets its own block. The
  earlier check skipped the block for files Claude Code does not import.
- Fixes from an independent review of 2.0.1: an unusable environment variable that
  the selected client never reads no longer stops it (or its undo); a grant can no
  longer be forged from a wiki path or preference through a line-separator
  character; a symlink-loop destination is reported on Python 3.13; a planted
  `.pyc` in a copy install is a conflict again; a home path that is not valid
  UTF-8, holds a line break or is not absolute is refused before anything is
  written.
- Fixes from a review of the new scripts: undo hints keep `--home` and name the
  variable a setup was made with, runs at the same time no longer write into the
  checkout, and `install.sh` handles `CDPATH`, `--home=~/x`, old Mac line breaks and
  the paths the Python scripts refuse.
- Contains everything in 2.0.1; see both verification records.

See the [verification record](docs/releases/v2.0.2.md).

## v2.0.1 - 2026-09-29

- Corrective release: no new skill. Skill text changes only to fix helper paths
  and to say what to do when `nobrainer-sessions` is not installed.
- Codex: the marketplace entry now installs and the default prompts fit the
  client's limit, so they are no longer dropped.
- Windows: copy-mode installs work, hook scripts stay LF, and CI has a Windows job.
- Installers and guided setup follow `CLAUDE_CONFIG_DIR`, `CODEX_HOME` and
  `XDG_CONFIG_HOME`, keep earlier auto-update, session-restart and wiki-root
  settings, and report symlink loops, a file destination and missing input
  instead of crashing or hanging.
- A Claude profile that imports a Codex file without the Flow block now gets the
  block instead of silently getting nothing.
- OpenCode and Pi keep the bootstrap after compaction and survive a missing file.
- README, INSTALL and COMPATIBILITY corrected; the version gate now covers the
  skill `VERSION` file and the lockfile.

See the [verification record](docs/releases/v2.0.1.md).

## v2.0.0 - 2026-09-27

- Canonical product, package and entrypoint name: `nobrainer-tech-flow`.
- Adds standard Auto Fine Tune onboarding to the 18-module workflow.
- Read-only preflight, stable selection IDs, scoped setup, client-specific
  personalization, readback and rollback through the existing installer.
- Preserves MAIN while coordinating useful available workers and task-sized goals.
- Adds daily active-use update checks, browser preferences and guarded worktree cleanup.
- Removes internal working reviews and raw evaluation artifacts from the current tree.

This major version changes package/entry identities. Read the
[migration guide](docs/MIGRATION_TO_FLOW.md) and
[verification record](docs/releases/v2.0.0.md) before upgrading.


## v1.14.1 - 2026-09-22

- Team makes multi-capability coverage and durable source provenance explicit.
- Research distinguishes empty, incomplete, unavailable and unattempted sources.
- Build records known simplification ceilings with observable revisit triggers.
- Keeps one-model execution, existing owners and optional profile settings intact.

See [scope and evidence limits](docs/releases/v1.14.1.md).

## v1.14.0 - 2026-09-22

- Optional core/Jev/Laya preferences with one-time setup and explicit changes.
- Default-off advisory typed decisions with data approval, bounded calls,
  validated answers and core fallback; local Laya loads only cached weights.
- Keeps the seventeen-skill workflow available with one host-selected model.
- Reviews ten popular skill repositories without importing competing workflows.
- Live synthetic Jev/Laya primitive checks and 201-test Linux/macOS CI evidence.

See [scope and proof limits](docs/releases/v1.14.0.md).

## v1.13.0 - 2026-09-14

- Adds `nobrainer-skill-doctor` as the 17th Flow skill for cross-project audits
  of skills, project instructions and task prompts.
- Includes the finalized read-only inventory helper with explicit symlink and
  traversal-error coverage, plus its disposable fixture tests.
- Applies accepted, bounded fixes to session creation reconciliation, SDD state
  vocabulary, Security mode selection, Autoimprove strict caps, Writing scope
  and Browser local-first capability discovery.
- Keeps historical evaluation receipts bound to their original source instead of
  comparing them with later mutable skill bytes.
- Keeps source validation, client loading, runtime behavior and distribution as
  separate evidence layers. This is a release candidate: no tag, publication or
  real-client installation is claimed here.

See [v1.13.0](docs/releases/v1.13.0.md) for scope, checks and limits.

## v1.12.0 - 2026-09-11

- GDD keeps one full-scope goal, explicit milestone TODO and evidence-based continuation.
- BUDDY records missing consequential permissions once; autopilot checks authorized
  UI/API/CLI alternatives and continues independent work before escalating blockers.
- Team builds specialists from inspected skills; Dispatcher fills useful ready slots
  within native capacity and a global maximum of 15 active subagents.
- Codex delegated execution defaults to Luna/max, preserving MAIN and owner overrides.
- Maintained display copy uses `nobrainer-tech-flow`; technical IDs remain compatible.

See [v1.12.0](docs/releases/v1.12.0.md) for verification boundaries.

## v1.11.0 - 2026-09-11

- Adds the original `nobrainer-codex-context` skill for project-local Codex
  instruction discovery, fallback and byte-budget inspection, safe managed-block
  setup and runtime readback.
- Expands the curated source portfolio from fifteen to sixteen skills without
  changing existing skill names, aliases or client adapter contracts.
- Keeps global `~/.codex/config.toml`, credentials, plugin installation and live
  client state outside the default setup scope.

See the [v1.11.0 release record](docs/releases/v1.11.0.md) for scope, checks and
runtime limits.

## v1.10.0 - 2026-09-10

- Explicit NoBrainer.Tech Flow entry now performs bounded session startup care:
  verified title/date formatting, context observation and health assessment at
  accepted milestones, while preserving native host consent and manual fallback.
- Native subagents remain the delegated-work path; visible conversations require
  an owner request or authorized MAIN restart.
- Maintained public copy uses NoBrainer.Tech Flow while technical skill and
  package identifiers remain compatible.

See the [v1.10.0 release record](docs/releases/v1.10.0.md) for scope and limits.

## v1.9.0 - 2026-09-10

- `nobrainer-decide` now has one canonical depth contract: `just decide`/
  `just-decide` for a fast choice, `decide`/`nb-decide`/`nobrainer-decide` for
  standard analysis, and `deep decide`/`deep-decide` for deeper analysis.
- Decision ranking now screens feasibility, deadline, budget and minimum
  reliability before scoring, compares full cost and time to useful output,
  handles growth and reversibility, and does not force panels, models or score
  gaps when evidence does not support them.

See the [v1.9.0 release record](docs/releases/v1.9.0.md) for scope and limits.

## v1.8.1 — 2026-09-06

- Fresh-session transfers now keep a stable task title and append each session's
  own ` | started DD-MM` date where the client supports title creation or rename.
  The full timestamp and timezone remain in the registry, existing suffixes are
  replaced instead of stacked, and titles never replace ID-based verification.

## v1.8.0 — 2026-09-06

- Ships the adaptive session-restart protocol and deterministic decision helper
  inside the existing Sessions skill, with explicit handoff, takeover and
  rollback boundaries.
- Includes portable context, exact-head review, bounded retry and focused-review
  refinements adopted from the source-backed OpenAI Codex review.
- Keeps the fifteen-skill portfolio, package/plugin identities and client-neutral
  adapters intact; this release adds no watcher daemon, scheduler or global hook.

See the [v1.8.0 record](docs/releases/v1.8.0.md) for verification limits and the
`v1.7.1` rollback anchor. Source preparation does not by itself prove a GitHub
release, client loading, marketplace distribution or model-quality improvement.

## v1.7.1 — 2026-09-05

- The product is now **NoBrainer.Tech Flow**: **From task to done.**
- Maintained repository links use `nobrainer-tech/nobrainer-tech-flow`; the product
  website is [nobrainer.tech/flow](https://nobrainer.tech/flow/).
- Package/plugin IDs, marketplace IDs, all fifteen skill names and compatibility
  aliases such as `nb-ultra`
  commands remain unchanged so existing installations retain their identity.
- This is a naming and documentation release. Skill behavior, adapters and the
  bounded command runner are unchanged; historical evidence retains its provenance.

See the [migration guide](docs/MIGRATION_TO_FLOW.md) and
[v1.7.1 record](docs/releases/v1.7.1.md) for verification and publication boundaries.

## v1.7.0 — 2026-09-05

Adds an optional Python/POSIX bounded command runner inside Sessions: explicit
argv, wall-time and combined output limits, owned process-group cleanup and
new-only receipts. No daemon, global hook, model-token or cost-cap claim.

The first-use guide and earlier install section make the existing fifteen skills
easier to try. A 435-discovery Trending screen and pinned source review inform
the release; no cross-product model-quality benchmark is claimed.

See [verification and limits](docs/releases/v1.7.0.md),
[runner usage](docs/BOUNDED_RUNNER.md).

## v1.6.1 — 2026-09-05

- Explicit user instructions take precedence over skill guidelines within the host hierarchy.
- A skill-caused pause identifies the exact source and explains the applicable requirement.
- Verification stops after acceptance and required checks pass, unless new evidence warrants more.
- Setup reconciles stale or conflicting project instructions before adding more.
- Historical runtime evidence now checks its frozen source archive, so later edits cannot inherit old proof.
- The fifteen-skill portfolio and existing prompt-size caps remain unchanged.

See [verification and limits](docs/releases/v1.6.1.md).

## v1.6.0 — 2026-09-04

- Clear coding and everyday tasks take a direct path, including chat-only and non-Git work.
- Optional native goals and telemetry no longer block bounded safe execution;
  explicitly required hard budgets and unknown writer ownership still stop dependent work.
- Empty queues distinguish waiting, auditing, completion and real owner decisions.
- Native subagents use scoped assignments without forced persistent sessions.
- Setup reuses existing TODO/spec/wiki structures; consumer projects do not need
  new SVG/Mermaid diagrams merely to satisfy a workflow rule.
- Existing authorization is preserved; corrective attempts are bounded and stop
  when acceptance passes.
- Current Astra positioning, dated ecosystem research and scoped model evidence
  replace stale availability statements. No universal cost or quality guarantee.

See [verification and runtime limits](docs/releases/v1.6.0.md).

## v1.5.0 — 2026-09-02

This published source release keeps exactly fifteen portable skills and closes
the v1.4.0 public-surface coherence gap.

Highlights:

- `nobrainer-ultra` now freezes a portable `STANDARD`/`EXTENDED`/`ROUTED` model
  policy with explicit model, effort, budget and escalation fields; Dispatcher
  and Sessions carry the policy without silently switching models.
- The README presents v1.5.0 as an Astra Ready Flow for current Codex and
  Claude Fable 5.1 / Mythos 5.1 workflows, with direct runtime compatibility
  kept evidence-scoped.
- `nobrainer-ultra` now requires a `PUBLIC_SURFACE` decision for every change:
  update affected README, docs, templates, assets and flow, or record
  `NOT_NEEDED` with a reason. Public contract, routing and workflow changes use
  the full lifecycle and require fresh SVG and README Mermaid readback.
- `nobrainer-writing` now uses a compact `ENV:` block for bugs and comments;
  bug reports omit speculative workaround and root-cause fields, while feature
  issues keep a one-sentence Description, affected user, desired outcome and evidence.
- The quick path is limited to small reversible edits with no public contract,
  routing, workflow or portfolio impact.
- `CONTRIBUTING.md` and the pull-request template carry the same coherence
  checklist for human review.
- README's Mermaid flow and `assets/nobrainer-workflow.svg` now show the quick
  path and coherence gate.
- The v1.4.0 publication gap is recorded in
  [`docs/releases/v1.4.0-publication-readback.md`](docs/releases/v1.4.0-publication-readback.md).

Source publication is verified in the
[`v1.5.0 publication readback`](docs/releases/v1.5.0-publication-readback.md).
The pre-publication checkpoint remains in [`docs/releases/v1.5.0.md`](docs/releases/v1.5.0.md),
and direct provider runtime support remains separately evidence-scoped.

## v1.4.0 — 2026-09-02

This published source release keeps exactly fifteen portable skills:

- `nobrainer-ultra`
- `nobrainer-team`
- `nobrainer-dispatcher`
- `nobrainer-research`
- `nobrainer-writing`
- `nobrainer-build`
- `nobrainer-security`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

Highlights:

- `nobrainer-ultra` now has an explicit quick path for one coherent,
  reversible small change, with a local check and diff/status readback before
  reporting; risk, scope or owner-gate expansion escalates to the full flow.
- `nobrainer-writing` uses one environment block for bugs and comments, containing
  the environment name, exact URL and user used; bug reports keep only an
  explicit `Description` and use `Evidence` for UI screenshots or MP4 recordings.
- API request/response and database query/result proof remain separate and
  copyable, while the public bug template follows the same contract.

The source release is merged in PR #35 at commit
`215c0bb0d6dbfe9b45ecf3202ec198a2c219b3b2`, tagged as `v1.4.0` and published on
GitHub. The archive and installation readback are recorded in
[`docs/releases/v1.4.0-publication-readback.md`](docs/releases/v1.4.0-publication-readback.md),
which also records the post-release coherence gap that v1.5.0 closes.

## v1.3.1 — 2026-09-02

This published source release keeps exactly fifteen portable skills:

- `nobrainer-ultra`
- `nobrainer-team`
- `nobrainer-dispatcher`
- `nobrainer-research`
- `nobrainer-writing`
- `nobrainer-build`
- `nobrainer-security`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

Highlights:

- `nobrainer-writing` adds the English-first `BRIEF` mode and the `nb-brief`
  alias for short comments, bug reports, issues, user stories and requests.
- Bug reports keep `Environment`, `URL`, `Steps to reproduce`, `Current
  behavior`, `Expected behavior` and `Evidence` as separate fields.
- API evidence requires request and response, database evidence requires a
  read-only query and result, and UI evidence requires a screenshot or MP4.
  Missing required proof returns `INPUT_REQUIRED` instead of a weaker substitute.
- The repository's public bug template follows the same diagnostic contract;
  no sixteenth skill or client-specific fork was introduced.

The source release is merged in PR #33 at commit
`d1e0ea761d4bf439973727668ee871e2b367797e`, tagged as `v1.3.1` and published on
GitHub. The exact publication evidence is recorded in
[`docs/releases/v1.3.1-publication-readback.md`](docs/releases/v1.3.1-publication-readback.md);
the candidate checkpoint and BRIEF evaluation remain available in
[`docs/releases/v1.3.1.md`](docs/releases/v1.3.1.md) and
[`the BRIEF evaluation`](docs/evals/v1.3.1-writing-brief-2026-09-02.md).

## v1.3.0 — 2026-09-01

This published source release keeps exactly fifteen portable skills:

- `nobrainer-ultra`
- `nobrainer-team`
- `nobrainer-dispatcher`
- `nobrainer-research`
- `nobrainer-writing`
- `nobrainer-build`
- `nobrainer-security`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

Highlights:

- Ultra uses a short natural-language scope and Progress checklist for ordinary
  work; a durable ledger appears only for dependencies, handoff, recovery,
  multiple writers or consequential external effects.
- The scope guard now names expected files, proof, untouched work, the minimum
  solution and clean completion before a non-trivial write.
- Stable local errors start from local evidence. Current, uncertain or
  high-stakes remedies still route to bounded primary-source research.
- Codex installation follows the shared `.agents/skills` convention and
  documents `$nobrainer-ultra` as the canonical explicit invocation. The short
  alias remains an implicit-routing hint, not a second skill name.
- Public automation may fetch remote refs but cannot commit, push, open a PR or
  merge. Versioned guards reject backup paths and automated commit identities.
- Every current public head and release tag was checked for the exact retired
  backup identity and trailer. Affected refs were rewritten with exact leases
  while preserving every source tree; unrelated historical authors and
  committers were intentionally preserved. GitHub-managed historical
  pull-request refs remain outside repository write control.
- Root instructions and Ultra are smaller while preserving owner gates,
  correction, recovery, review and receive-audit boundaries.
- Autoimprove now separates candidate and evaluator ownership, calibrates the
  scoring path, binds per-trial receipts, handles noise and continues Pareto-
  sized fresh experiments after a rejected candidate. A bundled counter makes
  serialized-newline word limits reproducible.
- The final5 candidate passed three paired repetitions and a sealed holdout;
  the full evidence is in the [Autoimprove receipt](docs/evals/artifacts/v1.3.0-autoimprove-integrity-final5-receipt.md).

The source release is merged in PR #31 at commit
`8ae4a26548ce908fc5f98b22663f52e163541f56`, tagged as `v1.3.0` and published on
GitHub. Client compatibility remains separate: alias discovery and marketplace
distribution require their own clean-session readback. Exact release and
behavioral evidence are recorded in [the v1.3.0 post-release readback](docs/releases/v1.3.0-publication-readback.md).

## v1.2.1 — 2026-08-28

This patch release contains exactly fifteen portable skills:

- `nobrainer-ultra`
- `nobrainer-team`
- `nobrainer-dispatcher`
- `nobrainer-research`
- `nobrainer-writing`
- `nobrainer-build`
- `nobrainer-security`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

The patch makes the frozen-payload attributes test portable. It now verifies
real `git check-attr` behavior in an isolated temporary repository, so a source
archive without the repository's `.git` directory receives the same strict
check instead of failing before validation.

This version is published as a tagged GitHub source release at commit
`0010140d19a7ff847dff776569772ef04d82c314`. Current tag identity,
tree-equivalent historical CI, downloaded archive parity and checksum, 88/88
archive-native tests, secret scan and an
isolated fifteen-skill copy-install readback are recorded in
[the v1.2.1 evidence](docs/releases/v1.2.1.md). This is not a claim of client
marketplace publication, native loading or clean-session runtime behavior.

## v1.2.0 — 2026-08-28

The release contains exactly fifteen portable skills:

- `nobrainer-ultra`
- `nobrainer-team`
- `nobrainer-dispatcher`
- `nobrainer-research`
- `nobrainer-writing`
- `nobrainer-build`
- `nobrainer-security`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

Highlights:

- Dispatcher owns dependency readiness, bounded batch selection, backpressure
  and audited result routing without duplicating Team or Sessions.
- Ultra routes multiple delegated work units through Team, Dispatcher and
  Sessions, while one coherent task stays in MAIN.
- Raw worker reports and `NEXT_ACTION` never release dependent work before an
  independent receive-audit.
- Writing compresses messages, comments and documents without dropping facts,
  caveats, voice or action, and retires detector-oriented humanizer behavior.
- The problem gate checks targeted wiki context and current internet evidence
  before choosing a remedy for an error, ambiguity or complication.
- Installer mappings retire generic dispatcher aliases into one canonical
  skill, and all adapters share the same fifteen-skill source tree.
- Copy installs are verified in private staging and published with atomic
  no-replace semantics, so a concurrent foreign target is preserved.

This version was published as a tagged GitHub source release at commit
`46feb1e95567db6967ea718cb75051c507ada02f`. Its tree-equivalent historical CI,
source parity, secret scan, skill validation and isolated installer readback passed, but the
downloaded archive exposed one environment-dependent test that assumed the
presence of `.git`. It is therefore published but not fully accepted and is
superseded by the accepted `v1.2.1` release. The complete boundary is recorded
in [the v1.2.0 evidence](docs/releases/v1.2.0.md).

## v1.1.0 — 2026-08-28

The release contains exactly thirteen portable skills:

- `nobrainer-ultra`
- `nobrainer-team`
- `nobrainer-research`
- `nobrainer-build`
- `nobrainer-security`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

Highlights:

- Ultra now creates a complete skill-routed execution map after one focused
  requirements round, then continues through routine approved work.
- Team separates capability/role design from Sessions transport and can inspect
  local skills or safely evaluate one temporary external specialist.
- Research, Build and Security own current evidence, implementation quality and
  trust-boundary risk instead of leaving those concerns implicit.
- Correction hooks update superseded decisions, project lessons and durable
  wiki knowledge without duplicating mutable truth or secrets.
- Failed Review routes back to Build and requires fresh verification/review.
- The workflow graphic, adapters, installer, aliases and behavior tests are
  aligned with the thirteen-skill inventory.
- Installer migration and failed-copy rollback never delete a quarantined
  pathname after fingerprinting; exact recovery claims are preserved and
  reported for post-readback manual cleanup.

This version is published as a tagged GitHub source release at commit
`711be31d654835a04ef8c70674c3e493aeb2da8a`. Current tag identity, archive
SHA-256, file parity, tree-equivalent historical CI, tests, secret scan and
isolated installer readback are recorded in
[the v1.1.0 evidence](docs/releases/v1.1.0.md). This is not a claim of
publication in npm or any client marketplace, nor of native client loading or
runtime behavior.

## v1.0.0 — 2026-08-28

The first stable source release contains exactly nine portable, lightweight
skills:

- `nobrainer-ultra`
- `nobrainer-sessions`
- `nobrainer-spec-driven-development`
- `nobrainer-wiki`
- `nobrainer-browser`
- `nobrainer-autoimprove`
- `nobrainer-decide`
- `nobrainer-rca`
- `nobrainer-review`

The same canonical skill tree is packaged with thin repository-checked adapters
for Claude Code, Codex, Cursor, OpenCode, Gemini CLI, Kimi Code, Pi and generic
Agent Plugins consumers. External capability portfolios are not copied into this
package.

This version is published as a tagged GitHub source release. Exact release,
tag-to-commit, CI and downloaded-archive readback are recorded in
[the v1.0.0 evidence](docs/releases/v1.0.0.md). This is not a claim of publication
in npm or any client marketplace, and adapter checks are not clean-session
runtime proof. Current evidence and limits are recorded in
[the compatibility matrix](docs/COMPATIBILITY.md) and
[the testing guide](docs/TESTING.md).

Install the exact reviewed commit behind `v1.0.0`:

```bash
git clone https://github.com/nobrainer-tech/nobrainer-tech-skills.git
cd nobrainer-tech-skills
git checkout --detach 55c49f40d7dc4ebe900f139711cd46617c706233
test "$(git rev-parse HEAD)" = "55c49f40d7dc4ebe900f139711cd46617c706233"
python3 scripts/validate_skills.py --suite
python3 scripts/install_skills.py --client codex
```

Review the dry-run before adding `--apply`. To roll back a local install, remove
only links created from this checkout or restore the exact previously reviewed
Git ref recorded by the project; do not delete a shared skills directory.

## Release history and rollback sources

Moved from the README. Each entry links to its verification record.

At source version **2.7.3**, check the
[latest published GitHub release](https://github.com/nobrainer-tech/nobrainer-tech-flow/releases/latest)
for distribution and the [2.7.3](docs/releases/v2.7.3.md), [2.7.2](docs/releases/v2.7.2.md), [2.7.1](docs/releases/v2.7.1.md) and
[2.7.0 verification records](docs/releases/v2.7.0.md) for
the current scope, reproducible checks and client-runtime limits. The unchanged command runner keeps its
[v1.7.0 verification scope](docs/releases/v1.7.0.md). Source publication does not
imply client marketplace discovery or improved model reasoning. The earlier
[v1.6.1 publication readback](docs/releases/v1.6.1-publication-readback.md)
remains historical evidence.

Version [`v1.5.0`](docs/releases/v1.5.0-publication-readback.md) remains an
accepted rollback source release. Its historical pre-publication checkpoint is
[`docs/releases/v1.5.0.md`](docs/releases/v1.5.0.md).

Version [`v1.4.0`](docs/releases/v1.4.0-publication-readback.md) remains the
previous accepted source release and rollback option. Client-specific runtime
rows remain evidence-scoped; source publication does not imply marketplace
discovery.

The [`v1.3.1` release](docs/releases/v1.3.1-publication-readback.md) remains the
previous accepted source release and a rollback option. It adds the English
`BRIEF` writing mode, concise issue/story templates and surface-specific bug
evidence.

The [`v1.3.0` release](docs/releases/v1.3.0-publication-readback.md) remains an
older accepted source release and rollback option.

Version [`v1.2.1`](docs/releases/v1.2.1.md) remains the rollback source release
at full commit `0010140d19a7ff847dff776569772ef04d82c314`, with its own exact
tag, archive and isolated-install evidence. To reproduce the reviewed v1.3.0
source:

```bash
git checkout --detach 8ae4a26548ce908fc5f98b22663f52e163541f56
test "$(git rev-parse HEAD)" = "8ae4a26548ce908fc5f98b22663f52e163541f56"
python3 scripts/validate_skills.py --suite
python3 -m unittest discover -s tests -q
```

`v1.2.0` remains published but failed archive acceptance; its exact boundary is
[recorded separately](docs/releases/v1.2.0.md). GitHub reports the `v1.2.1`
release object as non-immutable and tag protection was not independently
verified, so security-sensitive consumers should pin the full commit SHA. The
current tag archive was re-read after the metadata-only history rewrite and
passed 88/88 tests; historical CI binds the same tree, not the current commit
identity.
[`v1.1.0`](docs/releases/v1.1.0.md) remains the accepted rollback anchor at full
commit `711be31d654835a04ef8c70674c3e493aeb2da8a`.
