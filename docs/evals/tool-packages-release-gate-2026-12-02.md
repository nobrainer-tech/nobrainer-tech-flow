# Tool packages current: versions and builds — 2026-12-02

The question: does the release check fail when a plugin, extension or package version
differs from the release version, or when a tool package that Flow claims to ship is
missing from the build? And what does a real OpenCode or Pi load show on this machine?

What changed:

- `scripts/check_tool_packages.py`: `versions` compares every source that
  `validate_skills.py` collects (root, Claude Code, Codex, Cursor and Kimi plugin
  manifests, the Claude marketplace, the Gemini extension, `package.json`, the npm
  lockfile and the skill's `VERSION`) with the release version (`--version`, else the
  `v*` tag on HEAD, else `package.json`). `packages` checks that each tool's files are
  in the channel Flow claims for it: the npm package (`npm pack --dry-run`, or the
  `files` list without npm), the plugin ZIP built by `build_plugin.py` in a temporary
  folder, or the tracked tree for Cursor and Kimi; every adapter manifest ships in npm
  and the ZIP, and every adapter has a package entry.
- `scripts/check_release_gates.py` runs both as gates `versions` and `packages`;
  `docs/RELEASING.md` step 0 and `docs/TESTING.md` name them.
- `docs/COMPATIBILITY.md`: the OpenCode 2.2.5 readback below.

## Method

`tests/test_tool_packages.py`: the checkout's own version passes; `--version 99.0.0`
fails and names the files; one stale Kimi manifest fails; every claimed package ships;
the `files`-list fallback agrees when npm is absent; removing the OpenCode plugin file
from the npm list fails and names OpenCode; every adapter has a package entry.
`tests/test_adapter_manifests.py` runs the gate script and sees both gates pass.

Real load check, OpenCode `2.2.5`, macOS, isolated `XDG_CONFIG_HOME`, `XDG_DATA_HOME`,
`XDG_CACHE_HOME` and `XDG_STATE_HOME`, no model request: `opencode debug config` read
the project `opencode.json` naming the checkout's
`.opencode/plugins/nobrainer-tech-skills.js`. `opencode api --standalone GET
/api/plugin` and `GET /api/skill` returned empty lists, also with the plugin linked
into the project's `.opencode/plugins/` and with an explicit `skills.paths`. The probe
started a background OpenCode service under the scratch folders; it was stopped and
the folders deleted.

Pi: the `pi` CLI is not installed on this machine; no new check.

Bot review of the first push found two gaps, each with a failing test first: only two
skills were checked, so a module dropped from npm (an `.npmignore` in one skill) still
passed; and an npm that exited with an error fell back to the `files` patterns and
passed. Now every skill of the portfolio (`validate_skills.py` suite and companions)
must be in npm and the ZIP, and a failing npm fails the gate; the `files` fallback is
only for a machine without npm.
The second review found that the npm CLI's own installer (`scripts/npm_install.py`,
started by `bin/nobrainer-tech-flow.mjs`) was not required; the gate now requires every
`bin` file and each `scripts/*.py` it starts.

## Results

TOOL_PACKAGES_RESULT: PASS (deterministic, 10 tests; gate script PASS on this checkout)
OPENCODE_LOAD_RESULT: NOT_LOADED on OpenCode 2.2.5; level stays `REPOSITORY_CHECKED`
PI_LOAD_RESULT: NOT_RUN (CLI not installed)

Follow-up: the OpenCode adapter targets the 1.x plugin and `skills.paths` format; it
needs a check against OpenCode 2's plugin and skill discovery before any level change.
