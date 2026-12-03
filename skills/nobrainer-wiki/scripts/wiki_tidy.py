#!/usr/bin/env python3
"""Tidy a wiki when more than the configured interval (48 hours) passed since the last tidy.

`due ROOT` exits 0 and prints one line when a tidy is due and no other run holds the
lock; exit 1 otherwise. `run ROOT --mode audit|mechanical` takes the lock, checks again
that the tidy is still due, runs the OKF audit (check_okf.py), applies mechanical fixes
only in `mechanical` mode, writes the report `tidy-report.json` and the stamp
`last-tidy` atomically, then releases the lock. The lock, stamp and report live in a
local state folder (`--state`, default `$XDG_STATE_HOME/nobrainer/wiki-tidy/<wiki id>`,
else `~/.local/state/...`), never in the wiki: an audit writes nothing into the wiki. Mechanical fixes are the reversible format corrections OKF
defines: list markers in `index.md` and `log.md` entries become `* ` (never inside a fenced
code block). Content is never
rewritten, merged or deleted; that needs a person. Nothing is committed or pushed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_okf  # noqa: E402

STAMP = "last-tidy"
LOCK = "tidy.lock"
REPORT = "tidy-report.json"
STALE_LOCK_SECONDS = 2 * 3600
INDEX_FIX = re.compile(r"^[-+] (\[[^\]]+\]\([^)\s]+\)(?: - \S.*)?)$")
LOG_FIX = re.compile(r"^[-+] (\S.*)$")


def write_atomic(path: Path, text: str) -> None:
    """Replace `path` atomically, keeping its permission bits (mkstemp creates 0600)."""
    if path.is_symlink():
        path = path.resolve(strict=True)  # replace the file it points to; the link stays
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        mode = path.stat().st_mode & 0o7777
    else:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def inside_wiki(path: Path, root: Path) -> bool:
    """Whether PATH, links followed, is a file in this wiki: a tidy never writes elsewhere."""
    try:
        return path.resolve(strict=True).is_relative_to(root.resolve(strict=True))
    except OSError:
        return False


def default_state(root: Path) -> Path:
    """This wiki's local metadata folder, outside the wiki."""
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    wiki_id = hashlib.sha256(str(root.resolve()).encode("utf-8")).hexdigest()[:16]
    return Path(base) / "nobrainer" / "wiki-tidy" / wiki_id


def hours_since_tidy(state: Path, now: float | None = None) -> float | None:
    stamp = state / STAMP
    if not stamp.exists():
        return None
    try:
        when = datetime.fromisoformat(stamp.read_text(encoding="utf-8").strip())
    except ValueError:
        return None
    return ((now or time.time()) - when.timestamp()) / 3600


def lock_held(state: Path) -> bool:
    lock = state / LOCK
    return lock.exists() and time.time() - lock.stat().st_mtime < STALE_LOCK_SECONDS


def is_due(root: Path, interval_hours: int, state: Path | None = None) -> tuple[bool, str]:
    state = state or default_state(root)
    if lock_held(state):
        return False, "another tidy run holds the lock"
    hours = hours_since_tidy(state)
    if hours is None:
        return True, "no tidy recorded yet"
    if hours >= interval_hours:
        return True, f"last tidy {hours:.0f} h ago"
    return False, f"last tidy {hours:.0f} h ago, next after {interval_hours} h"


def acquire(state: Path) -> int | None:
    lock = state / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime >= STALE_LOCK_SECONDS:
        lock.unlink(missing_ok=True)  # a crashed run's lock
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return None
    os.write(fd, str(os.getpid()).encode())
    return fd


