"""Read and validate one role pack's `flow-pack.json`.

A manifest declares what the pack adds; it can never grant anything. An unknown key is an
error, so a typo is found, except in a pack made for a newer Flow, which is told to update.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routine_templates import KINDS as FLOW_KINDS  # noqa: E402

MANIFEST = "flow-pack.json"
VERSION = 1
KEYS = {"flow_pack", "name", "role", "description", "requires_flow", "dod", "checks", "routines"}
MAX_DOD_ITEMS, MAX_ITEM_CHARS, MAX_ROUTINES, MAX_CHECKS = 20, 300, 5, 20
PERMISSION_KEYS = {"consent", "consents", "permission", "permissions", "allow", "grants"}
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ROLE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
RELEASE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
# Flow's own folders and files under .nobrainer/; a pack role may not take one of them.
RESERVED_ROLES = {"autopilot", "consents", "dod", "evidence", "fix-mode", "flow", "goal", "guard-strict",
                  "packs", "protected-paths", "queue", "routines", "tasks", "tmp"}


class PackError(ValueError):
    pass


def flow_release() -> str:
    return (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip().split("-")[0]


def check_release(folder: Path, needs: object) -> None:
    """Refuse a pack made for a newer Flow by naming that release. This runs before any other
    check: what a newer manifest holds may look wrong to this Flow only because it is older."""
    wanted = RELEASE.match(needs) if isinstance(needs, str) else None
    if not wanted:
        raise PackError(f"PACK_INVALID: {folder.name}: requires_flow must be a release such as 2.16.0")
    try:
        have = flow_release()
        older = tuple(map(int, RELEASE.match(have).groups())) < tuple(map(int, wanted.groups()))
    except (OSError, AttributeError) as exc:
        raise PackError(f"PACK_NEEDS_FLOW: {folder.name}: needs Flow {needs} and this copy has no readable "
                        "VERSION file") from exc
    if older:
        raise PackError(f"PACK_NEEDS_FLOW: {folder.name}: needs Flow {needs} or later and this is {have}; update Flow")


def read_manifest(folder: Path) -> dict:
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PackError(f"PACK_INVALID: {folder.name}: unreadable {MANIFEST} ({exc})") from exc
    if not isinstance(data, dict):
        raise PackError(f"PACK_INVALID: {folder.name}: {MANIFEST} must be a JSON object")
    if "requires_flow" in data:
        check_release(folder, data["requires_flow"])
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
    checks = data.get("checks", [])
    if not isinstance(checks, list) or len(checks) > MAX_CHECKS or not all(
            isinstance(item, str) and NAME.match(item) and len(item) <= 64 for item in checks) \
            or len(set(checks)) != len(checks):
        raise PackError(f"PACK_INVALID: {folder.name}: checks must be a list of at most {MAX_CHECKS} different "
                        "kebab-case names")
    return {"name": name, "role": role, "description": data.get("description", ""), "checks": checks,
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
