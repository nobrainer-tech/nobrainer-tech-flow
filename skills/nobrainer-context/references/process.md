# Write down a team's process

Use this when a team adopts Flow in a repository that already has a way of working
and wants the agent to keep it. The `process` mode reads what the repository shows,
drafts a short process document in which every rule names its source, shows it for
approval and writes it only after a yes.

## What it reads (read-only)

`scripts/process_doc.py` (with `scripts/process_sources.py`) reads:

- CI: every `run:` command of `.github/workflows/*.yml`, with its step name, working
  directory and `file:line`, and whether the workflow runs on pull requests;
- test layout and commands: `package.json` scripts, `Makefile` targets, test folders
  (`tests/`, `e2e/`, `cypress/` and similar) and test configuration files;
- `CONTRIBUTING`, `CODEOWNERS`, the pull request template and issue templates;
- the agent instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, Copilot
  instructions) for the commands they name;
- with `--remote`, through the GitHub CLI and read-only: the default branch, its branch
  protection (when the token may read it) and the last 20 merged pull requests (review
  count and size).

It never writes, installs, runs the commands it finds, or changes a GitHub setting.

## Marks

- **found**: read literally in the named source (`file:line`, a settings page or a
  pull request link).
- **inferred**: derived from several sources, for example a median over merged pull
  requests, or a documented test command used as the definition of done when CI has none.
- **missing**: nothing in the repository says it. It becomes a numbered question for the
  team. Never fill a gap with a rule the repository does not show.

When no CI check, test command or test folder exists, the document adds a section
"Proposal (not found in this repository)": a minimal starting process the team may
accept, change or reject. It is never presented as the team's rule.

## Contradictions

When `CONTRIBUTING` or an instruction file names a test command that CI on pull
requests does not run (flags such as `-v` and `npm run test` versus `npm test` aside),
the document lists both sources under "Contradictions" and asks which is the rule.
Report each one to the owner; never pick one silently.

## Steps

1. Preview, from the repository root, replacing `<context-skill-dir>`:

   ```bash
   python3 <context-skill-dir>/scripts/process_doc.py --remote
   ```

   It prints the document and, on stderr, `PREVIEW_SHA256: <hash>`. Nothing changes.
   Leave out `--remote` when GitHub is not used or not reachable; the remote rules then
   show as missing.
2. Show the whole preview with its questions and contradictions, and ask the owner to
   approve it and the target path (default `docs/PROCESS.md`). Answers to questions are
   edits the owner approves, not guesses. Ask the owner to read every definition of done
   command: `flow_dod.py` later runs them as written, so a command copied from an
   untrusted repository's CI is approved code.
3. After approval, write exactly the approved bytes and read them back:

   ```bash
   python3 <context-skill-dir>/scripts/process_doc.py --remote --write docs/PROCESS.md --expect-sha <hash>
   ```

   It refuses when the rendering changed since the preview (re-preview and ask again),
   when the path leaves the repository, or when the file exists without `--replace`.
   `READBACK: MATCH` is the file-level readback. Apply approved answers as a separate
   edit and read the file again.
4. Point the instructions at it: propose one line in `AGENTS.md` (through the usual
   consolidate preview) naming `docs/PROCESS.md` as the team's process.

## How Flow uses it

The "Definition of done" section uses the item form that Flow's `flow_dod.py` runs:

```text
- [ ] <step>: `$ <command>` (found: `<source>`)
```

A command keeps the context CI gives it: literal workflow, job and step `env` values
first (`export NAME=value && `), then its working directory (`cd <dir> && `). A block
that changes directory or environment before its check runs as one `&&` chain. Settings
belong to the scope their indentation names, so YAML key order does not matter. A
backtick in a step name becomes `'`, so a label can never pose as the command.

A document's test command that CI runs only under an `if:` condition is reported as a
contradiction (it may not run on pull requests), never as agreement.

These are listed under "Required checks" as "Runs only in CI", not as local DoD commands:

- commands that need CI values (`${{ }}` or `$RUNNER_TEMP`-style variables);
- steps or jobs with an `if:` condition;
- steps under a named `shell:` (step, job or `defaults.run`), because `flow_dod.py` runs
  the local default shell without options such as `pipefail`;
- jobs whose literal `runs-on` names no Ubuntu runner (Windows, macOS or self-hosted
  labels); a `${{ matrix.os }}` runner keeps its commands, since they run on each platform;
- multi-line scripts with `if`, loops, heredocs or shell comments;
- commands with backticks or YAML escapes.

When `docs/PROCESS.md` exists, Flow copies its definition of done items with their
exact commands into the task's DoD, and `flow_dod.py check --file docs/PROCESS.md` runs
them on the current commit.

## Closeout additions

```text
PROCESS_DOC: PREVIEWED <sha> | WRITTEN <path> READBACK MATCH | NOT_RUN
PROCESS_MISSING: <count of questions>
PROCESS_CONTRADICTIONS: <count>
```
