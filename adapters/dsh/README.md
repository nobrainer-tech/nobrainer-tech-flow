# DeepSeek Harness (DSH)

DSH is an Agent Skills consumer: it discovers `SKILL.md` folders from its own
roots and exposes them through a `skill` tool. Nothing in Flow's portable
Markdown is client-specific, so the 18 modules work unchanged.
A one-page explainer for reviewers: [explainer.html](explainer.html).

## Where DSH reads skills

| Rank | Root |
|---|---|
| 100 | `<projectRoot>/.dsh/skills` |
| 200 | `<projectRoot>/.agents/skills` |
| 400 | `$DSH_HOME/skills` (default `~/.dsh/skills`) |
| 500 | `~/.agents/skills` (shared with other clients) |

The local provider watches these roots, so a skill installed or edited while the
app runs is picked up without restarting DSH.

## Install

```sh
python3 scripts/install_skills.py --client dsh            # preview
python3 scripts/install_skills.py --client dsh --apply    # link all skills into $DSH_HOME/skills
python3 scripts/install_skills.py --client agents --apply # or the shared ~/.agents/skills root
```

`install_skills.py` has no undo. To remove the DSH install, delete only the links
that point into this checkout, from the checkout root:

```sh
find "${DSH_HOME:-$HOME/.dsh}/skills" -maxdepth 1 -type l -lname "$PWD/skills/*" -delete
```

`scripts/install.py --client dsh` is not wired yet: that entry hands the client to
the personalization and guided-setup helpers, which model Claude Code, Codex,
OpenCode, Copilot and the shared agents folder only. Use `install_skills.py` for DSH
until those helpers learn the client.

## What DSH can and cannot do

- **Hooks: none.** DSH plugins subscribe to Cordis events; there is no
  `SessionStart` shell entry. The bootstrap stays a written rule inside the skills.
- **Guards** (`commit guard`, consent gate, compaction re-inject, wiki tidy at
  startup) stay as written rules; the scripts run when the agent runs them.
- **Scheduler:** DSH Automation tasks (the `schedule_create` tool) can host the
  review routines; Flow's own routine wiring there is `UNKNOWN`.
- **Context window:** DSH compacts on its own and documents no per-launch window
  flag, so Flow keeps "compact at a task boundary".
- **Background work:** DSH background jobs (`job_list`, `job_output`) keep a long
  command outside the model turn.
- **MCP:** DSH can connect the repository's read-only MCP server as a connector if a
  deployment wants the done-gate tools without the skill files.
