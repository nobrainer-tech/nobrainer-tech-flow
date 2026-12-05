# Adapters

Flow's universal content is portable Markdown in `skills/`: every agent that reads
Agent Skills gets the same modules and the `can-do` companion. What differs per tool
(how it loads skills, starts a session, runs hooks, schedules work, sets the context
window, sends a notification) lives here, one folder per tool, each with a
`manifest.json`. A tool that has no folder gets the portable Markdown and keeps
working; it only lacks the tool-specific helpers.

| Folder | Tool |
|---|---|
| [`claude-code/`](claude-code/) | Claude Code (CLI, desktop, IDE) |
| [`codex/`](codex/) | OpenAI Codex CLI and app |
| [`opencode/`](opencode/) | OpenCode |
| [`pi/`](pi/) | Pi |
| [`cursor/`](cursor/) | Cursor |
| [`gemini/`](gemini/) | Gemini CLI |
| [`kimi/`](kimi/) | Kimi Code |
| [`copilot/`](copilot/) | GitHub Copilot CLI |
| [`dsh/`](dsh/) | DeepSeek Harness |
| [`generic/`](generic/) | Any other Agent Skills consumer |

[`bootstrap.md`](bootstrap.md) is the small shared routing context that the hooks and
plugins inject; it is not a skill.

## Manifest fields

Every `manifest.json` has the same keys; `tests/test_adapter_manifests.py` checks them.

| Key | Meaning |
|---|---|
| `tool` | Folder name. |
| `evidence` | The best level from [docs/COMPATIBILITY.md](../docs/COMPATIBILITY.md) for this tool, never higher than recorded there. |
| `skills` | Where the tool reads skills from, or how Flow installs them. |
| `bootstrap` | How `bootstrap.md` reaches the session (`hook`, `plugin`, `context-file`, `none`). |
| `hooks` | Which Flow guards and hooks the tool can run, or `[]`. |
| `scheduler` | How the 48-hour wiki tidy and the review routines run there. |
| `compaction` | How the tool takes a context window at launch (`flow_launch.py` applies it), or `UNKNOWN`; Flow then uses "compact at a task boundary". |
| `background` | How a long command waits without a model; `UNKNOWN` means run `wait_for.py` as one blocking call ([wait without a model](../skills/nobrainer-tech-flow/references/background-wait.md)). |
| `notes` | Known limits. `UNKNOWN` marks a fact not verified for that tool. |
