#!/usr/bin/env python3
"""Check a Definition of Done (DoD) and keep the result keyed by the current commit.

The DoD comes from a GitHub issue (`--issue N`, read with `gh`) or a local task file
(`--file`). It is the list under a heading named DoD, Definition of Done, Done when or
Acceptance, or after a `DoD:` line. An item is checkable when it holds a command in
backticks that starts with `$ `, for example: - [ ] tests pass `$ python3 -m unittest`.
An item with several such commands passes when each of them does.

Verdicts: PASS (every item has a command and each exits 0 on a clean tree), FAIL,
NEEDS_MANUAL (commands pass but some items need a person), BLOCKED (no DoD: write one
first), UNTRUSTED (issue text from someone GitHub does not confirm has write access: commands
not run; an issue a workflow or bot opened counts as trusted once someone with write access
last saved its body),
DIRTY_TREE (uncommitted or untracked changes: a pass would not describe a commit),
CHANGED_BY_DOD (a DoD command changed the commit or the files, for example a formatter).
Captured output is stored redacted. A pass on an old
commit counts for nothing: `status` reports STALE when HEAD moved, and CHANGED_DOD when
the DoD's criteria changed since the check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_config import _git, state_dir, tree_changes, write_atomic  # noqa: E402
from flow_evidence import redact_text  # noqa: E402

HEADING = re.compile(r"^\s{0,3}(#{1,6})\s*(?:dod|definition of done|done when|acceptance)\b.*$", re.I)
INLINE = re.compile(r"^\s*(?:\*\*)?(?:dod|definition of done|done when)(?:\*\*)?\s*:\s*(.*)$", re.I)
ANY_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.+)$")
COMMAND = re.compile(r"`\$ ([^`]+)`")
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")  # a first filter; write access is then verified
WRITE_PERMISSIONS = ("admin", "maintain", "write")


def _item(text: str) -> dict:
    commands = [command.strip() for command in COMMAND.findall(text)]
    return {"text": text, "command": " && ".join(commands) or None, "commands": commands}


def parse(text: str) -> list[dict]:
    """The DoD items of TEXT: [{text, command, commands}]. `commands` run one by one; `command`
    shows them in one line and is None for a manual item."""
    items, inside, level = [], False, 7
    for line in text.splitlines():
        inline = INLINE.match(line)
        heading = HEADING.match(line)
        if heading or inline:
            inside = True
            level = len(heading.group(1)) if heading else 7
            rest = inline.group(1).strip() if inline else ""
            if rest:
                items.append(_item(rest))
            continue
        other = ANY_HEADING.match(line)
        if inside and other and len(other.group(1)) <= level:
            inside = False  # a sibling or parent heading ends the DoD; subheadings stay inside
        if inside:
            match = ITEM.match(line)
            if match:
                items.append(_item(match.group(1).strip()))
    return items


def can_write(cwd: Path | str | None, login: str | None, repo: str = "{owner}/{repo}") -> bool:
    """True only when GitHub says LOGIN has write access to REPO, by default the checkout's repository.

    An author association such as MEMBER is not enough: an organization member can
    have read-only access. Any error counts as no access.
    """
    if not login or not re.match(r"^[A-Za-z0-9-]{1,39}(\[bot\])?$", login):
        return False
    done = subprocess.run(["gh", "api", f"repos/{repo}/collaborators/{login}/permission"], cwd=cwd,
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        return False
    try:
        return json.loads(done.stdout).get("permission") in WRITE_PERMISSIONS
    except ValueError:
        return False


def issue_source(cwd: Path, number: int) -> tuple[str, bool]:
    raw = subprocess.run(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}"], cwd=cwd,
                         capture_output=True, text=True, check=False)
    if raw.returncode != 0:
        raise RuntimeError(raw.stderr.strip() or "gh api failed")
    data = json.loads(raw.stdout)
    if data.get("author_association") not in TRUSTED:
        edited = edited_by_writer(cwd, number)  # a workflow's issue whose DoD a person with write access wrote
        return edited if edited else (data.get("body") or "", False)
    return data.get("body") or "", can_write(cwd, (data.get("user") or {}).get("login"))


EDITED_QUERY = ("query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name)"
                "{issue(number:$number){body editor{login}}}}")


def edited_by_writer(cwd: Path, number: int) -> tuple[str, bool] | None:
    """(body, True) when the issue body was last saved by someone with write access, else None.

    Body and editor come from one read, so they describe the same version; an edit by the
    author (a bot, say) afterwards makes it the editor again and the body untrusted."""
    raw = subprocess.run(["gh", "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
                          "-F", f"number={number}", "-f", f"query={EDITED_QUERY}"],
                         cwd=cwd, capture_output=True, text=True, check=False)
    try:
        issue = json.loads(raw.stdout)["data"]["repository"]["issue"] if raw.returncode == 0 else None
    except (ValueError, KeyError, TypeError):
        return None
    editor = ((issue or {}).get("editor") or {}).get("login")
    return ((issue.get("body") or ""), True) if editor and can_write(cwd, editor) else None


def fingerprint(items: list[dict]) -> str:
    """Identifies the DoD's criteria, so a pass for edited criteria does not count."""
    text = "\n".join(f"{item['text']}\x00{item['command'] or ''}" for item in items)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def result_path(cwd: Path, key: str, head: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", key)[:80]
    return state_dir(cwd) / "dod" / f"{safe}-{head}.json"


def check(cwd: Path, key: str, text: str, trusted: bool, timeout: int, allow_dirty: bool = False,
          source: str | None = None) -> dict:
    head = _git(cwd, "rev-parse", "HEAD") or "no-commit"
    items = parse(text)
    result = {"key": key, "head": head, "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
              "items": items, "verdict": None, "dod_fingerprint": fingerprint(items)}
    if source:  # a task file's path, so the merge check can read its criteria again
        result["source"] = source
    dirty = bool(tree_changes(cwd))  # untracked inputs count: a pass must describe the commit
    result["tree_clean"] = not dirty  # a merge counts only a pass on a clean tree
    if not items:
        result["verdict"] = "BLOCKED"
    elif not trusted and any(item["command"] for item in items):
        result["verdict"] = "UNTRUSTED"
    elif dirty and not allow_dirty:
        result["verdict"] = "DIRTY_TREE"
    else:
        for item in items:
            if item["command"] is None:
                item["status"] = "MANUAL"
                continue
            for command in item["commands"]:  # each on its own: the first failure decides the item
                try:
                    done = subprocess.run(command, shell=True, cwd=cwd, timeout=timeout,
                                          capture_output=True, text=True, check=False)
                    item["exit"] = done.returncode
                    item["tail"] = redact_text(done.stdout + done.stderr)[-400:]
                except subprocess.TimeoutExpired:
                    item["exit"] = 124
                    item["tail"] = f"timed out after {timeout}s"
                if item["exit"] != 0:
                    break
            item["status"] = "PASS" if item["exit"] == 0 else "FAIL"
        statuses = {item["status"] for item in items}
        result["verdict"] = "FAIL" if "FAIL" in statuses else "NEEDS_MANUAL" if "MANUAL" in statuses else "PASS"
        # A command that changed the commit or the tree certified something HEAD does not hold.
        after = _git(cwd, "rev-parse", "HEAD") or "no-commit"
        changed = bool(tree_changes(cwd))
        if after != head or (not allow_dirty and changed):
            result["verdict"] = "CHANGED_BY_DOD"
        if changed:  # with --allow-dirty a command may have edited what it tested: no merge on this pass
            result["tree_clean"] = False
    for item in items:  # stored and shown redacted; the commands above ran as written
        item["text"] = redact_text(item["text"])
        if item["command"]:
            item["command"] = redact_text(item["command"])
            item["commands"] = [redact_text(command) for command in item["commands"]]
    path = result_path(cwd, key, head)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(result, indent=2) + "\n")
    return result