def mechanical_fixes(root: Path) -> list[str]:
    changed = []
    for name, pattern in (("index.md", INDEX_FIX), ("log.md", LOG_FIX)):
        for path in sorted(root.rglob(name)):
            if check_okf.SKIP_DIRS & set(path.relative_to(root).parts) or not inside_wiki(path, root):
                continue
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            fixed, count, in_front = [], 0, False
            plain = check_okf.outside_fences([line.rstrip("\r\n") for line in lines])
            for number, line in enumerate(lines):
                stripped = line.rstrip("\r\n")
                if number == 0 and stripped == "---":
                    in_front = True
                elif in_front and stripped in ("---", "..."):
                    in_front = False
                match = None if in_front or not plain[number] else pattern.match(stripped)
                if match:
                    fixed.append("* " + match.group(1) + line[len(stripped):])
                    count += 1
                else:
                    fixed.append(line)
            if count:
                write_atomic(path, "".join(fixed))
                changed.append(f"{path.relative_to(root).as_posix()}: {count} list markers set to '* '")
    return changed


def add_log_entry(root: Path, text: str) -> None:
    log = root / "log.md"
    if not log.exists() or not inside_wiki(log, root):
        return
    today = f"## {date.today().isoformat()}"
    lines = log.read_text(encoding="utf-8").splitlines()
    plain = check_okf.outside_fences(lines)  # a heading inside a code example is not a heading
    entry = f"* **Tidy**: {text}"
    heading = next((i for i, line in enumerate(lines) if plain[i] and line.strip() == today), None)
    if heading is not None:
        lines.insert(heading + 1, entry)
    else:
        first = next((i for i, line in enumerate(lines) if plain[i] and line.startswith("## ")), len(lines))
        lines[first:first] = [today, entry, ""]
    write_atomic(log, "\n".join(lines) + "\n")


def run(root: Path, mode: str, state: Path | None = None, interval_hours: int | None = None) -> dict:
    state = state or default_state(root)
    fd = acquire(state)
    if fd is None:
        return {"status": "LOCKED"}
    try:
        hours = hours_since_tidy(state)
        if interval_hours is not None and hours is not None and hours < interval_hours:
            return {"status": "NOT_DUE"}  # another run finished while this one waited
        before = check_okf.check(root, date.today())
        fixes = mechanical_fixes(root) if mode == "mechanical" else []
        after = check_okf.check(root, date.today()) if fixes else before
        if fixes:
            add_log_entry(root, f"normalized {len(fixes)} index or log file(s); "
                                f"{len(after['quality'])} quality finding(s) left for review.")
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        report = {"at": now, "mode": mode, "fixes": fixes, "conformance": after["conformance"],
                  "quality": after["quality"], "okf_conformant": after["okf_conformant"]}
        write_atomic(state / REPORT, json.dumps(report, indent=2) + "\n")
        write_atomic(state / STAMP, now + "\n")
        return {"status": "DONE", **report}
    finally:
        os.close(fd)
        (state / LOCK).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    due = sub.add_parser("due")
    due.add_argument("root", type=Path)
    due.add_argument("--interval-hours", type=int, default=48)
    due.add_argument("--state", type=Path, help="metadata folder (default: local, outside the wiki)")
    go = sub.add_parser("run")
    go.add_argument("root", type=Path)
    go.add_argument("--mode", choices=("audit", "mechanical"), default="audit")
    go.add_argument("--interval-hours", type=int, help="skip when a run within this many hours finished")
    go.add_argument("--state", type=Path, help="metadata folder (default: local, outside the wiki)")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        print(f"WIKI_TIDY_ERROR: {args.root} is not a folder", file=sys.stderr)
        return 2
    if args.command == "due":
        is_it, reason = is_due(args.root, args.interval_hours, args.state)
        print(f"{'TIDY_DUE' if is_it else 'TIDY_NOT_DUE'}: {reason}")
        return 0 if is_it else 1
    result = run(args.root, args.mode, args.state, args.interval_hours)
    if result["status"] in ("LOCKED", "NOT_DUE"):
        print("TIDY_LOCKED: another run holds the lock" if result["status"] == "LOCKED"
              else "TIDY_NOT_DUE: another run finished within the interval")
        return 1
    print(f"TIDY_DONE: mode {args.mode}, {len(result['fixes'])} fix(es), "
          f"conformance {'PASS' if result['okf_conformant'] else 'FAIL'}, {len(result['quality'])} quality finding(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
