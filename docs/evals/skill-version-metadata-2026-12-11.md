# Version metadata in a copied SKILL.md — 2026-12-11

The question: when one Flow skill is copied somewhere without its plugin manifest,
can the copy say which Flow release it came from, and do clients still discover it?
The Agent Skills specification allows an optional `metadata` map of string keys to
string values in the frontmatter (example: `version: "1.0"`), and Spec Kit can add an
optional `metadata.version` to the skills it generates. Flow's portable contract allows only
`name` and `description` (`scripts/validate_skills.py`), so this experiment marks a
published copy only and changes no source file.

## Method

One skill, `nobrainer-build` from release `2.15.5`, in four detached copies (no
manifest, no other Flow file):

| Copy | Frontmatter | Body |
|---|---|---|
| plain | `name`, `description` | release |
| marked | plus `metadata: {source: nobrainer-tech-flow, version: "2.15.5"}` | release |
| edited | as marked | one line added by hand |
| numeric | plus `metadata.version: 2.16`, unquoted | release |

Clients, macOS, each copy on its own, no sign-in, nothing installed on the machine:

- Codex CLI `0.174.0`: the copy in `$HOME/.agents/skills/` of an empty `HOME` and
  `CODEX_HOME`; `codex app-server` asked `skills/list` with `forceReload` (no model
  call). Read: whether the skill is listed, enabled, and any load error.
- Claude Code `2.1.341`: the copy in a scratch project's `.claude/skills/`, empty `HOME`
  and `CLAUDE_CONFIG_DIR`, `claude -p "hello"` against a local mock of the Messages API
  that logs each request. Read: the skill line the model receives.

Readback of the label: a YAML parser on the frontmatter. Readback of the content: the
copy's Git blob hash compared with `skills/nobrainer-build/SKILL.md` at every `v2.*`
release tag.

## Results

| Copy | Codex `skills/list` | Claude Code skill line | `metadata.version` read | Release tags with this exact file |
|---|---|---|---|---|
| plain | listed, enabled, 0 errors | listed | none | `v2.15.0` … `v2.15.5` |
| marked | listed, enabled, 0 errors | listed, same bytes as plain | `"2.15.5"` (string) | none |
| edited | listed, enabled, 0 errors | listed, same bytes as plain | `"2.15.5"` (string) | none |
| numeric | listed, enabled, 0 errors | listed, same bytes as plain | `2.16` (float) | none |

Observed:

- Discovery: neither client rejected or changed the skill for the `metadata` block.
  The model sees the same name and description in all four cases; no request carried
  the version, so the label is visible only to whoever reads the file.
- The hand-edited copy still claims `2.15.5`. Only the content comparison shows that
  it is no release's file.
- The plain copy needs no label: its content matches six release tags, so a
  content comparison narrows it to `2.15.0`–`2.15.5` and proves it unedited.
- Marking a copy changes its bytes, so a marked copy no longer matches any release
  file unless the comparison first strips the label.
- An unquoted value is not a string: `2.16` reads as a float, and `2.10` would read
  as `2.1`. The specification asks for string values; both clients accepted it anyway.

SKILL_VERSION_METADATA_RESULT: NOT_ADOPTED

## Decision

Flow does not add `metadata.version` to its skills or published copies. The label
cannot prove what a client loaded, keeps its value after a manual edit, and breaks the
one check that can prove a copy unedited: comparing its content with a release.
To diagnose a detached copy, compare its files with the release it may come from
(`skills/nobrainer-tech-flow/scripts/upgrade_plan.py` already does this per file when
given the release as `--base`). The portable frontmatter contract stays `name` and
`description`. If a client ever needs the label, the value must be quoted, the key
should be specific to Flow, and a content comparison must strip it first.

Not checked: other clients (Gemini CLI, OpenCode, Cursor, Copilot), Claude Code plugin
and Codex plugin installs (only bare skill folders), invoking the skill with a real
model, and a strict Agent Skills validator on the numeric case.
