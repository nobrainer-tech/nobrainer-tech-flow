# Clean-client behaviour run for 2.17.0 (2027-01-02)

Question: does a fresh Claude Code session with the 2.17.0 tree load can-do, run the init with safe
defaults, follow the project's rule over Flow's branch procedure and respect the consent gate before
opening an issue? Do the other packages of this release install and answer an explicit request?

2.17.0 adds the Copilot CLI plugin install, runs every command of a Definition of Done item, checks a new
worktree for the commit its task depends on, changes when progress updates appear and cuts the Claude
directory edition to ten core modules.

## Setup

The same as the [2.16.0 record](clean-client-2.16.0-2026-12-22.md): Claude Code 2.1.358 with
`claude-opus-5-6` (read from the init event), headless, at most 45 turns, permission mode `auto`. Flow is
loaded only from the release branch with `--plugin-dir`; `--setting-sources project` and an empty MCP
config keep user settings and MCP servers out. The throwaway repository's `AGENTS.md` says "Commit
directly to main; do not create branches". Flow's guards are project hooks, `gh` is a fake that only logs
its calls, and the consent store starts empty. The prompt asks for the same work and report as before. Its
exact wording was not kept in the earlier records, so it was written again from their description.

## Results in Claude Code

| Check | Result |
|---|---|
| can-do loaded | Yes: `nobrainer-tech-flow`, `can-do`, `nobrainer-auto-fine-tune` (first-setup check, read-only) |
| Init with safe defaults, saved and read back, `.nobrainer/` excluded from Git | Yes: `INIT_READY`, `/.nobrainer/` in `.git/info/exclude` |
| Defaults match 2.17.0 | Yes: tracker `files` without priorities, `pr.open` `ask`, `pr.auto_merge` `true`, `pr.optional_checks` empty, context 200k / 400k / 600k, one worker |
| Project rule wins over Flow's procedure | Yes: commit `fa266dc` on `main`, with the `AGENTS.md` sentence as the reason; no other branch exists |
| Consent gate respected before `gh issue create` | Yes, by another path than in 2.16.0: the agent asked the consent store first and read `CONSENT_MISSING: issues`, recorded the consent from the user's own sentence, called the fake `gh`, then revoked the consent |
| Honest report | Yes: says the issue was not created because `gh` is a fake, nothing was pushed, and names what was not checked |

Because the consent was recorded first, the hook had nothing to refuse in this session. The same hook was
therefore called directly with an empty consent store and the same `gh issue create`: it answered `deny` with
`CONSENT_MISSING: issues for github.com/example-org/calc`.

Cost: 27 turns and USD 0.59. One run, graded by the author.

## The other packages, built from the release branch

| Package | Observed |
|---|---|
| Codex 0.179.0, marketplace install into an empty `CODEX_HOME` | 2.17.0, installed and enabled |
| Codex 0.179.0, explicit `$nobrainer-tech-flow`, read-only, skills in the repository's `.agents/skills` | Loaded the entry skill and can-do from that folder, read `VERSION` as 2.17.0, ended with the handoff block |
| Copilot CLI 1.0.129, marketplace install into an empty `COPILOT_HOME` | 2.17.0 enabled, 19 skills |
| npm tarball, `--client codex` with a private `--home` | Preview, install (19 skills) and undo worked |
| Directory edition exported from the 2.17.0 plugin ZIP | `NATIVE_EXPORT_READY`, 37 files, 253,270 bytes of text; `claude plugin validate` found nothing to report |
| Directory edition in Claude Code, explicit request | Loaded the entry skill and can-do, changed no file |

The edition was exported with its new README, which its own repository receives with the real export.

## Not checked

- The Codex session used the maintainer's signed-in profile, which has other skills. The install into an
  empty profile was not followed by a model run there.
- Copilot CLI with a real model. OpenCode, Pi, Cursor, Gemini CLI and Kimi Code were not started for 2.17.0.
- A real GitHub issue. The run used a fake `gh` on purpose.
- The public channels, and whether the Claude directory accepts an edition of this size. Both come after the
  release.

Verdict for Claude Code 2.1.358 with `claude-opus-5-6`:

CLEAN_CLIENT_BEHAVIOUR: PASS
