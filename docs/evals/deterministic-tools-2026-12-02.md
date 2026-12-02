# Deterministic tools and guard gates — 2026-12-02

The question: can the rules that have no exceptions (which task is next, whether the
DoD passes on this commit, which worktrees may go, what evidence exists, whether a
wiki is OKF-conformant, whether a commit or a gated action may run) be decided by
programs instead of by the model, and does each program refuse a deliberately broken
sample?

What changed:

- `nobrainer-tech-flow` scripts: `flow_queue.py`, `flow_dod.py`, `flow_worktrees.py`,
  `flow_evidence.py`, and `flow_gates.py` (commit guard, consent gate, compaction
  state) called from the existing opt-in `flow_guard.py` hooks; `references/tools.md`
  documents them and the rule "a step done the same way three times becomes a script".
- `nobrainer-wiki`: `scripts/check_okf.py`, with conformance apart from quality; the
  tidy audit starts with it.

## Method

`tests/test_flow_tools.py`, each tool on a good and a broken sample:

| Tool | Good sample | Broken sample |
|---|---|---|
| Evidence | exit 0 recorded against `HEAD` | exit 3 recorded; the report never pre-fills `done` |
| DoD | two command items pass -> `PASS`, keyed by `HEAD` | a failing command -> `FAIL`; no DoD -> `BLOCKED`; untrusted author -> `UNTRUSTED`; manual item -> `NEEDS_MANUAL`; dirty tree -> `DIRTY_TREE`; new commit -> `STALE` |
| Queue | P0 before P3, claim prevents a second pick, files mode skips blocked and complete | only blocked and DoD-less issues -> exit 4 `QUEUE_EMPTY`, `WRITE_DOD_FIRST` listed |
| Worktrees | merged clean task worktree removed with its branch | dirty, unpushed and idle worktrees kept; preview removes nothing |
| Commit guard | ordinary staged change passes | staged `.nobrainer/goal.md` and a credential-shaped line denied |
| Consent gate | no v2 config -> no gate; recorded consent -> allowed | merge, issue, push to base and remote delete denied without consent, through the installed `flow_guard.py pre-tool` entry point |
| Compaction | v2 project: the session hook adds branch, tracker and `issue-12 PASS` | startup (not compaction) adds nothing |
| OKF | conformant wiki exits 0; dangling link and orphan reported as quality only | log frontmatter, wrong order, nested index frontmatter, bad entry form, broken YAML -> exit 1 |

Existing gates: `tests/test_flow_guard.py` and `tests/test_install_guards.py` (hooks
still fail open; install unchanged).

## Results

DETERMINISTIC_TOOLS_RESULT: PASS (14 tests, deterministic)

Not checked here: a live Claude Code session with the guards installed hitting the
consent gate, and `flow_dod.py --issue` against the real GitHub API (the trust rule is
covered with a synthetic source).
