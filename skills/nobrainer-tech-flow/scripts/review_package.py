#!/usr/bin/env python3
"""Print one review package for a task's whole commit range BASE..HEAD; read-only.

A reviewer handed `HEAD~1` sees only the last commit of a multi-commit task. This
prints the resolved BASE and HEAD commits, the commit list, the file statistics and
the full net diff of the range, so the review covers the whole task. It refuses an
unknown ref, a BASE that is not an ancestor of HEAD (HEAD from another branch) and an
empty range (exit 2, `PACKAGE_BLOCKED`). It never hides what the package leaves out:
uncommitted changes, binary files and a diff cut at `--max-diff-bytes` are named under
`WARNINGS`. It writes nothing. A package is review input, not a passed review, and
every new HEAD needs a new package: never reuse one as proof for a later commit.

    python3 review_package.py --base origin/main [--head HEAD] [--cwd DIR]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


class Blocked(Exception):
    pass


# Repository config must not shrink or alter the package: the whole range from any
# subdirectory (diff.relative), submodule pointers too (diff.ignoreSubmodules), and no
# external command or converted text (diff drivers, textconv).
RAW = ("--no-ext-diff", "--no-textconv", "--no-relative", "--ignore-submodules=none")


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    command = ["git", "-C", str(cwd), "-c", "core.quotepath=off", *args]
    result = subprocess.run(command, capture_output=True, text=True, errors="replace")
    if check and result.returncode:
        raise Blocked(f"git {args[0]} failed: {result.stderr.strip() or result.returncode}")
    return result


def commit(cwd: Path, ref: str) -> str:
    # A ref that starts with "-" would reach git as an option.
    result = None if ref.startswith("-") else git(
        cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
    if result is None or result.returncode:
        raise Blocked(f"unknown ref: {ref}")
    return result.stdout.strip()


def package(cwd: Path, base_ref: str, head_ref: str, max_bytes: int) -> str:
    base, head = commit(cwd, base_ref), commit(cwd, head_ref)
    if git(cwd, "merge-base", "--is-ancestor", base, head, check=False).returncode:
        raise Blocked(f"{base_ref} is not an ancestor of {head_ref}: pick the task's real base")
    count = int(git(cwd, "rev-list", "--count", f"{base}..{head}").stdout)
    if not count:
        raise Blocked(f"empty range: {head_ref} adds no commit to {base_ref}")
    log = git(cwd, "log", "--no-color", "--format=%h %s", f"{base}..{head}").stdout
    stat = git(cwd, "diff", *RAW, "--no-color", "--stat", base, head).stdout
    numstat = git(cwd, "diff", *RAW, "--numstat", base, head).stdout.splitlines()
    diff = git(cwd, "diff", *RAW, "--no-color", base, head).stdout
    warnings = []
    dirty = [line for line in git(cwd, "status", "--porcelain", "--untracked-files=all",
                                       "--ignore-submodules=none").stdout.splitlines() if line]
    if dirty:
        warnings.append(f"DIRTY: {len(dirty)} uncommitted path(s) are not in this package")
    binary = [line.split("\t", 2)[2] for line in numstat if line.startswith("-\t-\t")]
    if binary:
        warnings.append(f"BINARY: {len(binary)} binary file(s) shown without content: "
                        + ", ".join(binary[:10]) + (" …" if len(binary) > 10 else ""))
    data = diff.encode()
    if len(data) > max_bytes:
        diff = data[:max_bytes].decode(errors="ignore")
        warnings.append(f"TRUNCATED: the diff shows {max_bytes} of {len(data)} bytes; "
                        "read the rest from git before any verdict")
    lines = [
        "REVIEW_PACKAGE",
        f"BASE: {base} ({base_ref})",
        f"HEAD: {head} ({head_ref})",
        f"COMMITS: {count}",
        log.rstrip(),
        "FILES:",
        stat.rstrip(),
        "WARNINGS:" + ("" if warnings else " none"),
        *(f"- {warning}" for warning in warnings),
        "NOTE: review input, not a passed review; a new HEAD needs a new package. "
        "Also read the callers, tests and contracts the diff touches.",
        "DIFF:",
        diff.rstrip(),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", required=True, help="the task's base, e.g. origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--max-diff-bytes", type=int, default=200_000)
    args = parser.parse_args(argv)
    try:
        sys.stdout.write(package(args.cwd, args.base, args.head, args.max_diff_bytes))
    except Blocked as exc:
        print(f"PACKAGE_BLOCKED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
