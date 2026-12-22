#!/usr/bin/env python3
"""Task files for tracker mode `files`: create, register temporary paths, close.

A task is `.nobrainer/tasks/<id>.md` in the main checkout (never in Git). Temporary
paths a task creates (scratch folders, test databases, build snapshots) are registered
with it: `new --temp PATH` or `register <id> PATH`. `new` also adds the definition-of-done
items of every installed role pack (`flow_packs.py dod`). `close <id>` deletes exactly those
recorded paths, for good (no Trash), moves the task file to `.nobrainer/tasks/archive/`
with `STATUS: DONE`, and reads both back. Nothing unregistered is ever deleted, and a
registered path is kept, with the reason, when it is the repository, a folder above it,
the home folder, Git metadata, Flow's own state, holds tracked files, or is a worktree
with uncommitted work. When the archive already holds a record of the same id, `close`
stops before deleting anything. `close --dry-run` shows the plan and changes nothing.
Exit codes: 0 done, 2 error, 4 no such task.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_config import main_checkout, state_dir, write_atomic  # noqa: E402
import flow_packs  # noqa: E402

TASK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
STATUS_LINE = re.compile(r"^STATUS:.*$", re.M)


class TaskError(ValueError):
    """The request cannot be carried out safely."""


def tasks_dir(cwd: Path) -> Path:
    return state_dir(cwd) / "tasks"


def task_paths(cwd: Path, task_id: str) -> tuple[Path, Path]:
    if not TASK_ID.match(task_id):
        raise TaskError(f"invalid task id {task_id!r}")
    folder = tasks_dir(cwd)
    return folder / f"{task_id}.md", folder / f"{task_id}.temp.json"


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slug(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return words[:48].rstrip("-") or "task"


def protected_reason(path: Path, cwd: Path) -> str | None:
    """Why PATH must never be deleted as a task's temporary path, or None."""
    repo = main_checkout(cwd).resolve()
    target = Path(os.path.abspath(path))
    # Resolve the folders above it but not the path itself: a link is removed, never followed.
    real = Path(os.path.realpath(target.parent)) / target.name
    home = Path.home().resolve()
    if real == Path(real.anchor) or real == home or real in home.parents:
        return "a filesystem root or the home folder"
    if real == repo or real in repo.parents:
        return "the repository or a folder above it"
    state = state_dir(cwd).resolve()
    if (real == state or state in real.parents) and (state / "tmp") not in real.parents:
        return "Flow's own state (only paths under .nobrainer/tmp/ may be registered)"
    common = subprocess.run(["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True, check=False).stdout.strip()
    gitdir = Path(common).resolve() if common else repo / ".git"
    if ".git" in real.parts or real == gitdir or gitdir in real.parents or real in gitdir.parents:
        return "Git metadata"
    if any(is_git_dir(folder) for folder in real.parents):  # inside any repository's Git data
        return "Git metadata"
    if not target.exists() and not target.is_symlink():
        return None
    folder = real if target.is_dir() and not target.is_symlink() else real.parent
    owner = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True,
                           text=True, check=False).stdout.strip()  # the checkout it lies in, if any
    if owner and Path(owner).resolve() != real:
        listed = subprocess.run(["git", "-C", owner, "ls-files", "--", str(real.relative_to(Path(owner).resolve()))],
                                capture_output=True, text=True, check=False)
        if listed.stdout.strip():
            return f"it holds files tracked by Git in {owner}"
    if target.is_dir() and not target.is_symlink():
        for folder, names, _ in os.walk(target):  # links are not followed
            if is_git_dir(Path(folder)):  # a repository's database, whatever the folder is called
                return f"a Git directory in {folder}"
            if ".git" in names or os.path.lexists(os.path.join(folder, ".git")):
                names[:] = [name for name in names if name != ".git"]
                work = unsaved_work(Path(folder))
                if work:
                    return f"{work} in {folder}"
    return None


def is_git_dir(folder: Path) -> bool:
    return (folder / "HEAD").is_file() and (folder / "objects").is_dir() and (folder / "refs").is_dir()


def unsaved_work(checkout: Path) -> str | None:
    """Uncommitted or untracked changes, saved stashes, or commits no remote has (only when
    the checkout has a remote). User settings that hide files do not apply."""
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True, check=False)
    status = git("status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none")
    if status.returncode != 0 or status.stdout.strip():
        return "a Git checkout with uncommitted work"
    if git("stash", "list").stdout.strip():
        return "a Git checkout with saved stashes"
    if git("remote").stdout.strip() and git("log", "HEAD", "--branches", "--not", "--remotes", "--oneline").stdout.strip():
        return "a Git checkout with commits no remote has"
    return None


def pinned(raw: str) -> str:
    """PATH with the folders above it resolved, so a later link change cannot redirect it."""
    target = os.path.abspath(Path(raw).expanduser())
    return os.path.join(os.path.realpath(os.path.dirname(target)), os.path.basename(target))


def read_registry(path: Path) -> dict:
    if not path.exists():
        return {"paths": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("paths"), list):
        raise TaskError(f"{path.name} is not a task registry")
    return data


def register(cwd: Path, task_id: str, paths: list[str]) -> list[str]:
    task, registry_path = task_paths(cwd, task_id)
    if not task.exists():
        raise FileNotFoundError(task_id)
    registry = read_registry(registry_path)
    for raw in paths:
        target = pinned(raw)
        reason = protected_reason(Path(target), cwd)
        if reason:
            raise TaskError(f"refusing to register {target}: {reason}")
        if target not in registry["paths"]:
            registry["paths"].append(target)
    write_atomic(registry_path, json.dumps(registry, indent=2) + "\n")
    return registry["paths"]


