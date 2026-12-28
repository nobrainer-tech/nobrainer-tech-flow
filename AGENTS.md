# nobrainer-tech-flow

Flow is a free, MIT-licensed working method for AI coding agents: eighteen skills that scope a task,
carry it out and end it with proof of what was checked. This repository is the source for every channel.

## Who it serves

- **User:** a developer or team that already works with a coding agent and gets "done" that is not done.
- **Buyer:** the same person, later, who wants the finished setup: the paid path linked from the README.
  Flow's job is trust, so keep that link and its `nb_from` tag, and keep each claim next to its proof.
- **First use comes first.** A failed install, a broken client adapter or a false claim costs more than any
  missing feature. State costs and null results openly: a measured tie is a result.

## How the parts fit

- `skills/<name>/SKILL.md` is the product. Every client loads the same files; `adapters/`, `hooks/` and the
  client manifests only connect them. `adapters/bootstrap.md` is the short text loaded at session start.
- `skills/can-do/` is a pinned companion. Change it only as `docs/SKILL_CURATION.md` allows.
- `mcp/` is the remote MCP server (Node 22). It ships text generated from `skills/`, and CI fails when the
  committed copy is stale.
- `scripts/` holds the installers, validators and release checks; `bin/` is the npm entry.
- `docs/evals/` records what each change to the method did. `docs/COMPATIBILITY.md` says what was loaded in
  each client; `docs/TESTING.md` says what a green check does not prove.

## Commands

```bash
python3 scripts/run_tests.py tests.test_suite     # one module; add .Class.test for one test
python3 scripts/validate_skills.py
python3 scripts/validate_skills.py --suite
python3 scripts/run_tests.py                      # everything, one worker per CPU
python3 scripts/check_eval_coverage.py origin/main HEAD   # after the commit
gitleaks git --pre-commit --staged --redact --no-banner --ignore-gitleaks-allow
git diff --check
```

Run the module you changed while you work and the whole suite once before the pull request. In `mcp/`, after a
change there or in `skills/`: `npm ci`, `npm run build:content`, `npm run build:skills`, `npm test`, then commit
the generated files. `npm run serve` starts that server locally.

## Changing a skill

- Frontmatter holds only `name` (equal to the directory) and `description` ("Use when ..."), because some
  clients reject other keys. Aliases such as `nb-*` are words in the description, never extra directories.
- Write for any client: relative links, no model name, no path, account or host of one machine. A file that
  names those breaks for the next user.
- Every word is loaded into somebody's paid context. Put detail in `references/` with the condition for reading
  it, and remove a rule that current models follow without being told.
- The portfolio is exactly eighteen `nobrainer-*` skills plus `can-do`. A new one needs a recurring need across
  projects that no skill or client feature covers; popularity alone is no reason (`docs/SKILL_CURATION.md`).
- A change to `skills/`, `adapters/`, `references/`, this file or `CLAUDE.md` needs a record in `docs/evals/`:
  the scenario, the result before and after, and what was not tested. Keep the scoring outside what the change
  may edit, and record a failed or null result as it is. Do not tune against the test that just failed.
- Test behavior, not wording. A test that freezes a sentence blocks the next improvement of that sentence.
- When a public behavior changes, update the README, docs, templates and diagrams that describe it.

## Traps

- The installers write into people's own instruction files. They preview first, keep the user's lines, back up
  and can undo. A change there needs a test on a file that already holds the user's text. Try it with a private
  `--home`, never on your own setup.
- Everything here is public and permanent. No credentials, personal data, client names, internal hosts, account
  IDs or machine paths, in code, records, issues or commits.
- Unattended jobs in this public repository only fetch remote refs. The issue autopilot, on its own `autopilot/`
  branches, is the one exception.
- The Claude directory copy is a separate repository made by `scripts/export_native.py`. Never edit it by hand.
  It refuses scripts and some wording, so read step 4 of `docs/RELEASING.md` before you touch merge or browser text.

## Who decides

- Work on a `fix/`, `docs/` or `codex/` branch and open a pull request. Never commit directly to `main`: the
  Claude Code and Codex marketplaces install from it.
- A pull request merges without asking once its Definition of Done is met on the head commit:
  `flow_dod.py check`, then `flow_merge.py check <PR>`, both in `skills/nobrainer-tech-flow/scripts/`.
  To take a merge back, revert it with a new pull request.
- The owner decides on tags, releases, npm, directory submissions, the MCP deploy, and messages or posts to
  people. Prepare them with `docs/RELEASING.md` and `mcp/docs/DEPLOY.md`, which hold the public checks.
