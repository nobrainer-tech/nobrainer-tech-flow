# Three-state upgrade plan for copied installs — 2026-12-09

Question (issue #224): can a read-only plan tell an upstream change from a local edit in
a copied Flow install, so fewer files are false conflicts while every real conflict stays?

Changed skill: `nobrainer-tech-flow` (`scripts/upgrade_plan.py`, `references/tools.md`,
`references/daily-update.md`).

## Before

`install_skills.py --mode copy` compares the installed skill with the new source as one
tree (`existing_state`). Any difference, upstream or local, makes the whole skill a
`conflict` that the user replaces by hand after review.

## Change

`upgrade_plan.py --base B --installed I --new N` compares every file and folder of the
skills the base or new release ships, in the three states:

| Base, installed, new | Decision |
|---|---|
| installed equals new | current (not printed) |
| no `--base` given | `UNKNOWN` |
| installed equals base | `TAKE_UPSTREAM` (nothing local is lost) |
| neither release ships the file | `UNMANAGED` (left alone) |
| new equals base | `KEEP_LOCAL` |
| all three differ | `CONFLICT` |

It reads only: no write, delete or merge. Folders that no release ships, `__pycache__`,
`.DS_Store` and permission bits other than the executable bit are ignored. A linked
install and an unreadable folder are refused (exit 2): a folder that cannot be read
would otherwise look deleted upstream.

## Scenarios (`tests/test_upgrade_plan.py`)

| Fixture | Old preview | Plan |
|---|---|---|
| No difference | current | nothing to decide, exit 0 |
| Upstream change only (edit, add, delete) | conflict | 3 × `TAKE_UPSTREAM`, exit 0 |
| Local change only (edit, added note) | conflict | `KEEP_LOCAL`, `UNMANAGED`, exit 0 |
| Independent changes on both sides | conflict | `KEEP_LOCAL` + `TAKE_UPSTREAM` |
| Same file changed on both sides | conflict | `CONFLICT`, exit 1 |
| No trusted base | conflict | every changed file `UNKNOWN`, exit 1 |

Also covered: a local deletion of an upstream-changed file is a `CONFLICT`; a base from
another release never marks a local edit `TAKE_UPSTREAM`; the three trees are
byte-identical after a run; foreign skills, junk and permission bits are ignored; the
executable bit counts; a local folder where upstream adds a file, and a folder upstream
replaces while a local file lies under it, a new upstream file under a folder the copy
turned into a file or deleted, and a local file at a new skill's name, are a `CONFLICT` (Codex review of PR #263), while
a folder removed upstream with nothing local under it is taken; a linked install, an unreadable folder and a missing directory exit 2.

## Real upgrade, v2.15.4 copy to this branch

Base and installed copy from `git archive v2.15.4 skills`; one line appended to
`nobrainer-build/SKILL.md` and a `team-notes.md` added under `nobrainer-review/`.

- Old preview: 5 of 19 skill folders `conflict`.
- Plan (files and folders, this branch after merging `main` at 43c4445): 129 current,
  21 `TAKE_UPSTREAM`, 1 `KEEP_LOCAL`,
  1 `UNMANAGED`, 0 `CONFLICT`.
- After one more line appended to `nobrainer-review/SKILL.md` (changed upstream too):
  20 `TAKE_UPSTREAM`, 1 `CONFLICT`. The real conflict stays.

## Not measured

- Applying the plan: the tool only reports, and the installer still replaces a copy
  as a whole.
- Whether the given base is really the release the copy came from: the user asserts it.
  A wrong base can only produce extra `KEEP_LOCAL` or `CONFLICT`, as the fixture shows.
- A Windows copy (links and the executable bit behave differently there).
