# DeepSeek Harness client adapter — 2026-12-03

The question: does Flow load in DeepSeek Harness (DSH) without changing the
portable skills, and what does the repository need to record before it can claim
that client?

## Baseline before the change

DSH is an Agent Skills consumer and already discovered Flow from the shared
`~/.agents/skills` root on this machine: DSH Desktop 0.2.2-rc.5 listed the
modules and the `can-do` companion in its skill catalog, and loading
`nobrainer-tech-flow` returned that skill's body. Nothing in the repository
recorded it: no adapter folder, no `--client dsh` destination, no row in
`docs/COMPATIBILITY.md`, and no gate that would notice the difference.

## What changed

- `adapters/dsh/manifest.json` and `adapters/dsh/README.md`: DSH's discovery
  roots (`<project>/.dsh/skills`, `<project>/.agents/skills`, `$DSH_HOME/skills`,
  `~/.agents/skills`), `bootstrap: none` because DSH has no `SessionStart` hook,
  Automation tasks as the scheduler, background jobs, and `UNKNOWN` compaction.
- `scripts/install_skills.py`: `--client dsh` resolves
  `$DSH_HOME/skills` (default `~/.dsh/skills`) and honours `DSH_HOME` with the
  same empty/relative rules as the other client variables.
- `scripts/check_tool_packages.py`: a `dsh` package entry, because every adapter
  must have one.
- `docs/COMPATIBILITY.md`, `docs/INSTALL.md`, `README.md`, `adapters/README.md`:
  the client record and the install path.
- `tests/test_adapter_manifests.py`: DSH joins the evidence-ceiling check.

## Method

Deterministic only: `python3 scripts/validate_skills.py --suite`,
`python3 tests/test_adapter_manifests.py`, `python3 -m unittest discover -s tests`
(895 tests), and `python3 scripts/check_tool_packages.py`. The installer was run
as a dry run with `--client dsh` to read the destination it resolves.

Client readback: DSH Desktop 0.2.2-rc.5 skill catalog on this machine, from the
shared `~/.agents/skills` root; explicit load of `nobrainer-tech-flow` returned
the canonical body. No model request was needed for that readback.

## Results

DSH_ADAPTER_RESULT: PASS (deterministic; manifest complete, gate PASS, suite PASS)
DSH_LOAD_RESULT: CLIENT_LOADED on DSH Desktop 0.2.2-rc.5 (skill catalog and
explicit load), from the shared agents root
DSH_RUNTIME_RESULT: NOT_VERIFIED (no clean-session routing run)
DSH_GUIDED_INSTALLER: NOT_WIRED (`install.py --client dsh`; its personalization
and guided-setup helpers model five clients)

Follow-up: wire the guided installer for DSH, then run one clean DSH session that
discovers Flow without pasting the body before any level above `CLIENT_LOADED`.
