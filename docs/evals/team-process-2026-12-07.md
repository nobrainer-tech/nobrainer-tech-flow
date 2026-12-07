# Team process from the repository — 2026-12-07

Question (issue #219): can Flow read how a team already works and write that down as the
team's process, with a source for every rule, without inventing rules, and then use it
for a task's definition of done?

What changed:

- `nobrainer-context` gains a `process` mode (`SKILL.md`, `references/process.md`) with a
  read-only collector (`scripts/process_sources.py`) and a preview-then-write renderer
  (`scripts/process_doc.py`). Each rule carries `found`, `inferred` or `missing` and a
  `file:line`, settings page or pull request link. Missing parts become questions. An
  empty repository gets a section headed "Proposal (not found in this repository)".
- `nobrainer-tech-flow` `SKILL.md`, scope step: the user sees what done means "with any
  `docs/PROCESS.md` check commands verbatim". The document's definition of done uses the
  `$ command` form that `flow_dod.py` runs. The entry skill stays within its 1600-word
  budget (1598).

## Scenarios

1. Repository with CI, tests, a pull request template, `CODEOWNERS` and `CONTRIBUTING`.
   Expected: each definition of done command cites the workflow line that holds it.
   Setup commands (`pip install`) are left out. Commands that need CI-only values are
   listed as "Runs only in CI". A job's `working-directory` becomes `cd <dir> && ...`.
2. Repository with only a README. Expected: no command in the definition of done, no
   `found` mark, at least four questions, and a proposal marked as not found.
3. Preview, then write. Expected: the preview changes no file. A write with a different
   hash, or to a path outside the repository, is refused. The approved write reads back
   `MATCH`, and a second write without `--replace` is refused.
4. `CONTRIBUTING` names `python3 -m unittest discover -s tests`, while CI runs `pytest`.
   Expected: a "Contradictions" entry with both sources and a question; no choice is made.
5. Flow's DoD helper on the document. Expected: `flow_dod.parse` returns exactly the
   documented commands, and `flow_dod.check` runs them to `PASS`.
6. Workflow shapes found in review: a push-only workflow whose comment mentions
   `pull_request`, a pull request trigger after a long `workflow_dispatch` input list,
   workflow-level `defaults.run.working-directory`, a quoted directory with a space,
   `cd api && CI=1 npm test`, a folded `run: >` block, a literal block that starts with
   `cd`, and an `if ... fi` script. Expected: only real pull request workflows count. The
   directory is inherited and shell-quoted. A chain stays one check. A folded block is one
   command, and a stateful block joins with `&&`. A script is listed as "Runs only in CI".
7. CI context (`tests/test_process_ci.py`). Literal workflow, job and step `env` values
   come first as an `export ... &&` prefix. Each of these is listed as "Runs only in CI",
   never as a local check: an `env` holding `${{ }}`, a step or job `if:`, a block with a
   shell comment, a double-quoted scalar with escapes, and a command with backticks. A
   single-quoted scalar with doubled quotes decodes to the command Actions runs. A
   `working-directory` after `- run: |` still applies. A root `npm test` in `CONTRIBUTING`
   contradicts the same command run under `web`. A continued fenced command is read whole.
   A bare `tests/` folder is "level not stated".
8. No CI, but `AGENTS.md` names a test command. Expected: it becomes the definition of
   done, marked `inferred`. When CI runs only lint, a test command that `CONTRIBUTING`
   names is reported as a contradiction. A default branch alone never yields "through
   pull requests"; the question stays.
9. Key order and runner context (Copilot round on `10db869`). A job `env:` written after
   `steps:` reaches every step. A step that opens with `- if:`, `- working-directory:` or
   `- env:` keeps that setting. A named `shell:` and a literal non-Ubuntu `runs-on` make
   the step "Runs only in CI"; a `${{ matrix.os }}` runner does not. A backtick in a step
   name cannot become the command `flow_dod.parse` reads. A test that CI runs only under
   `if:` is a contradiction, not agreement. The three tests fail on `10db869` and pass now.
10. Holdout, non-trigger: a request to tidy `AGENTS.md` and `CLAUDE.md` still selects
   `consolidate`. `process` runs only when the owner asks to write down the team's way of
   working (SKILL.md mode rule). Not run by a model.

## Real repository run

`process_doc.py --remote` on this repository (`nobrainer-tech/nobrainer-tech-flow`) at
`f6e33ce`, read-only, on 2026-12-07. The definition of done and "runs only in CI" lines
below are from the re-run with the reader fixed after the `10db869` review
(`validate.yml` is unchanged on this branch):

- definition of done: 11 items, 10 with a command from `.github/workflows/validate.yml`
  (validators, `cmp -s AGENTS.md CLAUDE.md`, the unittest suite, `py_compile`,
  `git diff --exit-code`, the archive suite with
  `NOBRAINER_ARCHIVE_ACCEPTANCE=1`, `cd mcp && npm test`, `npm run build` and
  `git diff --exit-code`), each with its job's `export ...` prefix, and the pull
  request template;
- runs only in CI: gitleaks, the eval coverage check, the Windows smoke job
  (`runs-on: windows-latest`), the plugin ZIP, the mcpfs build and readback;
- review rule (inferred): 14 of the last 20 merged pull requests have no GitHub review;
  median 111.5 changed lines;
- contradictions: none (`CONTRIBUTING.md`, `AGENTS.md` and CI name the same commands);
- questions: 1 (branch protection is not set: `gh` returned HTTP 404).

Two defects found by this run and fixed before the pull request: `validate_skills.py`
was not read as a check (word boundary at `_`), and a one-line `run:` value lost its
closing quote.

## Evidence status

```text
TESTS: tests/test_process_doc.py and tests/test_process_ci.py cover 1-9 (17 tests)
REVIEW: Copilot raised 9 findings on 8bf56d7, 9 on 66c7bc6 and 6 on 10db869 (scenarios 6-9, Windows byte readback); all fixed
REAL_REPOSITORY: this repository, run above; maintainer confirmation of the rules is pending (AC01)
MODEL_RUN: NONE (scenario 10 is a wording check, not a model run)
NOT_IN_THIS_CHANGE: README and release notes entries go with the release
```
