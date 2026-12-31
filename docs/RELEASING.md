---
type: Runbook
title: Releasing nobrainer-tech-flow
description: Publish one version to every channel and read each one back.
tags: [release, distribution]
sources:
  - id: gates
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/scripts/check_release_gates.py
    title: Release gates
  - id: channels
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/scripts/check_release_channels.py
    title: Channel readback
  - id: export
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/scripts/export_native.py
    title: Claude directory export
  - id: edition
    resource: https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/scripts/directory_edition.py
    title: Claude directory edition rules
  - id: claude-submit
    resource: https://claude.com/docs/plugins/submit
    title: "Claude: submit a plugin to the directory"
  - id: openai-submit
    resource: https://developers.openai.com/plugins/deploy/submission
    title: "OpenAI: submit and publish a plugin"
  - id: mcp-registry
    resource: https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/github-actions.mdx
    title: "MCP Registry: publish from GitHub Actions"
status: stable
x-nb-classification: PUBLIC
---

# Releasing nobrainer-tech-flow

This repository is the one product to promote: stars, issues and links point here.
Every channel below carries the same version from the same tag, and its links
(homepage, repository, support) lead back here. A stable release is finished only
when each channel reads back that version, or the gap is reported:

0. Before tagging, run `python3 scripts/check_release_gates.py --release
   --behaviour-evidence <record>` (add `--base-ref vPREVIOUS` when the latest `v*` tag
   is not the previous release): the companion lock and hashes, can-do changed by
   additions only against the previous release, v1 to v2 migration and its idempotence,
   consent denials, the scripts on good and broken samples, scheduler deduplication
   (tidy lock and queue claims), a clean-home install, every plugin, extension and
   package version equal to the release version (`--version X.Y.Z` before the tag
   exists), every tool package and every skill Flow claims present in the npm package,
   the plugin ZIP or the tracked tree (`scripts/check_tool_packages.py`), and the recorded
   clean-client behaviour run. For a companion that was absent from the previous release,
   pass `--companion-baseline NAME=REF` with its verified upstream baseline. Any FAIL or
   NOT_RUN stops the release.
1. GitHub release from the annotated `vX.Y.Z` tag, with
   `nobrainer-tech-flow-X.Y.Z-plugin.zip` (`scripts/build_plugin.py`) and the
   `npm pack` tarball built from the merge commit; download each asset and compare its
   SHA-256 with the digest of that same file before upload.
2. npm: run the `Publish npm` workflow from the tag, then read back
   `npm view nobrainer-tech-flow version`. The registry can answer 404 for several
   minutes after a successful publish, so the workflow's readback waits up to 20 minutes.
   If it still fails with `PUBLISHED_NOT_YET_READABLE`, the version is published: inspect
   it with `npm view`, never publish it again; a rerun from the same tag skips the publish
   and repeats only the readback.
3. Claude Code, Codex and GitHub Copilot CLI marketplaces in this repository: they follow the
   default branch, so install `nobrainer-tech-flow@nobrainer-tech` in a throwaway profile of each
   client while `main` still equals the tag, and read back the version and the installed commit.
   Copilot CLI shows no commit: read the version and the 19 skills with `copilot plugin list`
   and `copilot skill list` under an empty `COPILOT_HOME`.
