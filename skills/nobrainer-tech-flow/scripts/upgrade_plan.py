#!/usr/bin/env python3
"""Read-only upgrade plan for a copied Flow installation, from three states.

``install_skills.py --mode copy`` treats any difference between an installed copy and
the new source as one conflict for the whole skill. This tool compares each file in
three states instead: the release the copy was installed from (the base), the
installed copy and the new release. It tells an upstream change from a local edit,
so only a file changed on both sides is a conflict. It never writes, deletes or
merges anything.

Exit codes: 0 the plan needs no decision, 1 a conflict or an unknown file needs one,
2 unusable input.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
from pathlib import Path

JUNK_DIRECTORIES = frozenset({"__pycache__"})
JUNK_FILES = frozenset({".DS_Store", "Thumbs.db"})
ORDER = ("TAKE_UPSTREAM", "KEEP_LOCAL", "CONFLICT", "UNKNOWN", "UNMANAGED")
HELD = frozenset({"KEEP_LOCAL", "CONFLICT", "UNKNOWN", "UNMANAGED"})
Entry = tuple[str, bool, str]


class PlanError(Exception):
    pass


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def raise_error(error: OSError) -> None:
    raise error


def skill_entries(skill: Path) -> dict[str, Entry]:
    """Folders, files and links of one skill directory, never following a link.

    A file is its content and executable bit: a release unpacked from an archive may
    carry other permission bits than the copy, and those do not change what runs.
    Folders count too, so a local folder where a release puts a file is a conflict.
    A folder that cannot be read stops the plan instead of looking deleted.
    """

    entries: dict[str, Entry] = {}
    for current, directories, files in os.walk(skill, onerror=raise_error, followlinks=False):
        here = Path(current)
        kept = []
        for name in sorted(directories):
            path = here / name
            if os.path.islink(path):
                entries[path.relative_to(skill).as_posix()] = ("link", False, os.readlink(path))
            elif name not in JUNK_DIRECTORIES:
                entries[path.relative_to(skill).as_posix()] = ("folder", False, "")
                kept.append(name)
        directories[:] = kept
        for name in sorted(files):
            if name in JUNK_FILES:
                continue
            path = here / name
            relative = path.relative_to(skill).as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                entries[relative] = ("link", False, os.readlink(path))
            elif stat.S_ISREG(mode):
                entries[relative] = ("file", bool(mode & 0o111), digest(path))
            else:
                raise PlanError(f"unsupported entry: {path}")
    return entries


def skill_names(root: Path) -> set[str]:
    return {item.name for item in root.iterdir() if item.is_dir() and not item.is_symlink()
            and item.name not in JUNK_DIRECTORIES}


def tree(root: Path | None, names: set[str], role: str) -> dict[str, Entry]:
    entries: dict[str, Entry] = {}
    if root is None:
        return entries
    for name in sorted(names):
        skill = root / name
        if skill.is_symlink():
            if role == "installed":
                raise PlanError(f"installed skill is a link, not a copy: {name}; it updates with its source")
            raise PlanError(f"{role} skill is a link: {name}")
        # The skill folder is an entry too, so a local file at a skill's name is seen.
        if skill.is_dir():
            entries[name] = ("folder", False, "")
            entries.update({f"{name}/{path}": entry for path, entry in skill_entries(skill).items()})
        elif skill.exists():
            mode = skill.lstat().st_mode
            if not stat.S_ISREG(mode):
                raise PlanError(f"unsupported entry: {skill}")
            entries[name] = ("file", bool(mode & 0o111), digest(skill))
    return entries


def decide(base: Entry | None, installed: Entry | None, new: Entry | None, has_base: bool) -> str:
    if installed == new:
        return "CURRENT"
    if not has_base:
        return "UNKNOWN"
    if installed == base:
        return "TAKE_UPSTREAM"
    if base is None and new is None:
        return "UNMANAGED"
    if new == base:
        return "KEEP_LOCAL"
    return "CONFLICT"


def plan(base: Path | None, installed: Path, new: Path) -> dict[str, str]:
    for role, root in (("base", base), ("installed", installed), ("new", new)):
        if root is not None and not root.is_dir():
            raise PlanError(f"{role} is not a directory: {root}")
    # Only skills that a release ships are Flow's; other folders in the installed root
    # belong to someone else and are never read.
    names = skill_names(new) | (skill_names(base) if base else set())
    trees = [tree(base, names, "base"), tree(installed, names, "installed"), tree(new, names, "new")]
    paths = sorted(set().union(*trees))
    decisions = {path: decide(*(t.get(path) for t in trees), base is not None) for path in paths}
    # Taking a folder's removal or replacement deletes what lies under it, so it is safe
    # only when nothing there is kept or undecided. Deepest paths first, so a nested
    # folder's conflict reaches the folders above it.
    for path in reversed(paths):
        removes_folder = trees[1].get(path, ("",))[0] == "folder" and trees[2].get(path, ("",))[0] != "folder"
        if decisions[path] == "TAKE_UPSTREAM" and removes_folder and any(
                other.startswith(path + "/") and decisions[other] in HELD for other in paths):
            decisions[path] = "CONFLICT"
    # Taking a path below a folder the copy keeps as a file or link, or keeps deleted,
    # would remove that entry or undo that deletion, so such a path is held too.
    for path in paths:
        parts = path.split("/")
        ancestors = ("/".join(parts[:depth]) for depth in range(1, len(parts)))
        if decisions[path] == "TAKE_UPSTREAM" and any(
                decisions.get(a) in HELD and trees[1].get(a, ("absent",))[0] != "folder" for a in ancestors):
            decisions[path] = "CONFLICT"
    return decisions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path, help="skills directory of the release this copy was installed from")
    parser.add_argument("--installed", type=Path, required=True, help="skills directory of the copied installation")
    parser.add_argument("--new", type=Path, required=True, help="skills directory of the new release")
    args = parser.parse_args(argv)
    try:
        decisions = plan(args.base, args.installed, args.new)
    except (OSError, PlanError) as error:
        print(f"PLAN_ERROR: {error}", file=sys.stderr)
        return 2
    print(f"UPGRADE_PLAN base={'given' if args.base else 'none'} (read-only: nothing was written)")
    for kind in ORDER:
        for path, decision in decisions.items():
            if decision == kind:
                print(f"{kind} {path}")
    counts = {kind: list(decisions.values()).count(kind) for kind in ("CURRENT", *ORDER)}
    print("SUMMARY " + " ".join(f"{kind.lower()}={count}" for kind, count in counts.items()))
    if args.base is None:
        print("NOTE: without --base every changed file is UNKNOWN: a local edit and an upstream change look the same.")
    else:
        print("NOTE: TAKE_UPSTREAM marks only files identical to the base, so taking the new version loses no "
              "local edit; a base from another release can turn an upstream change into KEEP_LOCAL or "
              "CONFLICT, never mark a local edit for replacement.")
    return 1 if counts["CONFLICT"] or counts["UNKNOWN"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