def new(cwd: Path, title: str, priority: str, dod: list[str], temp: list[str]) -> str:
    packs, problems = flow_packs.discover(cwd)
    if problems:  # a broken pack would drop its checks from the DoD without a word
        raise TaskError("fix or remove the role pack first: " + "; ".join(problems))
    folder = tasks_dir(cwd)
    stem = f"{datetime.now(timezone.utc):%Y%m%d}-{slug(title)}"
    task_id, number = stem, 1
    while (folder / f"{task_id}.md").exists() or (folder / "archive" / f"{task_id}.md").exists():
        number += 1
        task_id = f"{stem}-{number}"
    lines = [f"# {title.strip()}", "", "STATUS: OPEN", f"PRIORITY: {priority}", f"CREATED: {now()}", "", "## DoD"]
    lines += [f"- [ ] {item}" for item in dod] + flow_packs.dod_lines(packs) \
        or ["<!-- one checkable item per line: - [ ] text `$ command` -->"]
    folder.mkdir(parents=True, exist_ok=True)
    write_atomic(folder / f"{task_id}.md", "\n".join(lines) + "\n")
    if temp:
        try:
            register(cwd, task_id, temp)
        except TaskError:
            (folder / f"{task_id}.md").unlink()
            raise
    return task_id


def remove(target: Path) -> None:
    """Delete one recorded path for good; a symbolic link is removed, never followed."""
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)


def close(cwd: Path, task_id: str, dry_run: bool) -> dict:
    task, registry_path = task_paths(cwd, task_id)
    if not task.exists():
        raise FileNotFoundError(task_id)
    registry = read_registry(registry_path)
    # An earlier record in the archive slot is never overwritten, and nothing is deleted first.
    archive = tasks_dir(cwd) / "archive"
    for slot in (archive / task.name, archive / registry_path.name):
        if os.path.lexists(slot):
            raise TaskError(f"archive slot taken by an earlier record: {slot}; nothing deleted or moved")
    plan = []
    for raw in registry["paths"]:
        target = Path(raw)
        if not target.exists() and not target.is_symlink():
            plan.append({"path": raw, "action": "ALREADY_GONE"})
            continue
        reason = protected_reason(target, cwd)
        if not reason and pinned(raw) != raw:
            reason = "a folder above it now points elsewhere than when it was registered"
        plan.append({"path": raw, "action": "KEEP", "reason": reason} if reason else {"path": raw, "action": "DELETE"})
    result = {"task": task_id, "paths": plan, "archived": None, "dry_run": dry_run}
    if dry_run:
        return result
    for entry in plan:
        if entry["action"] == "DELETE":
            try:
                remove(Path(entry["path"]))
                entry["action"] = "DELETED"
            except OSError as exc:
                entry.update(action="KEEP", reason=f"could not delete: {exc.strerror or exc}")
    archive.mkdir(parents=True, exist_ok=True)
    text = task.read_text(encoding="utf-8")
    text = STATUS_LINE.sub("STATUS: DONE", text, count=1) if STATUS_LINE.search(text) else text + "\nSTATUS: DONE\n"
    text = text.rstrip("\n") + f"\nCLOSED: {now()}\n"
    target = archive / task.name
    write_atomic(target, text)
    registry["closed"] = {"at": now(), "paths": plan}
    write_atomic(archive / registry_path.name, json.dumps(registry, indent=2) + "\n")
    task.unlink()
    registry_path.unlink(missing_ok=True)
    problems = [e["path"] for e in plan if e["action"] == "DELETED" and (os.path.lexists(e["path"]))]
    if task.exists() or not target.exists() or problems:  # read back
        raise TaskError("readback failed: " + ", ".join(problems or [str(target)]))
    result["archived"] = str(target)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("new", help="create a task file")
    make.add_argument("--title", required=True)
    make.add_argument("--priority", default="P2", choices=("P0", "P1", "P2", "P3"))
    make.add_argument("--dod", action="append", default=[], help="one DoD item; repeat")
    make.add_argument("--temp", action="append", default=[], help="a temporary path this task creates; repeat")
    reg = sub.add_parser("register", help="record temporary paths for a task")
    reg.add_argument("id")
    reg.add_argument("paths", nargs="+")
    end = sub.add_parser("close", help="delete the registered paths and archive the task file")
    end.add_argument("id")
    end.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "new":
            print(f"CREATED: {new(args.cwd, args.title, args.priority, args.dod, args.temp)}")
        elif args.command == "register":
            for path in register(args.cwd, args.id, args.paths):
                print(f"REGISTERED: {path}")
        else:
            result = close(args.cwd, args.id, args.dry_run)
            for entry in result["paths"]:
                action = entry["action"] if not args.dry_run or entry["action"] != "DELETE" else "WOULD_DELETE"
                print(f"{action}: {entry['path']}" + (f" ({entry['reason']})" if entry.get("reason") else ""))
            print("DRY_RUN: nothing changed" if args.dry_run else f"CLOSED: {args.id} -> {result['archived']}")
        return 0
    except FileNotFoundError as exc:
        print(f"NO_SUCH_TASK: {exc}", file=sys.stderr)
        return 4
    except (TaskError, OSError, ValueError) as exc:
        print(f"TASK_NOT_CHANGED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