4. `nobrainer-tech/nobrainer-tech-flow-plugin` is the copy that the Claude directory scans;
   ChatGPT and Codex use this repository's marketplace and the release ZIP instead. The
   directory refuses scripts, programs and every other file outside Markdown, plain text,
   JSON, YAML and PNG, JPEG, GIF, WebP or ICO images from organizations it has not verified
   (`LOCAL_CODE_FILE_TYPE`, which refused `4eff9df` and `a0dab22`). A file without an
   extension may stay only as a license, a readme or `.gitignore`. It also refuses any file
   that starts with `#!` and any package-manager file, so that copy ships no script at all; git and npm
   installs keep every script. Export it from the downloaded release ZIP into a clean
   checkout of that repository, then publish the diff through a PR:

   ```bash
   python3 scripts/export_native.py nobrainer-tech-flow-X.Y.Z-plugin.zip \
     --tag vX.Y.Z --commit <tag commit> --copy ../nobrainer-tech-flow-plugin
   ```

   The exporter works as follows:
   - From the ZIP it keeps every `skills/` file of an allowed type, byte for byte. It leaves
     out `skills/*/scripts/`, and `nobrainer-tech-flow/SKILL.md` tells the agent what to do
     when a named script is absent. It also leaves out `skills/nobrainer-tech-flow/VERSION`;
     the copy's manifests carry the version. It also leaves out the maintainer-only files in
     `DIRECTORY_OMIT` (`scripts/verify_native_export.py`). No runtime step reads them.
     Today that is only `skills/can-do/references/sources.md`.
   - It applies the directory edition (`scripts/directory_edition.py`). The directory refused
     v2.15.1 for a module that drives websites in the user's signed-in browser sessions
     ("Resubmitting will not change that") and for text telling Claude to merge without
     asking. So the copy leaves out the whole `nobrainer-browser` module (17 modules) and
     rewrites the merge passages listed in `REWRITES`: every merge waits for the user's yes
     for that pull request, and unattended runs and routines never merge. Each rewrite must
     find its text exactly once, so changed canonical wording fails the export until
     `REWRITES` is updated. `EDITION_RULES` then refuses any no-ask wording or browser-session
     route left in the copy. GitHub, npm, the plugin ZIP and the MCP server keep the full
     product. The copy's README must disclose both differences before installation.
   - Since v2.15.3 the edition also never updates itself: the directory refused v2.15.2
     because Flow installed new releases on its own. `REPLACE_FILES` swaps
     `daily-update.md` whole, guarded by the SHA-256 of its reviewed canonical text, and
     `EDITION_RULES` refuses self-update steps and download-and-run text in the copy.
   - Also from the ZIP it takes `LICENSE`, `SECURITY.md`, `docs/CHAT_PLUGINS.md` and
     `docs/PRIVACY.md`, the two docs in their edition text: the directory refused v2.15.4
     because `docs/CHAT_PLUGINS.md` told the user to add the remote MCP server, which the
     copy does not declare. `EDITION_RULES` refuses the server's address, a custom-connector
     step and an MCP configuration anywhere in the copy.
   - It keeps the copy's own `README.md`, `.claude-plugin/icon.png` (no `icon`
     field), marketplace manifest, CI workflow and listing fields in
     `.claude-plugin/plugin.json`. It drops `AGENTS.md` and `CLAUDE.md`: the directory
     refuses agent instruction files (`CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`,
     `.claude/rules/`) from an unverified organization, which blocked v2.14.0 twice. Do
     not add them to the copy, even when a repository-wide rule asks for them.
   - It writes `SOURCE.json` and repins the copy's CI workflow: the one `ref: <sha>` line
     of its canonical verifier checkout becomes `--commit`. It refuses a workflow without
     exactly one such line. Before this, every release's first export failed CI until
     someone repinned it by hand.
   - Then it runs `scripts/verify_native_export.py`, which the copy's CI also runs from
     the tag. That verifier checks the type rule, refuses `#!`, package-manager and agent
     instruction files, requires every kept skill file to match the ZIP after the edition's
     rewrites, applies `EDITION_RULES`, and requires the
     workflow's `ref:` to equal the commit in `SOURCE.json`. It also refuses a copy with more
     than 500 KiB of text (`TEXT_BUDGET`, 512,000 bytes; every file except raster images).
     The directory accepts more only from a Verified organization, and it refused v2.15.0 at
     526,453 bytes. The refusal names the five largest skill files. To get under the limit,
     shorten skill text in this repository, or add a file to `DIRECTORY_OMIT` only when no
     runtime step reads it. Then cut a new release and export again; never hand-edit the copy.

   After the export PR is merged, publish the native plugin release that
   `check_release_channels.py` reads back. In the copy's checkout, on the merge commit:

   ```bash
   git tag -a vX.Y.Z -m "nobrainer-tech-flow X.Y.Z" && git push origin vX.Y.Z
   git archive --format=zip -o nobrainer-tech-flow-X.Y.Z-native.zip vX.Y.Z
   gh release create vX.Y.Z --repo nobrainer-tech/nobrainer-tech-flow-plugin \
     --title "Native NoBrainer.Tech Flow X.Y.Z" \
     nobrainer-tech-flow-X.Y.Z-native.zip nobrainer-tech-flow-X.Y.Z-plugin.zip
   ```

   The copy is the directory's snapshot of this release, not a second project to promote.
