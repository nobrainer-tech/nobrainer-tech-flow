# Flow skills served through the MCP Skills extension — 2026-12-06

Question: can any MCP client that supports the Skills extension (`io.modelcontextprotocol/skills`,
beta, specified against protocol revision `2026-07-28`) load the Flow skills from the remote server,
byte for byte from the pinned release, and can openai/mcpfs mount them as files?

What changed (issue #203):

- `mcp/scripts/build-skills.ts` builds `mcp/src/generated/skills.json` from the commit pinned in
  `mcp/content/SOURCE.json`: every file of every skill, its `sha256:{hex}` digest and byte size.
  `npm run check:skills` (part of `npm test`) fails when the file differs from the release.
- `mcp/src/skills.ts` and `mcp/src/server.ts`: the server advertises the extension in its
  capabilities and answers `skills/list`, `skills/get` and `resources/read` of
  `skill://<skill>/<file>` on the `2026-07-28` path and the 2025-era fallback. mcpfs prefers
  `2026-07-28` and falls back to `2025-11-25`, so both paths serve the same skills.
- `mcp/src/rpcguard.ts`: unknown skill and skill-file URIs get fixed-text `-32602` answers.
- `.github/workflows/validate.yml`: job `mcpfs readback (Linux FUSE)` builds mcpfs at one pinned
  commit and runs `mcp/scripts/mcpfs-readback.sh` against the local server.
- `mcp/README.md`: a Skills section and "Use with mcpfs".

## Method

Deterministic checks only; no model runs, so no behavioral claim:

- AC01, AC02: `test/unit/skills.test.ts` recomputes every advertised digest and size from the
  served bytes; `test/protocol/skills.test.ts` compares the served `SKILL.md` of
  `nobrainer-tech-flow` with `git show <pinned commit>:skills/nobrainer-tech-flow/SKILL.md`.
- AC03: the existing MCP suite unchanged, plus the protocol test on both protocol paths.
- AC04: the CI job mounts the local server with mcpfs, compares the mounted `SKILL.md` with the
  release bytes (`cmp`) and runs `tools/start_flow_task --help`.

## Result

- Checked: see the pull request's Evidence section for the command and CI results on the head.
- Observed: none on the production endpoint. Deploying to `mcp.nobrainer.tech` is owner-gated,
  so the public server does not serve skills until the owner deploys.
- Unknown: behavior in other Skills-extension clients; the extension is beta and may change.
