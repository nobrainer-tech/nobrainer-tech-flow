# Flow as a GitHub Copilot CLI plugin (2026-12-31)

Question: can a Copilot CLI user install Flow as a native plugin from this repository, and does a
session then receive the skills?

## Before

The documents offered only the installer (`--client copilot`), and
[compatibility](../COMPATIBILITY.md) said `NOT_VERIFIED` for the client load. No file that ships in the
plugin had to change: the root `plugin.json` (Agent Plugins 1.0) and `.claude-plugin/marketplace.json`
were already there. This change corrects the documents and `adapters/copilot/manifest.json`.

## Setup

- Copilot CLI `1.0.129` from npm, installed in a temporary folder on macOS.
- An empty `COPILOT_HOME` and `COPILOT_CACHE_HOME` for each case, with no GitHub token and no sign-in.
- Sessions ran with `COPILOT_OFFLINE=true` against a mock model on localhost that logged each request
  and answered with fixed text. No real model was called, so the run cost nothing.

## Results

| Check | Observed |
|---|---|
| `copilot plugin marketplace add nobrainer-tech/nobrainer-tech-flow` | Marketplace `nobrainer-tech` added |
| `copilot plugin install nobrainer-tech-flow@nobrainer-tech` | "Installed 19 skills", version 2.16.0 from the default branch (`6adf408`), enabled |
| The tag `v2.16.0` (`180c5a5`) from a temporary local marketplace | 19 skills, version 2.16.0, enabled |
| `copilot plugin update` and `copilot plugin uninstall` with `nobrainer-tech-flow@nobrainer-tech` | "already up to date"; after the uninstall the list no longer has the plugin |
| Skills in the session's system message | All 19, each marked as coming from a plugin |
| The mock model calls the client's `skill` tool with `nobrainer-tech-flow` | The next request carries the full text of the entry skill and its folder path |
| Flow's session bootstrap and MCP tools in the requests | Neither is present |
| `copilot mcp add --transport http nobrainer-tech-flow https://mcp.nobrainer.tech/mcp` | Server saved and listed as enabled; no tool of it was called |

`copilot plugin install nobrainer-tech/nobrainer-tech-flow` without a marketplace also works, but the
client calls that form deprecated, so the guide does not offer it.

## The Awesome Copilot intake checks

The blocking checks of [github/awesome-copilot](https://github.com/github/awesome-copilot) were run from
its commit `a76e5d4` on `v2.16.0`:

| Check | Result |
|---|---|
| Agent Plugins manifest | pass |
| Installation from a temporary marketplace | pass |
| Version match, tag and commit match | pass |
| Skill lint (`vally` 0.20.0) | **fail**: 11 of 19 skills |

The lint accepts only links that stay inside a skill's own folder. Those 11 skills link to a file of a
neighbouring skill 29 times, 14 of them to `nobrainer-tech-flow/references/delivery.md`. The links work
after a plugin install, because all skills are installed side by side. Flow would not pass that intake
as it is, and it is not listed there.

## Not checked

- A run with a real model: whether it picks Flow on its own, and how it follows the skills.
- `/nobrainer-tech-flow` typed in an interactive session. In `-p` mode the client passed it to the model
  as plain text.
- Linux and Windows, older Copilot CLI versions, and Copilot in VS Code or on GitHub.
