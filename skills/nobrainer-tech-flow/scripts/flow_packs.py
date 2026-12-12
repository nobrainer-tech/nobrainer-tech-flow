#!/usr/bin/env python3
"""Find installed role packs and keep each one inside its own state folder.

A role pack is an installed skill folder that holds a `flow-pack.json` manifest. Flow
looks for packs in the skills folder it is installed in, then in each folder named by
`$NOBRAINER_FLOW_PACK_PATH` (separated like PATH). A pack writes only under
`.nobrainer/<role>/` of the project, through `write`, and reads permissions only from
the user's consent store (`consent_store.py check`): a manifest that names permissions
is refused, and no file in the repository can grant one. A pack is a trusted extension:
these checks keep Flow's own helpers inside the boundary; they are not a sandbox.
Exit codes: 0 ok, 1 a pack problem or a refused write, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_config import ConfigError, state_dir, write_atomic  # noqa: E402
from routine_templates import KINDS as FLOW_KINDS  # noqa: E402

MANIFEST = "flow-pack.json"
PATH_ENV = "NOBRAINER_FLOW_PACK_PATH"
VERSION = 1
KEYS = {"flow_pack", "name", "role", "description", "dod", "routines"}
MAX_DOD_ITEMS, MAX_ITEM_CHARS, MAX_ROUTINES = 20, 300, 5
PERMISSION_KEYS = {"consent", "consents", "permission", "permissions", "allow", "grants"}
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ROLE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
# Flow's own folders and files under .nobrainer/; a pack role may not take one of them.
RESERVED_ROLES = {"autopilot", "consents", "dod", "evidence", "fix-mode", "flow", "goal", "guard-strict",
                  "packs", "protected-paths", "queue", "routines", "tasks", "tmp"}


class PackError(ValueError):
    pass


def roots() -> list[Path]:
    """Folders searched for packs: Flow's own skills folder, as installed and as resolved
    (an install may link Flow's folder from elsewhere), also for the Flow script that was
    run (another script imports this module from its resolved folder), then each
    absolute env entry."""
    here = Path(os.path.abspath(__file__))
    found = [here.parents[2], here.resolve().parents[2]]
    started = Path(os.path.abspath(sys.argv[0])) if sys.argv and sys.argv[0] else None
    if started and started.parent.name == "scripts" and started.parent.parent.name == here.parents[1].name:
        found.insert(0, started.parents[2])
    found += [Path(item) for item in os.environ.get(PATH_ENV, "").split(os.pathsep) if os.path.isabs(item)]
    return list(dict.fromkeys(found))


def read_manifest(folder: Path) -> dict:
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PackError(f"PACK_INVALID: {folder.name}: unreadable {MANIFEST} ({exc})") from exc
    if not isinstance(data, dict):
        raise PackError(f"PACK_INVALID: {folder.name}: {MANIFEST} must be a JSON object")
    granted = sorted(PERMISSION_KEYS & set(data))
    if granted:
        raise PackError(f"PACK_PERMISSION_IN_MANIFEST: {folder.name}: {', '.join(granted)}; "
                        "permissions come only from the user's consent store")
    unknown = sorted(set(data) - KEYS)
    if unknown:
        raise PackError(f"PACK_INVALID: {folder.name}: unknown keys {', '.join(unknown)}")
    if data.get("flow_pack") != VERSION:
        raise PackError(f"PACK_VERSION_UNSUPPORTED: {folder.name}: flow_pack must be {VERSION}")
    name, role = data.get("name"), data.get("role")
    if not isinstance(name, str) or not NAME.match(name) or name != folder.name:
        raise PackError(f"PACK_INVALID: {folder.name}: name must be kebab-case and equal the folder name")
    if not isinstance(role, str) or not ROLE.match(role) or len(role) > 32:
        raise PackError(f"PACK_INVALID: {folder.name}: role must be kebab-case, at most 32 characters")
    if role in RESERVED_ROLES:
        raise PackError(f"PACK_ROLE_RESERVED: {folder.name}: {role} is one of Flow's own folders")
    if not isinstance(data.get("description", ""), str):
        raise PackError(f"PACK_INVALID: {folder.name}: description must be text")
    dod = data.get("dod", [])
    if not isinstance(dod, list) or len(dod) > MAX_DOD_ITEMS or not all(
            isinstance(item, str) and item.strip() and item.splitlines() == [item] and len(item) <= MAX_ITEM_CHARS
            for item in dod):
        raise PackError(f"PACK_INVALID: {folder.name}: dod must be a list of at most {MAX_DOD_ITEMS} "
                        f"one-line items of at most {MAX_ITEM_CHARS} characters")
    return {"name": name, "role": role, "description": data.get("description", ""),
            "dod": [item.strip() for item in dod], "routines": read_routines(folder, role, data.get("routines", [])),
            "path": str(folder)}


def read_routines(folder: Path, role: str, routines) -> list[dict]:
    """Routine kinds the pack registers: `<role>-<name>`, each with a prompt file inside the pack."""
    if not isinstance(routines, list) or len(routines) > MAX_ROUTINES:
        raise PackError(f"PACK_INVALID: {folder.name}: routines must be a list of at most {MAX_ROUTINES}")
    found = []
    for entry in routines:
        kind = entry.get("kind") if isinstance(entry, dict) else None
        prompt = entry.get("prompt") if isinstance(entry, dict) else None
        if set(entry if isinstance(entry, dict) else ()) != {"kind", "prompt"} or not isinstance(kind, str) \
                or not NAME.match(kind) or not kind.startswith(f"{role}-") or len(kind) > 64:
            raise PackError(f"PACK_INVALID: {folder.name}: each routine is {{kind, prompt}} with a kebab-case "
                            f"kind that starts with {role}-")
        path = folder / str(prompt)
        try:
            usable = isinstance(prompt, str) and not Path(prompt).is_absolute() and ".." not in Path(prompt).parts \
                and path.is_file() and path.resolve().is_relative_to(folder.resolve()) \
                and bool(path.read_text(encoding="utf-8", errors="replace").strip())
        except OSError:  # an unreadable prompt refuses this pack only
            usable = False
        if not usable:
            raise PackError(f"PACK_INVALID: {folder.name}: routine {kind} needs a non-empty prompt file inside "
                            "the pack")
        if kind in FLOW_KINDS:
            raise PackError(f"PACK_INVALID: {folder.name}: routine {kind} is one of Flow's own kinds")
        if kind in (item["kind"] for item in found):
            raise PackError(f"PACK_INVALID: {folder.name}: routine {kind} is listed twice")
        found.append({"kind": kind, "prompt": str(path)})
    return found


def routine(kind: str) -> dict:
    """The installed pack routine KIND with its prompt text; PACK_ROUTINE_UNKNOWN otherwise."""
    for pack in discover()[0]:
        for entry in pack["routines"]:
            if entry["kind"] == kind:
                text = Path(entry["prompt"]).read_text(encoding="utf-8")
                return {**entry, "role": pack["role"], "pack": pack["name"], "text": text}
    raise PackError(f"PACK_ROUTINE_UNKNOWN: no loadable pack registers routine {kind}")


def discover() -> tuple[list[dict], list[str]]:
    """(packs, problems). A role or name claimed twice loads neither claimant."""
    candidates, problems, seen = [], [], set()
    for root in roots():
        try:
            folders = sorted(root.iterdir())
        except OSError:  # a missing or unreadable folder holds no packs
            continue
        for folder in folders:
            try:
                if not (folder / MANIFEST).is_file() or folder.resolve() in seen:
                    continue
            except OSError:  # a sibling folder this user cannot search holds no pack of theirs
                continue
            seen.add(folder.resolve())
            try:
                candidates.append(read_manifest(folder))
            except PackError as exc:
                problems.append(str(exc))
    packs = []
    for pack in candidates:
        kinds = {entry["kind"] for entry in pack["routines"]}
        clash = [other for other in candidates if other is not pack
                 and (other["role"] == pack["role"] or other["name"] == pack["name"]
                      or kinds & {entry["kind"] for entry in other["routines"]})]
        if clash:
            problems.append(f"PACK_CONFLICT: {pack['path']} and {clash[0]['path']} claim "
                            f"role {pack['role']}, name {pack['name']} or a routine kind")
        else:
            packs.append(pack)
    return packs, problems


def installed(role: str) -> dict:
    packs, _ = discover()
    for pack in packs:
        if pack["role"] == role:
            return pack
    raise PackError(f"PACK_NOT_INSTALLED: no loadable pack has role {role}")


def dod_lines(packs: list[dict]) -> list[str]:
    """Each loadable pack's definition-of-done items as task-file lines, tagged with its role."""
    return [f"- [ ] [{pack['role']}] {item}" for pack in packs for item in pack["dod"]]


def role_dir(cwd: Path, role: str) -> Path:
    installed(role)
    return state_dir(cwd) / role


def target(cwd: Path, role: str, relative: str) -> Path:
    """The file RELATIVE inside the role's folder; anything that leaves it is refused."""
    base = role_dir(cwd, role)
    given = Path(relative)
    if not relative or given.is_absolute() or ".." in given.parts or given.drive:
        raise PackError(f"PACK_WRITE_OUTSIDE: {relative!r} is not a plain path inside .nobrainer/{role}/")
    for folder in (base.parent, base):  # the state folder and the role folder must be real folders
        if folder.is_symlink():
            raise PackError(f"PACK_WRITE_OUTSIDE: {folder.name} is a symbolic link")
    path = base / given
    try:
        path.resolve().relative_to(base.resolve())
    except ValueError as exc:
        raise PackError(f"PACK_WRITE_OUTSIDE: {relative!r} resolves outside .nobrainer/{role}/") from exc
    return path


def write(cwd: Path, role: str, relative: str, data: bytes) -> Path:
    path = target(cwd, role, relative)
    try:
        write_atomic(path, data)
    except ConfigError as exc:
        raise PackError(f"PACK_WRITE_OUTSIDE: {exc}") from exc
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="installed packs and every manifest problem, as JSON")
    sub.add_parser("dod", help="the definition-of-done items installed packs add to every task")
    cmd = sub.add_parser("path", help="the state folder of an installed pack's role")
    cmd.add_argument("--role", required=True)
    cmd = sub.add_parser("write", help="write stdin to a file inside the role's state folder")
    cmd.add_argument("--role", required=True)
    cmd.add_argument("--path", required=True, help="path inside .nobrainer/<role>/")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            packs, problems = discover()
            print(json.dumps({"packs": packs, "problems": problems}, indent=2))
            return 1 if problems else 0
        if args.command == "dod":
            packs, problems = discover()
            for problem in problems:
                print(problem, file=sys.stderr)
            for line in dod_lines(packs):
                print(line)
            return 1 if problems else 0
        if args.command == "path":
            print(role_dir(args.cwd, args.role))
            return 0
        print(f"PACK_WRITTEN: {write(args.cwd, args.role, args.path, sys.stdin.buffer.read())}")
        return 0
    except PackError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