def status(cwd: Path, key: str, text: str | None = None) -> str:
    """The verdict for HEAD; CHANGED_DOD when TEXT's criteria differ from the checked ones."""
    head = _git(cwd, "rev-parse", "HEAD") or "no-commit"
    current = result_path(cwd, key, head)
    if current.exists():
        stored = json.loads(current.read_text(encoding="utf-8"))
        if text is not None and stored.get("dod_fingerprint") != fingerprint(parse(text)):
            return "CHANGED_DOD"
        return stored["verdict"]
    folder = current.parent
    prefix = current.name.rsplit("-", 1)[0] + "-"
    return "STALE" if folder.exists() and any(p.name.startswith(prefix) for p in folder.iterdir()) else "NONE"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "parse", "status"):
        cmd = sub.add_parser(name)
        source = cmd.add_mutually_exclusive_group(required=True)
        source.add_argument("--issue", type=int)
        source.add_argument("--file", type=Path)
        if name == "check":
            cmd.add_argument("--timeout", type=int, default=900, help="seconds per command")
            cmd.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args(argv)
    key = f"issue-{args.issue}" if args.issue else f"file-{args.file.stem}"
    if args.command == "status":
        try:
            if args.issue:
                text, trusted = issue_source(args.cwd, args.issue)
            else:
                text, trusted = args.file.read_text(encoding="utf-8"), True
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"DOD_SOURCE_UNREADABLE: {exc}", file=sys.stderr)
            return 2
        verdict = status(args.cwd, key, text) if trusted else "UNTRUSTED"
        print(verdict)
        return 0 if verdict == "PASS" else 1
    try:
        if args.issue:
            text, trusted = issue_source(args.cwd, args.issue)
        else:
            text, trusted = args.file.read_text(encoding="utf-8"), True
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"DOD_SOURCE_UNREADABLE: {exc}", file=sys.stderr)
        return 2
    if args.command == "parse":
        print(json.dumps(parse(text), indent=2))
        return 0
    source = None if args.issue else str(args.file.resolve())
    result = check(args.cwd, key, text, trusted, args.timeout, args.allow_dirty, source)
    for item in result["items"]:
        print(f"{item.get('status', '-'):12} {item['text']}")
    print(f"DOD_{result['verdict']}: {key} at {result['head'][:12]}")
    if result["verdict"] == "BLOCKED":
        print("Write the DoD first: a list under a 'DoD' heading, one checkable item per line.")
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
