#!/usr/bin/env python3
"""Does the worktree start check notice that a required commit is missing from the base?

Local Git only: a bare remote and two clones in a temporary folder, no network and
no model. For each scenario it prints whether the facts that `references/worktrees.md`
step 4 asks to verify hold, then the ancestry of the one commit the task names.
Exit 1 when an observed result differs from the expected one.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ENV = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], env=ENV, capture_output=True, text=True)


def git(cwd: Path, *args: str) -> str:
    result = run(cwd, *args)
    if result.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout.strip()


def commit(cwd: Path, name: str, content: str) -> str:
    (cwd / name).write_text(content, encoding="utf-8")
    git(cwd, "add", name)
    git(cwd, "commit", "-q", "-m", f"Add {name}")
    return git(cwd, "rev-parse", "HEAD")


def snapshot(cwd: Path) -> tuple[str, str, str]:
    """HEAD, every branch and the dirty state, to prove the checkout was not touched."""
    return (git(cwd, "symbolic-ref", "HEAD"),
            git(cwd, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"),
            git(cwd, "status", "--porcelain"))


def step_four_passes(original: Path, tree: Path, branch: str, base: str) -> bool:
    listed = git(original, "worktree", "list", "--porcelain")
    return (str(tree.resolve()) in listed and git(tree, "branch", "--show-current") == branch
            and git(tree, "rev-parse", "HEAD") == base and not git(tree, "status", "--porcelain"))


def check(original: Path, tree: Path, name: str, base: str, required: str | None,
          expected: int | None) -> bool:
    before, branch = snapshot(original), tree.name
    git(original, "worktree", "add", "-q", "--no-track", "-b", branch, str(tree), base)
    passes = step_four_passes(original, tree, branch, base)
    code = run(tree, "merge-base", "--is-ancestor", required, "HEAD").returncode if required else None
    git(original, "worktree", "remove", str(tree))
    git(original, "branch", "-q", "-D", branch)
    untouched = snapshot(original) == before
    ok = passes and code == expected and untouched
    meaning = {None: "nothing to check", 0: "contained", 1: "missing"}.get(code, "unknown")
    print(f"{'ok  ' if ok else 'FAIL'} {name}\n"
          f"     base {base[:12]}  required {required[:12] if required else 'none named'}\n"
          f"     step 4: {'passes' if passes else 'fails'}  ancestry exit: {code} ({meaning})"
          f"  original unchanged: {untouched}")
    return ok


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="worktree-base-") as folder:
        root = Path(folder)
        remote, original, other = root / "remote.git", root / "original", root / "other"
        git(root, "init", "-q", "--bare", "-b", "main", str(remote))
        git(root, "clone", "-q", str(remote), str(original))
        git(original, "switch", "-q", "-C", "main")
        published = commit(original, "app.txt", "one\n")
        git(original, "push", "-q", "-u", "origin", "main")

        # A plan that exists only on a local branch, and an unrelated local commit on main.
        git(original, "switch", "-q", "-c", "plan")
        plan = commit(original, "PLAN.md", "approved contract\n")
        git(original, "switch", "-q", "main")
        commit(original, "notes.txt", "private note\n")
        # The remote moves on, so local main and origin/main diverge; the checkout is dirty.
        git(root, "clone", "-q", str(remote), str(other))
        commit(other, "app.txt", "two\n")
        git(other, "push", "-q", "origin", "main")
        (original / "app.txt").write_text("unsaved edit\n", encoding="utf-8")
        git(original, "fetch", "-q", "origin")
        fresh = git(original, "rev-parse", "origin/main")

        results = [
            check(original, root / "t1", "1 new task, only unrelated local commits", fresh, None, None),
            check(original, root / "t2", "2 resumed task, plan only on a local branch", fresh, plan, 1),
            check(original, root / "t3a", "3a required commit already in the base", fresh, published, 0),
            check(original, root / "t3b", "3b owner chose the plan branch as base", plan, plan, 0),
            check(original, root / "t4", "4 required commit unknown to this clone", fresh, "f" * 40, 128),
        ]

        # A squash merge puts the plan's content in the base under another commit.
        git(other, "fetch", "-q", str(original), "plan")
        git(other, "merge", "-q", "--squash", "FETCH_HEAD")
        git(other, "commit", "-q", "-m", "Squash the plan")
        git(other, "push", "-q", "origin", "main")
        git(original, "fetch", "-q", "origin")
        squashed = git(original, "rev-parse", "origin/main")
        results.append(check(original, root / "t5", "5 plan squash-merged into the base", squashed, plan, 1))
        same = run(original, "diff", "--quiet", plan, squashed, "--", "PLAN.md").returncode == 0
        print(f"     PLAN.md identical in the base: {same}")
        results.append(same)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
