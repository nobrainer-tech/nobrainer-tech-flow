# Task close and temporary files — 2026-12-02

The question: in tracker mode `files`, does closing a task archive its file and delete
the temporary paths registered when the task made them, exactly those paths, for good
(never a trash folder), and never anything unregistered or unsafe?

What changed:

- `nobrainer-tech-flow` `scripts/flow_tasks.py`: `new --title T [--dod ...] [--temp
  PATH]` creates `.nobrainer/tasks/<id>.md` (a queue item for `flow_queue.py`);
  `register <id> PATH...` records more temporary paths in `<id>.temp.json`;
  `close <id> [--dry-run]` deletes the recorded paths, moves the task file to
  `tasks/archive/` with `STATUS: DONE` and `CLOSED:`, and reads both back.
- Registration refuses, and close keeps with the reason, a path that is a filesystem
  root, the home folder, the repository or a folder above it, Git metadata, Flow state
  outside `.nobrainer/tmp/`, a path holding tracked files, or a folder holding a Git
  checkout (at any depth) with uncommitted work or commits no remote has. A symbolic
  link is removed, never followed; the folders above a path are resolved when it is
  registered, and a path whose folders above now point elsewhere is kept.
- `references/tools.md`, `references/worktrees.md` (Repository hygiene),
  `references/config.md`.

## Method

`tests/test_flow_tasks.py` runs against a temporary repository:

- a new task is a queue item with a DoD; `close --dry-run` changes nothing; `close`
  deletes the registered scratch folder and a path under `.nobrainer/tmp/`, keeps an
  unregistered folder and the repository's files, archives the task and takes it out
  of the queue;
- the repository, its parent, home, `.git`, `.nobrainer`, a tracked file and `/` cannot
  be registered, and a refused `new` leaves no task file;
- a link is removed while its target stays; a checkout that gained uncommitted work
  after registration is kept; a path already gone is reported;
- an unknown id exits 4 and a path-like id exits 2.

Bot review of the first push found two gaps, each reproduced by a failing test first:
a checkout nested inside a registered folder was deleted with its uncommitted file, and
a link in the folders above a registered path, retargeted before close, redirected the
delete to another folder. Both are kept now.

The second review found two more, again failing first: a registered folder inside
another checkout lost a file that became tracked and was edited after registration, and
a clone whose only new commit sat on a detached HEAD was deleted. Close now checks the
checkout a path lies in for tracked files, and counts commits reachable from HEAD.

The third review: a Git database kept outside a `.git` folder (`git init
--separate-git-dir <scratch>/git-data`) was deleted with its commits. Close now keeps any
folder holding a Git directory (by its HEAD, objects and refs, whatever its name), and
nothing in or around this repository's own Git directory can be registered. The test's
bare remote names its branch, so it no longer depends on the runner's default branch.

The fourth review: untracked files hidden by `status.showUntrackedFiles=no` and saved
stashes were missed. The check now forces `--untracked-files=all` and keeps a checkout
with any stash (test failing first).

The fifth review: a path inside another repository's separate Git directory (`git-data/
objects`) could still be registered. Any path with a Git directory above it is now Git
metadata and refused (same test, failing first).

## Results

TASK_CLOSE_RESULT: PASS (deterministic, 10 tests)

Not checked here: a real agent session that registers its temporary paths and closes
its task through this helper.