5. MCP server: pin its guidance cards to the new tag in a PR
   (`cd mcp && node scripts/build-content.ts --tag vX.Y.Z --pin`; when a quoted rule was
   reworded, update `content/cards.yaml` to the new text, then `npm test`). After the merge,
   deploy per [mcp/docs/DEPLOY.md](../mcp/docs/DEPLOY.md) and read back that `initialize`
   on https://mcp.nobrainer.tech/mcp reports `serverInfo.version` ending in `+flow.X.Y.Z`.
   Never deploy a tree with an older advisor snapshot than production serves. Then run the
   `Publish MCP Registry` workflow from the tag (or from `main` while it still carries the
   release): it publishes `mcp/server.json`, whose version is bumped with the other
   manifests, to the official MCP Registry as `io.github.nobrainer-tech/nobrainer-tech-flow`
   through GitHub OIDC.[^mcp-registry] It refuses to run until the live server serves the release.
6. Website changelog: add the `X.Y.Z` entry, written from `RELEASE-NOTES.md`, to
   `sources/flow/site/changelog/index.html` in the website repository and update its
   assembled copy in `www/flow/changelog/`. Follow the website deployment instructions to
   publish it to `public_html/flow/changelog/` and read it back at https://nobrainer.tech/flow/changelog/.
   Add any earlier version the page is missing.
7. Claude directory (claude.ai/directory/manage) picks up the native plugin repository's
   default branch.[^claude-submit] Its submission is owner-gated.
8. OpenAI plugin directory (platform.openai.com/plugins): the hosted MCP server's tools
   reach ChatGPT on their own after step 5 (the directory scans the server daily; the
   panel's Rescan does it at once), but skills and metadata change only with a new
   package version.[^openai-submit] Upload the release asset `nobrainer-tech-flow-X.Y.Z-plugin.zip` from
   step 1 (its SHA-256 matching) with "Upload new version" on the existing plugin, wait
   until every skill check passes, submit it for review and, once it reads Approved,
   publish it. Only one version can be in review at a time, and publishing replaces the
   live one. Submitting and publishing are the maintainer's clicks. Read back in the panel
   that the version reads `X.Y.Z`, `Published` and `Listed publicly`. OpenAI's
   update flow does not support a changed MCP server URL.[^openai-submit]

Finish with `python3 scripts/check_release_channels.py X.Y.Z --openai-published X.Y.Z`,
adding the flag only after the step 8 readback. It reads back the GitHub release, npm, the
native plugin release, the MCP server, its MCP Registry entry and the website changelog,
fails the OpenAI plugin directory until the flag names this version, and
fails when a pull request in this or the native plugin repository has been open for more
than a day: merge it, close it with a reason, or report it. It exits 1 on any FAIL. The release is done only when it prints no FAIL; a channel that
cannot be fixed yet goes into the handoff's `Not checked` with its reason, and the next
release adds the missed version too. Skipping a step because it is owner-gated, manual or
"separate" still leaves it a FAIL here.

[^claude-submit]: [Claude: submit a plugin to the directory](https://claude.com/docs/plugins/submit).

[^openai-submit]: [OpenAI: submit and publish a plugin](https://developers.openai.com/plugins/deploy/submission).

[^mcp-registry]: [MCP Registry: publish from GitHub Actions](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/github-actions.mdx).
