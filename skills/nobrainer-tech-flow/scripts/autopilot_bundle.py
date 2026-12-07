"""Ready items of one area worked as one branch and one PR by the autopilot runner.

The queue (flow_queue.py next) returns the lead item and up to N more of its area in
`bundle`. The runner works them under the lead's worktree and branch, opens one PR with one
`Fixes #N` line per issue, and needs every item's DoD to pass on the head. The agent drops
an item that turns out to touch other files by printing `UNBUNDLE: <id>`; the runner then
releases that item for a later run.
"""

from __future__ import annotations

import re

UNBUNDLE = re.compile(r"^[ \t]*UNBUNDLE:[ \t]*#?(.+?)[ \t]*$", re.M)  # whole line: task ids may hold spaces


def members(picked: dict) -> list[str]:
    """The lead item first, then the rest of its bundle."""
    return [picked["next"], *picked.get("bundle", [])]


def keys(picked: dict, items: list[str] | None = None) -> dict[str, str]:
    """flow_merge's DoD key of each item (all members by default): `issue-N` or `file-<stem>`."""
    prefix = "issue-" if picked["source"] == "issues" else "file-"
    return {item: prefix + item for item in (members(picked) if items is None else items)}


def ref(picked: dict, item_id: str) -> str:
    return f"issue #{item_id}" if picked["source"] == "issues" else f"task file {item_id}.md"


def brief(picked: dict) -> str:
    """The extra brief for the bundled items; empty without a bundle."""
    others = picked.get("bundle") or []
    if not others:
        return ""
    titles = picked.get("bundle_titles") or {}
    listed = "; ".join(f"{ref(picked, item)}: {titles.get(item, '')}".rstrip(": ") for item in others)
    return (f" In the same branch and commit series, also work on these items of the same area "
            f"({picked.get('area') or 'unnamed'}): {listed}. Every item's DoD must pass. If one of them "
            "turns out to touch other files or another topic, leave it out and print one line "
            "'UNBUNDLE: <its id>'.")


def dropped(output: str, picked: dict) -> list[str]:
    """Bundled items the agent left out (never the lead)."""
    bundle = picked.get("bundle") or []
    return [item for item in dict.fromkeys(UNBUNDLE.findall(output)) if item in bundle]


def verdict(verdicts: list[str], for_a_person: tuple[str, ...]) -> str:
    """One verdict for the PR: a person's verdict first, then the first failure, else PASS."""
    return (next((v for v in verdicts if v in for_a_person), None)
            or next((v for v in verdicts if v != "PASS"), "PASS"))


def links(picked: dict) -> str:
    """The PR body's first lines: `Fixes #N` per issue; a task file closes no issue."""
    if picked["source"] == "issues":
        return "\n".join(f"Fixes #{item}" for item in members(picked))
    return "\n".join(f"Task file `.nobrainer/tasks/{item}.md`" for item in members(picked))


def title(picked: dict) -> str:
    extra = len(picked.get("bundle") or [])
    return picked["title"] + (f" (+{extra} more in area {picked.get('area')})" if extra else "")
