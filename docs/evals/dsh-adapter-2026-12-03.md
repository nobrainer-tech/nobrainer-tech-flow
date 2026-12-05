# DeepSeek Harness client adapter — 2026-12-03

The question: does Flow load in DeepSeek Harness (DSH) without changing the
portable skills, and what does the repository need to record before it can claim
that client?

## Baseline before the change

DSH is an Agent Skills consumer. On this machine it already discovered a release
copy of Flow from the shared `~/.agents/skills` root, because someone had linked
that copy there by hand. That is context, not evidence about this source, and the
repository recorded nothing: no adapter folder, no `--client dsh` destination, no
row in `docs/COMPATIBILITY.md`, and no gate that would notice a regression.

## What changed

- `adapters/dsh/manifest.json` and `adapters/dsh/README.md`: DSH's discovery
  roots (`<project>/.dsh/skills`, `<project>/.agents/skills`, `$DSH_HOME/skills`,
  `~/.agents/skills`), `bootstrap: none` because DSH has no `SessionStart` hook,
  Automation tasks as the scheduler, background jobs, and `UNKNOWN` compaction.
  `adapters/dsh/explainer.html` is the one-page version of the same facts.
- `scripts/install_skills.py`: `--client dsh` resolves `$DSH_HOME/skills`
  (default `~/.dsh/skills`) and honours `DSH_HOME` with the same empty/relative
  rules as the other client variables.
- `scripts/check_tool_packages.py`: a `dsh` package entry, because every adapter
  must have one.
- `docs/COMPATIBILITY.md`, `docs/INSTALL.md`, `README.md`, `adapters/README.md`:
  the client record and the install path.
- `tests/test_adapter_manifests.py`: DSH joins the evidence-ceiling check.

## Method

Deterministic gates: `python3 scripts/validate_skills.py --suite`,
`python3 tests/test_adapter_manifests.py`,
`python3 -m unittest discover -s tests` (895 tests), and
`python3 scripts/check_tool_packages.py`. Installer dry run first, then the real
install for the readback below.

Client readback of **this checkout**, not of another artifact:

1. `python3 scripts/install_skills.py --client dsh --apply` linked 19 skills from
   this checkout into `~/.dsh/skills`; `readlink ~/.dsh/skills/nobrainer-tech-flow`
   resolved to `skills/nobrainer-tech-flow` in this repository.
2. DSH Desktop 0.2.2-rc.5 watches that root at discovery rank 400. Loading
   `nobrainer-tech-flow` through its `skill` tool returned the body of this
   checkout's 2.14.0 release (the version carrying `can-do`, config, tools and
   init references), not the earlier release copy from `~/.agents/skills`.

The install is left in place on this machine. `install_skills.py` has no undo;
`adapters/dsh/README.md` gives the command that deletes only this checkout's links.

## Results

DSH_ADAPTER_RESULT: PASS (deterministic; manifest complete, package entry present,
eval coverage and release gates PASS, suite PASS)
DSH_LOAD_RESULT: CLIENT_LOADED on DSH Desktop 0.2.2-rc.5 for this checkout,
installed with `--client dsh` and discovered at `$DSH_HOME/skills`
DSH_RUNTIME_RESULT: NOT_VERIFIED (no clean-session routing run)
DSH_GUIDED_INSTALLER: NOT_WIRED (`install.py --client dsh`; its personalization
and guided-setup helpers model five clients)

Follow-up: wire the guided installer for DSH, then run one clean DSH session that
discovers Flow without pasting the body before any level above `CLIENT_LOADED`.
