# Installing nobrainer-tech-flow for OpenCode

Add the git-backed package to the global or project `opencode.json`: the `plugins`
array in OpenCode 2.x, the `plugin` array in OpenCode 1.x. One package serves both.

Use an immutable reviewed commit, not the moving default branch. Replace the
example ref only after the new commit passes the repository suite and its
public-clean/readback checks. For pre-merge review, use a local checkout and
explicit skills path instead.

```json
{
  "plugins": [
    "nobrainer-tech-flow@git+https://github.com/nobrainer-tech/nobrainer-tech-flow.git#NB_REVIEWED_COMMIT_SHA"
  ]
}
```

For OpenCode 1.x write `"plugin"` instead of `"plugins"`. In OpenCode 2.x a local
path entry must name a plugin directory, and this repository's root is not one, so
use the Git package (or the local installer below) rather than a path to a checkout.

`NB_REVIEWED_COMMIT_SHA` is an intentionally non-runnable placeholder. Replace
it with the full SHA of the exact reviewed release. Record that SHA in the
release notes; do not silently follow `main` or copy an older package pin.

Restart OpenCode, list native skills, and confirm `nobrainer-tech-flow` is present.
The adapter registers the canonical `skills/` directory (OpenCode 2.x: one skill
entry per `skills/*/SKILL.md`; a skill you installed under the same name keeps
precedence) and prepends the small shared `adapters/bootstrap.md` context to the
first user message of each model request, once. It does not copy skill bodies into
the prompt or add alternate skill trees. OpenCode 2.x applies the bootstrap to the
outgoing request only, so the stored session keeps the user's own text.

For a local checkout, either run `sh scripts/install.sh --client opencode` (no
Python needed; `scripts/install_skills.py --client opencode` installs the skills
alone) or configure the checkout's `skills/` directory as an OpenCode skills path.
See [the full installation guide](../docs/INSTALL.md).

The package ID is `nobrainer-tech-flow`. Existing
`nobrainer-tech-skills` registrations require the
[migration guide](../docs/MIGRATION_TO_FLOW.md) so old and new adapters do not
load together unnoticed.
