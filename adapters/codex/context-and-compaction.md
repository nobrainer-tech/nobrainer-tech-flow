# Context and compaction in Codex

Checked 2026-12-02 on `codex-cli 0.169.0`. Re-check `codex --version` and the Codex
configuration reference before relying on a key.

## The window

- Codex reads `model_auto_compact_token_limit` from `config.toml`: the number of
  tokens at which it compacts. The key is present in the 0.169.0 binary; a run that
  shows the compaction firing at the set value has not been recorded here.
- `-c key=value` overrides one configuration value for a single run, without editing
  `config.toml`. Flow uses that, so the window is a launch setting and nothing changes
  in the user's configuration:

  ```sh
  python3 <flow-skill-dir>/scripts/flow_launch.py window --task-size large --tool codex
  python3 <flow-skill-dir>/scripts/flow_launch.py run --task-size large -- codex exec "..."
  ```

  `run` inserts `-c model_auto_compact_token_limit=<tokens>` after `codex`. Codex has
  no environment variable for this key, so `window --apply` exports nothing for it.
- The limit cannot exceed what the model holds: with a smaller model window, Codex's
  own limit applies. Flow's values come from the project config (`context` in
  [config](../../skills/nobrainer-tech-flow/references/config.md)); `null` leaves
  Codex's own policy.
- The agent never changes the limit of a running session. Compact at a task boundary:
  tracker updated, evidence recorded, no write in flight.
