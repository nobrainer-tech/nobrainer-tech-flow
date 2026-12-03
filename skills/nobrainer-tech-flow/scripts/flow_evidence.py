#!/usr/bin/env python3
"""Record command evidence tied to a commit, and print a report skeleton from it.

`record` runs one command, keeps its exit code, the HEAD commit, the branch, whether
the tree was dirty, the time and the duration in `.nobrainer/evidence/log.jsonl` of the
main checkout, and passes the command's own exit code through. The command's output is
shown, not stored, and secret-looking arguments are stored redacted. `show` lists the records for the current HEAD; `report` prints the
result template with branch, commit and evidence filled in, so the model writes only
the judgment lines. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_config import _git, state_dir, tree_changes  # noqa: E402


def head_state(cwd: Path) -> dict:
    head = _git(cwd, "rev-parse", "HEAD")
    branch = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    dirty = bool(tree_changes(cwd))
    return {"head": head, "branch": branch, "dirty": dirty}


SECRET_FLAG = re.compile(r"(?i)^--?[\w-]*(token|password|passwd|secret|api[-_]?key|auth|bearer|credential)[\w-]*$")
SECRET_INLINE = re.compile(r"(?i)^(--?[\w-]*(?:token|password|passwd|secret|api[-_]?key|auth|credential)[\w-]*=).+$")
SECRET_HEADER = re.compile(r"(?i)^((?:authorization|proxy-authorization|x-api-key|cookie)\s*:\s*).+$")
URL_USERINFO = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://)[^/@\s]+@")
# curl, wget and similar take "user:password" after these; the whole value is hidden.
USER_FLAGS = ("--user", "--proxy-user", "--http-user", "--ftp-user")
USER_INLINE = re.compile(r"^(--(?:proxy-|http-|ftp-)?user=).+$")
URL_QUERY_SECRET = re.compile(r"(?i)([?&](?:token|access_token|key|api_key|secret|password|sig|signature)=)[^&\s]+")


def redact(command: list[str]) -> list[str]:
    """The command as stored and shown: values of secret-looking flags, headers, URL
    credentials and credential-shaped arguments become <redacted>; the run itself
    used the original."""
    try:
        from flow_guard import CREDENTIALS  # noqa: PLC0415
    except ImportError:
        CREDENTIALS = ()
    shown, hide_next = [], False
    curl = False  # -u means user:password only for curl (and words after it)
    for word in command:
        curl |= Path(word).name in ("curl", "curl.exe")
        if hide_next:
            shown.append("<redacted>")
            hide_next = False
            continue
        if SECRET_FLAG.match(word) or word in USER_FLAGS or (curl and word in ("-u", "-U")):
            shown.append(word)
            hide_next = True
            continue
        if curl and re.match(r"^-[uU].", word):  # curl -uname:password
            shown.append(word[:2] + "<redacted>")
            continue
        word = USER_INLINE.sub(r"\1<redacted>", word)
        word = SECRET_INLINE.sub(r"\1<redacted>", word)
        word = SECRET_HEADER.sub(r"\1<redacted>", word)
        word = URL_USERINFO.sub(r"\1<redacted>@", word)
        word = URL_QUERY_SECRET.sub(r"\1<redacted>", word)
        if any(pattern.search(word) for pattern in CREDENTIALS):
            word = "<redacted>"
        shown.append(word)
    return shown


SECRET_ASSIGNMENT = re.compile(r"(?i)\b((?:[\w.-]*(?:token|password|passwd|secret|api[-_]?key))[\"']?\s*[:=]\s*)[^\s\"',;]+")


def redact_text(text: str) -> str:
    """Free text (command output) with credential-shaped values replaced by <redacted>."""
    try:
        from flow_guard import CREDENTIALS  # noqa: PLC0415
    except ImportError:
        CREDENTIALS = ()
    lines = []
    for line in text.splitlines(keepends=True):
        line = SECRET_HEADER.sub(r"\1<redacted>", line.lstrip()) if SECRET_HEADER.match(line.lstrip()) else line
        line = URL_USERINFO.sub(r"\1<redacted>@", line)
        line = URL_QUERY_SECRET.sub(r"\1<redacted>", line)
        line = SECRET_ASSIGNMENT.sub(r"\1<redacted>", line)
        for pattern in CREDENTIALS:
            line = pattern.sub("<redacted>", line)
        lines.append(line)
    return "".join(lines)


def log_path(cwd: Path) -> Path:
    return state_dir(cwd) / "evidence" / "log.jsonl"


def record(cwd: Path, name: str, command: list[str]) -> tuple[int, dict]:
    if not command:
        raise ValueError("give the command after --")
    state = head_state(cwd)
    started = time.monotonic()
    try:
        code = subprocess.run(command, cwd=cwd, check=False).returncode
    except OSError as exc:
        print(f"flow_evidence: cannot run {command[0]}: {exc}", file=sys.stderr)
        code = 127
    entry = {
        "name": name, "command": redact(command), "exit": code, **state,
        "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "seconds": round(time.monotonic() - started, 1),
    }
    path = log_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry) + "\n")
    return code, entry


def entries(cwd: Path, head: str | None) -> list[dict]:
    path = log_path(cwd)
    if not path.exists():
        return []
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if head is None or item.get("head") == head:
            found.append(item)
    return found


def latest_by_name(items: list[dict]) -> list[dict]:
    latest: dict[str, dict] = {}
    for item in items:
        latest[item.get("name", "?")] = item
    return list(latest.values())


def report(cwd: Path) -> str:
    state = head_state(cwd)
    items = latest_by_name(entries(cwd, state["head"]))
    lines = [f"- `{' '.join(i['command'])}` -> exit {i['exit']}{' (dirty tree)' if i.get('dirty') else ''}"
             for i in items]
    clean_now = not state["dirty"]
    passed = items and all(i["exit"] == 0 and not i.get("dirty") for i in items)
    status = "done" if passed and clean_now else "<done|blocked|failed|needs-decision>"
    if not clean_now:
        lines.append("- the working tree has changes this evidence does not cover; commit and record again")
    return "\n".join([
        f"STATUS: {status}",
        f"WHAT/WHERE: branch {state['branch']}, commit {(state['head'] or '?')[:12]}, <PR or paths>",
        "EVIDENCE:" if lines else "EVIDENCE: none recorded for this commit",
        *lines,
        "NOT VERIFIED: <honest gaps>",
        "NEXT: <one action> | DECISION NEEDED: <one recommendation or none>",
        "COST: <tokens or $, if known>",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="run a command and record its result: record --name tests -- <cmd>")
    rec.add_argument("--name", required=True)
    rec.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("show", help="evidence recorded for the current HEAD")
    sub.add_parser("report", help="print the result template filled from evidence")
    args = parser.parse_args(argv)
    if args.command == "record":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        try:
            code, entry = record(args.cwd, args.name, command)
        except ValueError as exc:
            print(f"flow_evidence: {exc}", file=sys.stderr)
            return 2
        print(f"EVIDENCE_RECORDED: {entry['name']} exit {code} at {(entry['head'] or 'no-commit')[:12]}")
        return code
    if args.command == "show":
        print(json.dumps(entries(args.cwd, head_state(args.cwd)["head"]), indent=2))
        return 0
    print(report(args.cwd))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
