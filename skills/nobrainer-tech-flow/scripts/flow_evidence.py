#!/usr/bin/env python3
"""Record command evidence tied to a commit, and print a report skeleton from it.

`record` runs one command, keeps its exit code, the HEAD commit, the branch, whether
the tree was dirty, the time and the duration in `.nobrainer/evidence/log.jsonl` of the
main checkout, and passes the command's own exit code through. The command's output is
shown, not stored, and secret-looking arguments are stored redacted. `show` lists the records for the current HEAD; `report` prints the
result template with branch, commit and evidence filled in, so the model writes only
the judgment lines. `record --section <role>` files the record under an installed role
pack's section of the report; `section --role <role>` prints that section for HEAD and
refuses one whose latest record is from an older commit. Standard library only.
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


def record(cwd: Path, name: str, command: list[str], section: str | None = None) -> tuple[int, dict]:
    if not command:
        raise ValueError("give the command after --")
    if section is not None:
        import flow_packs  # noqa: PLC0415

        try:
            flow_packs.installed(section, cwd)
        except flow_packs.PackError as exc:
            raise ValueError(str(exc)) from exc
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
    if section is not None:
        entry["section"] = section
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


class SectionError(ValueError):
    pass


def line(item: dict) -> str:
    return f"- `{' '.join(item['command'])}` -> exit {item['exit']}{' (dirty tree)' if item.get('dirty') else ''}"


def section(cwd: Path, role: str) -> dict:
    """The role's section for HEAD: its latest record per name. With none at HEAD, raises
    SectionError when the role was recorded at a commit older than HEAD (an ancestor of it);
    records from other branches or worktrees never hide or stale a section at HEAD."""
    state = head_state(cwd)
    mine = [item for item in entries(cwd, None) if item.get("section") == role]
    current = latest_by_name([item for item in mine if item.get("head") == state["head"]])
    if not current and state["head"]:
        for older in dict.fromkeys(item.get("head") or "" for item in reversed(mine)):
            if older and _git(cwd, "merge-base", "--is-ancestor", older, state["head"]) is not None:
                raise SectionError(f"SECTION_STALE: {role} was last recorded at {older[:12]}, older than HEAD "
                                   f"{state['head'][:12]}; record it again")
    return {"role": role, "commit": state["head"], "records": current,
            "missing": missing_checks(required_checks(cwd)[0].get(role, []), current)}


def required_checks(cwd: Path) -> tuple[dict[str, list[str]], list[str]]:
    """The checks each installed role pack declares in its manifest, and every pack that does not load."""
    import flow_packs  # noqa: PLC0415

    packs, problems = flow_packs.discover(cwd)
    return {pack["role"]: pack["checks"] for pack in packs if pack["checks"]}, problems


def missing_checks(required: list[str], records: list[dict]) -> list[str]:
    ran = {item.get("name") for item in records}
    return [name for name in required if name not in ran]

def report(cwd: Path) -> str:
    state = head_state(cwd)
    found = entries(cwd, state["head"])
    items = latest_by_name([i for i in found if not i.get("section")])
    lines = [line(i) for i in items]
    required, unrun = required_checks(cwd)  # a pack that does not load counts as a check nobody ran
    lines += [f"- role pack not loaded: {problem}" for problem in unrun]
    for role in sorted({i["section"] for i in found if i.get("section")} | set(required)):
        part = latest_by_name([i for i in found if i.get("section") == role])
        if part:
            lines += [f"- section {role}:", *(f"  {line(i)}" for i in part)]
        missing = missing_checks(required.get(role, []), part)
        if missing:
            lines.append(f"- section {role}: not run at this commit: {', '.join(missing)}")
        items += part
        unrun += missing
    clean_now = not state["dirty"]
    passed = items and not unrun and all(i["exit"] == 0 and not i.get("dirty") for i in items)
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
    rec.add_argument("--section", help="the role of an installed pack whose section this record belongs to")
    rec.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("show", help="evidence recorded for the current HEAD")
    sub.add_parser("report", help="print the result template filled from evidence")
    sec = sub.add_parser("section", help="a role pack's section for HEAD, as JSON")
    sec.add_argument("--role", required=True)
    args = parser.parse_args(argv)
    if args.command == "record":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        try:
            code, entry = record(args.cwd, args.name, command, args.section)
        except ValueError as exc:
            print(f"flow_evidence: {exc}", file=sys.stderr)
            return 2
        print(f"EVIDENCE_RECORDED: {entry['name']} exit {code} at {(entry['head'] or 'no-commit')[:12]}")
        return code
    if args.command == "show":
        print(json.dumps(entries(args.cwd, head_state(args.cwd)["head"]), indent=2))
        return 0
    if args.command == "section":
        try:
            print(json.dumps(section(args.cwd, args.role), indent=2))
        except SectionError as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0
    print(report(args.cwd))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
