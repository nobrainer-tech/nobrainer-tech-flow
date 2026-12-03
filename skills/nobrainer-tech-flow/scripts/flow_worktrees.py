#!/usr/bin/env python3
"""List linked worktrees and remove only the ones whose work is safely merged.

`prune` is a preview until `--apply`. A worktree is removable when it is clean (no
changes, no untracked files), its branch has no commits missing from the base branch's
remote (`origin/<base>` contains its HEAD), or, with `--gh`, its pull request is merged
and the PR's head commit equals the worktree's HEAD (squash merges). Removal uses
`git worktree remove` (never `--force`), then deletes the local branch with `git branch
-d` and runs `git worktree prune`. Dirty, unpushed, detached or locked worktrees, and the
main checkout, are only reported, and so is any worktree outside `.claude/worktrees/`
unless `--any-location` is given. A worktree holding ignored files other than
regenerable caches and builds (a local notes file, say) is only reported, because
`git worktree remove` deletes ignored files. With `--gh`, the PR must target the
requested base and its merge commit must be on the fetched `origin/<base>`. A worktree at exactly the base tip (a new task with
no commits yet) is kept, and so is one that a running process still uses (checked with
`lsof`; when that check cannot run, the worktree is kept). Nothing is moved to a trash folder.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check)


TASK_FOLDER = ".claude/worktrees"


def worktrees(repo: Path) -> list[dict]:
    blocks, current = [], {}
    for line in git(repo, "worktree", "list", "--porcelain").stdout.splitlines() + [""]:
        if not line:
            if current:
                blocks.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value or True
    return blocks


def active_writer(path: Path) -> str | None:
    """A reason when a process may still use PATH, else None. Unknown counts as in use."""
    try:
        done = subprocess.run(["lsof", "-t", "+D", str(path)], capture_output=True, text=True,
                              timeout=30, check=False)
    except FileNotFoundError:
        return "cannot check for running processes (lsof is missing)"
    except subprocess.TimeoutExpired:
        return "process check timed out"
    pids = [pid for pid in done.stdout.split() if pid.isdigit()]
    return f"in use by process {', '.join(pids[:3])}" if pids else None


def merged_pr_head(repo: Path, branch: str, base: str) -> str | None:
    """The head of a PR from BRANCH merged into BASE whose merge commit is on origin/BASE."""
    done = subprocess.run(["gh", "pr", "list", "--state", "merged", "--head", branch, "--base", base, "--json",
                           "headRefOid,baseRefName,mergeCommit", "--limit", "5"], cwd=repo, capture_output=True,
                          text=True, check=False)
    if done.returncode != 0:
        return None
    for pr in json.loads(done.stdout or "[]"):
        merge = (pr.get("mergeCommit") or {}).get("oid")
        if pr.get("baseRefName") != base or not merge:
            continue
        if git(repo, "merge-base", "--is-ancestor", merge, f"origin/{base}", check=False).returncode == 0:
            return pr["headRefOid"]
    return None


# Ignored folders that a build or install recreates; anything else ignored is kept.
REGENERABLE = {"node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", ".ruff_cache",
               ".tox", "dist", "build", ".next", ".turbo", "target", "coverage", ".cache", ".gradle", ".DS_Store"}


def ignored_keepers(path: Path) -> list[str]:
    """Ignored files a removal would delete that are not regenerable caches or builds."""
    done = git(path, "status", "--porcelain", "--ignored=matching", "--untracked-files=all", check=False)
    found = [line[3:].strip('"') for line in done.stdout.splitlines() if line.startswith("!! ")]
    return [name for name in found if not (set(name.rstrip("/").split("/")) & REGENERABLE or name.endswith(".pyc"))]


def classify(repo: Path, tree: dict, base: str, use_gh: bool, any_location: bool = False) -> tuple[str, str]:
    path = Path(tree["worktree"])
    if path.resolve() == repo.resolve():
        return "KEEP", "main checkout"
    task_root = (repo / TASK_FOLDER).resolve()
    if not any_location and task_root not in path.resolve().parents:
        return "REPORT", f"outside {TASK_FOLDER}/ (another tool's; use --any-location)"
    if "locked" in tree:
        return "KEEP", "locked"
    if "branch" not in tree:
        return "REPORT", "detached HEAD"
    if not path.exists():
        return "REPORT", "folder is missing (git worktree prune will clear it)"
    if git(path, "status", "--porcelain", "--untracked-files=all").stdout.strip():
        return "REPORT", "uncommitted or untracked changes"
    keepers = ignored_keepers(path)
    if keepers:  # git worktree remove deletes ignored files without asking
        return "REPORT", f"ignored files removal would delete: {', '.join(keepers[:3])}"
    head = tree["HEAD"]
    tip = git(repo, "rev-parse", f"origin/{base}", check=False).stdout.strip()
    if head == tip:
        return "REPORT", f"no commits beyond origin/{base} (new or idle task)"
    if git(repo, "merge-base", "--is-ancestor", head, f"origin/{base}", check=False).returncode == 0:
        return "REMOVE", f"merged into origin/{base}"
    branch = tree["branch"].removeprefix("refs/heads/")
    if use_gh and merged_pr_head(repo, branch, base) == head:
        return "REMOVE", f"pull request merged into origin/{base} at this exact head"
    upstream = git(path, "rev-parse", "--abbrev-ref", "@{upstream}", check=False)
    if upstream.returncode == 0 and not git(path, "rev-list", "@{upstream}..HEAD").stdout.strip():
        return "REPORT", "pushed, not merged yet"
    return "REPORT", "unpushed commits"


def prune(repo: Path, base: str, apply: bool, use_gh: bool, any_location: bool = False) -> list[dict]:
    git(repo, "fetch", "--quiet", "origin", base, check=False)
    results = []
    for tree in worktrees(repo):
        action, reason = classify(repo, tree, base, use_gh, any_location)
        if action == "REMOVE":
            busy = active_writer(Path(tree["worktree"]))
            if busy:
                action, reason = "REPORT", f"{reason}, but {busy}"
        entry = {"path": tree["worktree"], "branch": str(tree.get("branch", "")).removeprefix("refs/heads/"),
                 "action": action, "reason": reason}
        if action == "REMOVE" and apply:
            removed = git(repo, "worktree", "remove", tree["worktree"], check=False)
            if removed.returncode != 0:
                entry.update(action="REPORT", reason=f"git worktree remove refused: {removed.stderr.strip()}")
            else:
                branch_delete = git(repo, "branch", "-d", entry["branch"], check=False)
                if branch_delete.returncode != 0:
                    # -d refuses a squash-merged branch; keep it rather than force it.
                    entry["branch_kept"] = branch_delete.stderr.strip()
                entry["action"] = "REMOVED"
        results.append(entry)
    if apply:
        git(repo, "worktree", "prune", check=False)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("prune")
    cmd.add_argument("--base", default="main")
    cmd.add_argument("--apply", action="store_true", help="remove the worktrees marked REMOVE")
    cmd.add_argument("--gh", action="store_true", help="also accept a merged PR at the exact head (squash merges)")
    cmd.add_argument("--any-location", action="store_true", help="also consider worktrees outside .claude/worktrees/")
    args = parser.parse_args(argv)
    top = git(args.cwd, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
    if top.returncode != 0:
        print("WORKTREES_ERROR: not a Git repository", file=sys.stderr)
        return 2
    common = Path(top.stdout.strip())
    repo = common.parent if common.name == ".git" else args.cwd
    for entry in prune(repo, args.base, args.apply, args.gh, args.any_location):
        extra = f" (branch kept: {entry['branch_kept']})" if entry.get("branch_kept") else ""
        print(f"{entry['action']:8} {entry['path']} [{entry['branch'] or 'detached'}] {entry['reason']}{extra}")
    if not args.apply:
        print("PREVIEW: nothing removed; rerun with --apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
