#!/usr/bin/env python3
"""The standard issue labels: who raised it, what kind of change, how urgent, which area.

Every issue carries one label of each dimension (references/issue-labels.md):

    source:<who>    owner, agent, routine, review, customer, partner
    type:<kind>     fix, feature, core, docs
    prio:P0..P3     P0 blocks work or sales now, P1 today, P2 normal, P3 someday
    area:<name>     one part of this repository, from its folder layout

`areas` proposes area names from the folder layout (top-level folders; one level deeper
inside container folders such as `apps/`, `packages/`, `services/`, `skills/` or `src/`).
`sync` creates or updates the standard labels (and `--areas`) in the repository named by
`origin`; it is a dry run until `--apply`, and writing labels needs the `issues` consent.
`audit` lists open issues that miss a dimension, so the queue can be completed. The
queue (flow_queue.py) bundles ready items of one area into one PR.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from autopilot_github import origin_repo as origin  # noqa: E402
from flow_queue import label_consent  # noqa: E402

STANDARD = {
    "source:owner": ("5319E7", "Source: the owner asked for it or wrote it"),
    "source:agent": ("1D76DB", "Source: an AI agent found it while working"),
    "source:routine": ("0E8A16", "Source: a scheduled routine or monitoring check"),
    "source:review": ("FBCA04", "Source: a code review (bot or person)"),
    "source:customer": ("D93F0B", "Source: a buyer, user or support request"),
    "source:partner": ("C5DEF5", "Source: a collaborator or client team"),
    "type:fix": ("B60205", "Type: something is broken and gets repaired"),
    "type:feature": ("0E8A16", "Type: new or changed behaviour for users"),
    "type:core": ("5319E7", "Type: architecture, infrastructure, CI, dependencies, refactor"),
    "type:docs": ("0075CA", "Type: documentation or content only"),
    "prio:P0": ("B60205", "Priority P0: blocks work or sales, now"),
    "prio:P1": ("D93F0B", "Priority P1: today"),
    "prio:P2": ("FBCA04", "Priority P2: normal"),
    "prio:P3": ("C2E0C6", "Priority P3: someday"),
}
SOURCES = ("owner", "agent", "routine", "review", "customer", "partner")
TYPES = ("fix", "feature", "core", "docs")
AREA_COLOR, AREA_DESCRIPTION = "8A8F98", "Area: issues of one area go into one PR"
CONTAINERS = {"apps", "packages", "services", "skills", "src", "modules", "libs", "lib", "plugins", "components"}
IGNORED = {"node_modules", "dist", "build", "out", "coverage", "vendor", "venv", "tmp", "public", "static",
           "assets", "__pycache__", "target", "bin", "obj"}


def slug(name: str) -> str:
    """An area name as a label value: lower case, words joined by dashes."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def areas(root: Path) -> list[str]:
    """Area names proposed from the folder layout; the project may rename or merge them."""
    found: list[str] = []
    for top in sorted(p for p in root.iterdir() if p.is_dir()):
        if top.name.startswith((".", "_")) or top.name in IGNORED:
            continue
        inner = [p for p in sorted(top.iterdir()) if p.is_dir() and not p.name.startswith((".", "_"))
                 and p.name not in IGNORED] if top.name in CONTAINERS else []
        found += [slug(p.name) for p in inner] or [slug(top.name)]
    return sorted(dict.fromkeys(name for name in found if name))


def missing(labels: list[str]) -> list[str]:
    """The standard dimensions an issue's labels lack or break: each needs exactly one
    canonical label (`source:owner`, `type:fix`, `prio:P1`, `area:web`). The queue still
    reads older forms such as `P2`; the audit asks for the standard one."""
    allowed = {"source": SOURCES, "type": TYPES, "prio": ("P0", "P1", "P2", "P3")}
    gaps = []
    for name in ("source", "type", "prio", "area"):
        values = [label.split(":", 1)[1] for label in labels if label.lower().startswith(name + ":")]
        if name == "area":
            ok = len(values) == 1 and values[0] != "" and slug(values[0]) == values[0]
        else:
            ok = len(values) == 1 and values[0] in allowed[name]
        if not ok:
            gaps.append(name)
    return gaps


def gh(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], cwd=cwd, capture_output=True, text=True, check=False)


def sync(cwd: Path, extra: list[str], apply: bool) -> int:
    wanted = {name: STANDARD[name] for name in STANDARD}
    wanted.update({f"area:{slug(name)}": (AREA_COLOR, AREA_DESCRIPTION) for name in extra if slug(name)})
    if not apply:
        for name in wanted:
            print(f"WOULD_SYNC: {name}")
        print("nothing was written; add --apply to create or update the labels")
        return 0
    repo = origin(cwd)
    if not repo:
        print("LABELS_NOT_SYNCED: no GitHub repository behind origin", file=sys.stderr)
        return 2
    allowed, reason = label_consent(cwd, repo)
    if not allowed:
        print(f"LABELS_NOT_SYNCED: {reason}; record the issues consent first", file=sys.stderr)
        return 2
    failed = 0
    for name, (color, description) in wanted.items():
        done = gh(cwd, "label", "create", name, "--repo", repo, "--color", color, "--description", description,
                  "--force")
        failed += done.returncode != 0
        print(f"{'SYNCED' if done.returncode == 0 else 'SYNC_FAILED'}: {name}")
    return 2 if failed else 0


def audit(cwd: Path, raw: str | None) -> int:
    if raw is None:
        repo = origin(cwd)
        if not repo:
            print("AUDIT_ERROR: no GitHub repository behind origin", file=sys.stderr)
            return 2
        done = gh(cwd, "issue", "list", "--repo", repo, "--state", "open", "--limit", "10000",
                  "--json", "number,title,labels")
        if done.returncode != 0:
            print(f"AUDIT_ERROR: {done.stderr.strip()[:200]}", file=sys.stderr)
            return 2
        raw = done.stdout
    gaps = 0
    for issue in json.loads(raw):
        labels = [label["name"] if isinstance(label, dict) else str(label) for label in issue.get("labels", [])]
        lacks = missing(labels)
        if lacks:
            gaps += 1
            print(f"MISSING {','.join(lacks)}: #{issue['number']} {issue.get('title', '')}")
    print(f"AUDIT: {gaps} open issue(s) miss a standard label")
    return 1 if gaps else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("standard", help="print the standard labels as JSON")
    sub.add_parser("areas", help="propose area names from the folder layout")
    run = sub.add_parser("sync", help="create or update the standard labels; dry run until --apply")
    run.add_argument("--areas", default="", help="comma-separated area names to add as area:<name>")
    run.add_argument("--apply", action="store_true")
    check = sub.add_parser("audit", help="list open issues that miss a standard label")
    check.add_argument("--issues-json", type=Path, help="read issues from this file instead of gh")
    args = parser.parse_args(argv)
    if args.command == "standard":
        print(json.dumps({name: {"color": c, "description": d} for name, (c, d) in STANDARD.items()}, indent=2))
        return 0
    if args.command == "areas":
        print("\n".join(areas(args.cwd)))
        return 0
    if args.command == "sync":
        return sync(args.cwd, [a for a in args.areas.split(",") if a.strip()], args.apply)
    return audit(args.cwd, args.issues_json.read_text(encoding="utf-8") if args.issues_json else None)


if __name__ == "__main__":
    raise SystemExit(main())
