#!/usr/bin/env python3
"""Find installed role packs and keep each one inside its own state folder.

A role pack is an installed skill folder that holds a `flow-pack.json` manifest. Flow
looks for packs in the skills folder it is installed in, in each folder named by
`$NOBRAINER_FLOW_PACK_PATH` (separated like PATH), then in the folders the user registered
with `add` (`flow_pack_registry.py`). A pack writes only under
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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_pack_registry as registry  # noqa: E402
from flow_config import ConfigError, state_dir, write_atomic  # noqa: E402
from flow_pack_manifest import MANIFEST, PackError, read_manifest  # noqa: E402

PATH_ENV = "NOBRAINER_FLOW_PACK_PATH"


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


def routine(kind: str, cwd: Path | None = None) -> dict:
    """The installed pack routine KIND with its prompt text; PACK_ROUTINE_UNKNOWN otherwise."""
    for pack in discover(cwd)[0]:
        for entry in pack["routines"]:
            if entry["kind"] == kind:
                text = Path(entry["prompt"]).read_text(encoding="utf-8")
                return {**entry, "role": pack["role"], "pack": pack["name"], "text": text}
    raise PackError(f"PACK_ROUTINE_UNKNOWN: no loadable pack registers routine {kind}")


def discover(cwd: Path | None = None) -> tuple[list[dict], list[str]]:
    """(packs, problems) for the project of CWD. A role or name claimed twice loads neither claimant."""
    candidates, problems, seen = [], [], set()

    def load(folder: Path) -> None:
        try:
            candidates.append(read_manifest(folder))
        except PackError as exc:
            problems.append(str(exc))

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
            load(folder)
    try:
        registered = registry.folders(cwd or Path.cwd())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        registered = []
        problems.append(f"PACK_REGISTRY_INVALID: {registry.file()}: {exc}")
    for folder in registered:
        if not (folder / MANIFEST).is_file():
            problems.append(f"PACK_MISSING: {folder} is registered but holds no {MANIFEST}; register its new folder "
                            f"with `flow_packs.py add`, or run `flow_packs.py remove {folder.name}`")
        elif folder.resolve() not in seen:
            seen.add(folder.resolve())
            load(folder)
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


def installed(role: str, cwd: Path | None = None) -> dict:
    packs, _ = discover(cwd)
    for pack in packs:
        if pack["role"] == role:
            return pack
    raise PackError(f"PACK_NOT_INSTALLED: no loadable pack has role {role}")


def add(cwd: Path, folder: Path, all_projects: bool = False) -> dict:
    """Register the pack in FOLDER for the project of CWD, replacing an older folder of the same name."""
    folder = Path(os.path.abspath(folder))
    pack = read_manifest(folder)
    registry.change(folder.name, None if all_projects else registry.project_key(cwd), folder)
    return pack


def dod_lines(packs: list[dict]) -> list[str]:
    """Each loadable pack's definition-of-done items as task-file lines, tagged with its role."""
    return [f"- [ ] [{pack['role']}] {item}" for pack in packs for item in pack["dod"]]


def role_dir(cwd: Path, role: str) -> Path:
    installed(role, cwd)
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
    cmd = sub.add_parser("check", help="validate one pack folder, for the pack's own tests")
    cmd.add_argument("folder", type=Path)
    for name, text in (("add", "register a pack folder for this project"),
                       ("remove", "drop a registration by the pack's name")):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("folder", type=Path if name == "add" else str, metavar="FOLDER" if name == "add" else "NAME")
        cmd.add_argument("--all-projects", action="store_true", help="for every project of this user")
    cmd = sub.add_parser("path", help="the state folder of an installed pack's role")
    cmd.add_argument("--role", required=True)
    cmd = sub.add_parser("write", help="write stdin to a file inside the role's state folder")
    cmd.add_argument("--role", required=True)
    cmd.add_argument("--path", required=True, help="path inside .nobrainer/<role>/")
    args = parser.parse_args(argv)
    try:
        if args.command in ("check", "add"):
            folder = Path(os.path.abspath(args.folder))
            pack = read_manifest(folder) if args.command == "check" else add(args.cwd, folder, args.all_projects)
            print(f"PACK_{'OK' if args.command == 'check' else 'ADDED'}: {pack['name']} ({pack['role']})")
            return 0
        if args.command == "remove":
            project = None if args.all_projects else registry.project_key(args.cwd)
            if not registry.change(args.folder, project, None):
                raise PackError(f"PACK_NOT_REGISTERED: {args.folder} is not registered "
                                f"for {'all projects' if args.all_projects else 'this project'}")
            print(f"PACK_REMOVED: {args.folder}; its files and `.nobrainer/` state stay")
            return 0
        if args.command == "list":
            packs, problems = discover(args.cwd)
            print(json.dumps({"packs": packs, "problems": problems}, indent=2))
            return 1 if problems else 0
        if args.command == "dod":
            packs, problems = discover(args.cwd)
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
