# Pi package skill selection — 2026-12-10

Question: does Flow's Pi extension respect a user's package filter for skills
(`"skills": []`, or a list of chosen skills), or does it load every skill anyway?

Before: `.pi/extensions/nobrainer-tech-skills.js` answered `resources_discover` with the
whole `skills/` directory. Pi adds the paths an extension returns there through
`extendResources` as temporary top-level resources, outside the package filters, so the
filter was undone as soon as the extensions were bound. `package.json` already declares
`skills/` in `pi.skills`, so the callback added nothing for a default package install.

What changed:

- The Pi extension registers only its `context` handler (the bootstrap); skills come only
  from the package manifest.
- `tests/test_adapters.py` requires exactly the `context` handler and `pi.skills` equal to
  `["./skills"]`.
- `docs/INSTALL.md`, `docs/COMPATIBILITY.md` and `adapters/pi/manifest.json` describe
  the manifest as the skill source and record the loader readback below.

## Scenarios (Pi `1.9.0` SDK, macOS, Node 26)

Pi's own `DefaultResourceLoader` and an in-memory `createAgentSession`, with an empty
temporary home folder and agent folder, so no installed skills or settings take part.
The agent folder's `settings.json` holds one package entry: a copy of the source tree.
Counted: skills after `loader.reload()`, after `session.bindExtensions()` (when
`resources_discover` runs) and after `session.reload()`. No model request.

| Package entry | Before the change (`1e5dd91`) | After the change |
|---|---|---|
| plain source (all skills) | 19, 19, 19 | 19, 19, 19 |
| `"skills": []` | 0, **19**, **19** | 0, 0, 0 |
| `"skills": ["skills/nobrainer-review"]` | 1, **19**, **19** | 1, 1, 1 |

19 is the 18 Flow skills plus the pinned `can-do` companion. No diagnostics in any run;
the extension loaded in every run.

A first run without the empty home folder also loaded 24 skills from the machine's own
`~/.agents/skills`, which Pi reads by default; that run was discarded as contaminated.

## Not checked

- No model request in a real Pi session, so the bootstrap on a live request is covered
  only by the adapter test, as before.
- Loading the extension alone (`extensions: [path]` without the package) no longer adds
  Flow's skills. Flow documents only the package channel for Pi, and
  `adapters/pi/manifest.json` names the package resources as the skill source.
- Pi versions other than `1.9.0`.
