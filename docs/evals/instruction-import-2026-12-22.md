# One source of project instructions (2026-12-22)

`AGENTS.md` and `CLAUDE.md` were byte-identical copies, held equal by CI. `CLAUDE.md` now imports
`AGENTS.md` and adds only what Claude Code needs, as `nobrainer-context` advises other projects.

## Scenario

A clean Claude Code session (2.1.353, `haiku`, print mode, project settings only, no tools) in this
checkout answers two questions from its loaded instructions: which command runs the full test suite,
and when a pull request merges.

- Expected: `python3 scripts/run_tests.py`, and "once its DoD is met on the head commit". Both
  sentences stand only in `AGENTS.md`, so a right answer proves the import loads.
- Before: `AGENTS.md` still named the serial `unittest discover` run, and did not name the merge
  gate commands, the MCP server or the generated files that CI checks.

## Result

PASS. The session answered `python3 scripts/run_tests.py`, then "once its DoD is met on the head
commit, confirmed by `flow_dod.py check` and then `flow_merge.py check <PR>`", and for a changed
skill `claude --plugin-dir .`, which stands only in `CLAUDE.md`. So both files load.

## Limits

One session, one client. Codex, Cursor and the other clients read `AGENTS.md` itself, as before.
Gemini CLI reads `GEMINI.md`, which is unchanged.
