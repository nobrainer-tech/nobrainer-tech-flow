# OpenCode 2.x plugin load — 2026-12-11

The question: does an OpenCode 2.x user who installs Flow's Git package get Flow's
skills and the bootstrap, as an OpenCode 1.x user does, without breaking 1.x?

Before: OpenCode `2.2.5` refused `.opencode/plugins/nobrainer-tech-skills.js` with
`Plugin must export a default definition with an id and an effect or setup function`
and started the session without Flow. The default export was the 1.x plugin function.

What changed:

- `.opencode/plugins/nobrainer-tech-skills.js`: the default export is one object with
  `id`, `setup(ctx)` for OpenCode 2.x and `server()` for OpenCode 1.x (the shape
  OpenCode's own V1 migration guide gives for one package serving both). `setup`
  registers one skill entry per `skills/*/SKILL.md` through `ctx.skill.transform`,
  leaving a same-named skill the user installed in place, and prefixes the bootstrap
  to the first user message of each agent request through the `context` session hook.
  The 1.x hooks and the named `NoBrainerTechSkillsPlugin` export are unchanged.
- `.opencode/INSTALL.md`, `docs/INSTALL.md`: the 2.x `plugins` key next to the 1.x
  `plugin` key; a 2.x local path must name a plugin directory.
- `docs/COMPATIBILITY.md` and `adapters/opencode/manifest.json`: OpenCode moves to
  `CLIENT_LOADED` with the versions read back.

## Method

Deterministic: `tests/test_adapter_bootstrap_marker.py` drives the 1.x transform through
`server()` and the 2.x `setup()` against a fake context: every Flow skill registered
with a body and no frontmatter, a user's own `can-do` kept, one bootstrap for a plain
prompt and for prompts that name or quote `NOBRAINER_BOOTSTRAP_V1`, no second block on
a repeated hook, a text part added after a compaction, a later marker question left
as written, and a malformed request ignored. Both OpenCode cases fail on the previous
plugin file.

Client readback, macOS: isolated `HOME` and `XDG_*` folders, an OpenAI-compatible mock
model on localhost that logs every request body, no sign-in, the Git package entry
pinned to this change's commit.

| Client | Prompt | Load error | Agent request |
|---|---|---|---|
| OpenCode `2.2.5`, `plugins`, `run --standalone` | `hello` | none | one bootstrap, then the prompt; 19 Flow skills listed |
| OpenCode `2.2.5` | `What does NOBRAINER_BOOTSTRAP_V1 mean?` | none | one bootstrap, then the prompt; 19 Flow skills listed |
| OpenCode `2.2.5` with a user `can-do` in its skills folder | `hello` | none | one `can-do` entry, the user's; 19 Flow skill IDs |
| OpenCode `1.19.6`, `plugin` | `hello` | none | one bootstrap, then the prompt; 19 Flow skills listed |

The title request OpenCode sends besides the agent request carries no bootstrap.

## Results

OPENCODE_2_PLUGIN_RESULT: PASS (client readback, mock model)
OPENCODE_1_PLUGIN_RESULT: PASS (client readback, mock model)

Not checked: routing with a real model, OpenCode 1.x releases before the object form
(1.3 and older call every export; the named export registers first), compaction in a
live 2.x session, and OpenCode Desktop.
