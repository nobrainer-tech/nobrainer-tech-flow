#!/usr/bin/env python3
"""Keep companion skills byte-identical to their pinned upstream commit.

A companion is a skill Flow installs next to its eighteen modules but does not own.
scripts/companions.json pins each one: upstream repository, commit, and the sha256
of every copied file. Exit codes: 0 ok, 1 mismatch or drift, 2 usage or network error.

  --check         offline: local files match the lock hashes (default)
  --check-remote  --check, then the lock commit must equal upstream main
  --update        clone upstream at --ref (default main), copy the files, rewrite the lock
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "scripts" / "companions.json"
SKILLS = ROOT / "skills"


def load_lock(path: Path = LOCK) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8"))["companions"]


def companion_names(path: Path = LOCK) -> list[str]:
    return sorted(load_lock(path))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(lock: dict[str, dict]) -> list[str]:
    problems = []
    for name, entry in sorted(lock.items()):
        for relative, digest in sorted(entry["files"].items()):
            path = SKILLS / name / relative
            if not path.is_file():
                problems.append(f"skills/{name}/{relative}: missing")
            elif sha256(path) != digest:
                problems.append(f"skills/{name}/{relative}: differs from the lock")
        extra = sorted(
            p.relative_to(SKILLS / name).as_posix()
            for p in (SKILLS / name).rglob("*")
            if p.is_file() and p.relative_to(SKILLS / name).as_posix() not in entry["files"]
        ) if (SKILLS / name).is_dir() else []
        problems.extend(f"skills/{name}/{item}: not in the lock" for item in extra)
    return problems


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def remote_main(repository: str) -> str:
    line = git("ls-remote", repository, "refs/heads/main")
    if not line:
        raise RuntimeError(f"{repository}: no main branch")
    return line.split()[0]


def update(lock: dict[str, dict], ref: str) -> dict[str, dict]:
    for name, entry in sorted(lock.items()):
        SKILLS.mkdir(parents=True, exist_ok=True)  # stage beside the skill: renames stay on one filesystem
        workdir = Path(tempfile.mkdtemp(prefix=".companion-update-", dir=SKILLS)).resolve()
        try:
            clone = workdir / "repo"
            git("clone", "--quiet", entry["repository"], str(clone))
            git("-C", str(clone), "checkout", "--quiet", ref)
            commit = git("-C", str(clone), "rev-parse", "HEAD")
            # Stage every file first: a missing one leaves the installed copy and the lock as they were.
            staged = workdir / "staged"
            files = {}
            for relative in sorted(entry["files"]):
                source = clone / relative
                if not source.is_file():
                    raise RuntimeError(f"{name}: upstream lacks {relative} at {commit}; nothing was changed")
                (staged / relative).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, staged / relative)
                files[relative] = sha256(staged / relative)
            target = SKILLS / name
            previous = workdir / "previous"
            if target.exists():
                target.rename(previous)
            staged.rename(target)
            entry["commit"], entry["files"] = commit, files
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    return lock


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--check-remote", action="store_true")
    mode.add_argument("--update", action="store_true")
    parser.add_argument("--ref", default="main", help="upstream ref for --update")
    args = parser.parse_args()
    lock = load_lock()
    try:
        if args.update:
            lock = update(lock, args.ref)
            LOCK.write_text(json.dumps({"companions": lock}, indent=2) + "\n", encoding="utf-8")
            for name, entry in sorted(lock.items()):
                print(f"UPDATED: {name} at {entry['commit']}")
        problems = check(lock)
        if problems:
            for problem in problems:
                print(f"MISMATCH: {problem}")
            return 1
        if args.check_remote:
            drift = False
            for name, entry in sorted(lock.items()):
                upstream = remote_main(entry["repository"])
                if upstream != entry["commit"]:
                    print(f"DRIFT: {name} lock={entry['commit']} upstream-main={upstream}")
                    drift = True
            if drift:
                return 1
    except (RuntimeError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"ERROR: {exc}")
        return 2
    scope = "pinned and current with upstream main" if args.check_remote else "match the lock"
    print(f"OK: companions {', '.join(sorted(lock))} {scope}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
