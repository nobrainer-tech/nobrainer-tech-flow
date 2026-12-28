@AGENTS.md

# Claude Code only

- This repository is itself the Flow plugin. If Flow is installed for your user too, the skills
  you load come from that copy, not from this checkout: test a changed skill with
  `claude --plugin-dir .` in a fresh session.
- Validate the plugin manifest with `claude plugin validate .` after a change to
  `.claude-plugin/` or `hooks/`.
