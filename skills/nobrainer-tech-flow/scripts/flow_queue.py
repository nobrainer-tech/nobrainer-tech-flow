#!/usr/bin/env python3
"""Pick the next task from the queue, so the model never sorts or filters it.

`next` reads open GitHub issues (`gh issue list`) when the tracker is `issues`, or task
files in `.nobrainer/tasks/` when it is `files`. Order: priority (labels P0-P3, `prio:P0` or
`priority: high|medium|low`; files: a `PRIORITY:` line), then oldest. Skipped: items
labelled or marked blocked, needs-decision or wontfix, items another runner claimed in
the last `--claim-hours`, and items without a DoD (listed as "write DoD first"). The
picked item is claimed under a lock in `.nobrainer/queue/`, so two runners never take
the same item. `release N [--claim-label in-progress]` drops a claim, and the label with it. The lock and claims are local to one checkout: when several
checkouts or cloud runs share a queue, pass `--claim-label in-progress` so the claim also
lives on the issue, where every run sees it; the label is a write to the tracker, so it
needs the user's `issues` consent (without it the claim stays local and a note says so). Items labelled `in-progress` or
`ready-to-merge` (files: `STATUS: IN_REVIEW`) are skipped. Exit 0 with one item, 4 when
nothing is ready.

Every item carries the four standard labels (references/issue-labels.md): `source:<who>`,
`type:<kind>`, a priority and `area:<name>` (or `area/<name>`; files: `SOURCE:`, `TYPE:`,
`PRIORITY:` and `AREA:` lines). An item missing one is still picked and listed as
`ADD_SOURCE`, `ADD_TYPE`, `ADD_PRIORITY` or `ADD_AREA`. One area at a time: `next` also
returns up to `--bundle N` (default 5; 0 turns it off) more ready items of the picked
item's area (`bundle`, with `bundle_titles`), in queue order, and claims them with it, so
one PR closes them all, one `Fixes #N` line each, every item's DoD checked on the PR head.
Items of different areas, and items without an area, are never bundled.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable, Collection
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_config import load, config_path, state_dir, write_atomic  # noqa: E402
from flow_dod import parse  # noqa: E402
from flow_lock import held  # noqa: E402
import flow_merge  # noqa: E402


def label_consent(cwd: Path, target: str | None = None) -> tuple[bool, str]:
    """A claim label writes to the issue tracker: it needs the user's `issues` consent for
    TARGET (`[host/]owner/name`), or for the repository `gh issue edit` would write to."""
    import consent_store  # noqa: PLC0415
    import flow_targets  # noqa: PLC0415
    from flow_gates import repo_of  # noqa: PLC0415

    repo = flow_targets.github_target(target) if target else repo_of("gh issue edit", str(cwd))
    if not repo:
        return False, "the repository could not be resolved"
    return consent_store.check(consent_store.project_identity(cwd), "issues", target=repo)

SKIP = {"blocked", "needs-decision", "wontfix", "duplicate", "on-hold", "in-progress", "ready-to-merge", "needs-review"}
PRIORITY_LABEL = re.compile(r"^(?:(?:prio(?:rity)?\s*[:/ -]?\s*)?p([0-3])|priority\s*[:/ -]?\s*(critical|high|medium|low))$", re.I)
WORDS = {"critical": 0, "high": 1, "medium": 2, "low": 3}
FILE_FIELD = re.compile(r"^(PRIORITY|STATUS|CREATED|AREA|TYPE|SOURCE):[ \t]*(\S.*)$", re.M)
DIMENSION_LABEL = re.compile(r"^(area|type|source)\s*[:/]\s*(\S.*)$", re.I)
BUNDLE_DEFAULT = 5


def dimension(labels: list[str], name: str) -> str | None:
    """The value of a `<name>:<value>` label (area, type or source), lowercased; None without one."""
    for label in labels:
        match = DIMENSION_LABEL.match(label.strip())
        if match and match.group(1).lower() == name:
            return match.group(2).strip().lower()
    return None


def area(labels: list[str]) -> str | None:
    """The item's area from an `area:<name>` label, lowercased; None without one."""
    return dimension(labels, "area")


def priority(labels: list[str]) -> int:
    best = 9
    for label in labels:
        match = PRIORITY_LABEL.match(label.strip())
        if match:
            best = min(best, int(match.group(1)) if match.group(1) else WORDS[match.group(2).lower()])
    return best


def from_issues(cwd: Path, raw: str | None) -> list[dict]:
    if raw is None:
        done = subprocess.run(["gh", "issue", "list", "--state", "open", "--limit", "200", "--json",
                               "number,title,labels,createdAt,body"], cwd=cwd, capture_output=True,
                              text=True, check=False)
        if done.returncode != 0:
            raise RuntimeError(done.stderr.strip() or "gh issue list failed")
        raw = done.stdout
    items = []
    for issue in json.loads(raw):
        labels = [label["name"] if isinstance(label, dict) else str(label) for label in issue.get("labels", [])]
        items.append({"id": str(issue["number"]), "title": issue.get("title", ""), "labels": labels,
                      "created": issue.get("createdAt", ""), "has_dod": bool(parse(issue.get("body") or ""))})
    return items


def from_files(folder: Path) -> list[dict]:
    items = []
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else ():
        text = path.read_text(encoding="utf-8", errors="replace")
        fields = {key: value.strip() for key, value in FILE_FIELD.findall(text)}
        status = fields.get("STATUS", "OPEN").lower().replace("_", "-")
        if status in ("complete", "done", "closed"):
            continue
        labels = [f"prio:P{fields['PRIORITY'].lstrip('Pp')}"] if fields.get("PRIORITY") else []
        labels += [f"{key.lower()}:{fields[key]}" for key in ("AREA", "TYPE", "SOURCE") if fields.get(key)]
        if status in SKIP or status in ("owner-decision-required", "in-review"):
            labels.append("blocked")
        title = next((line.lstrip("# ").strip() for line in text.splitlines() if line.startswith("#")), path.stem)
        items.append({"id": path.stem, "title": title, "labels": labels,
                      "created": fields.get("CREATED") or str(int(path.stat().st_mtime)),
                      "has_dod": bool(parse(text))})
    return items


def issues_with_open_prs(cwd: Path) -> set[str] | None:
    """Issues an open PR already closes: they resume on that PR, never join another bundle.
    None when GitHub cannot be read."""
    done = subprocess.run(["gh", "pr", "list", "--state", "open", "--limit", "500", "--json",
                           "url,closingIssuesReferences"], cwd=cwd, capture_output=True, text=True, check=False)
    try:
        prs = json.loads(done.stdout) if done.returncode == 0 else None
    except ValueError:
        prs = None
    if not isinstance(prs, list):
        return None
    return {str(ref["number"]) for pr in prs for ref in flow_merge.own_refs(pr)}


def queue_lock(folder: Path, wait: float = 10.0):
    """An OS-held lock on `queue/lock`: released when the holder exits, never unlinked, so two
    runners can never both think they hold it."""
    return held(folder / "lock", wait, what="the queue lock")


def read_claims(folder: Path) -> dict:
    path = folder / "claims.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        return {}


def pick(items: list[dict], claims: dict, claim_hours: float, extra_skip: str | None = None) -> tuple[dict | None, list[dict]]:
    now = time.time()
    live = {key for key, at in claims.items() if now - at < claim_hours * 3600}
    ready, missing_dod = [], []
    for item in items:
        skip = SKIP | ({extra_skip.lower()} if extra_skip else set())
        if {label.lower() for label in item["labels"]} & skip or item["id"] in live:
            continue
        (ready if item["has_dod"] else missing_dod).append(item)
    ready.sort(key=lambda item: (priority(item["labels"]), item["created"], item["id"]))
    return (ready[0] if ready else None), missing_dod


def same_area(chosen: dict, items: list[dict], claims: dict, claim_hours: float, limit: int,
              extra_skip: str | None = None) -> list[dict]:
    """Up to LIMIT more ready items of CHOSEN's area, in queue order; none without an area."""
    topic = area(chosen["labels"])
    if not topic or limit <= 0:
        return []
    rest = [item for item in items if item["id"] != chosen["id"] and area(item["labels"]) == topic]
    found = []
    while len(found) < limit:
        nxt, _ = pick(rest, {**claims, **{item["id"]: time.time() for item in found}}, claim_hours, extra_skip)
        if nxt is None:
            break
        found.append(nxt)
        rest = [item for item in rest if item["id"] != nxt["id"]]
    return found


def main(argv: list[str] | None = None, *, before_claim: Callable[[dict, bool], None] | None = None,
         exclude: Collection[str] = ()) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    nxt = sub.add_parser("next")
    nxt.add_argument("--source", choices=("auto", "issues", "files"), default="auto")
    nxt.add_argument("--issues-json", type=Path, help="read issues from this file instead of gh")
    nxt.add_argument("--claim-hours", type=float, default=12.0)
    nxt.add_argument("--no-claim", action="store_true", help="preview only")
    nxt.add_argument("--claim-label", help="also label the picked issue (e.g. in-progress) so other "
                     "checkouts and cloud runs skip it; needs the issues consent")
    nxt.add_argument("--bundle", type=int, default=BUNDLE_DEFAULT, metavar="N",
                     help="also take up to N more ready items of the same area for one PR (0: off)")
    release = sub.add_parser("release")
    release.add_argument("id")
    release.add_argument("--claim-label", help="also remove this label from the issue")
    args = parser.parse_args(argv)
    folder = state_dir(args.cwd) / "queue"
    try:
        with queue_lock(folder):
            claims = read_claims(folder)
            if args.command == "release":
                claims.pop(args.id, None)
                write_atomic(folder / "claims.json", json.dumps(claims) + "\n")
                allowed, reason = label_consent(args.cwd) if args.claim_label else (False, "")
                if args.claim_label and not allowed:
                    print(f"CLAIM_LABEL_KEPT: {reason}; remove the label by hand or record the issues consent",
                          file=sys.stderr)
                elif args.claim_label:
                    removed = subprocess.run(["gh", "issue", "edit", args.id, "--remove-label", args.claim_label],
                                             cwd=args.cwd, capture_output=True, text=True, check=False)
                    if removed.returncode != 0:
                        print(f"CLAIM_LABEL_NOT_REMOVED: {removed.stderr.strip()[:200]}", file=sys.stderr)
                        return 2
                print(f"RELEASED: {args.id}")
                return 0
            source = args.source
            if source == "auto":
                status, document = load(config_path(args.cwd))
                source = document["tracker"]["mode"] if status == "V2" else "files"
                if source == "off":
                    print("QUEUE_OFF: tracker.mode is off")
                    return 4
            if source == "issues":
                raw = args.issues_json.read_text(encoding="utf-8") if args.issues_json else None
                items = from_issues(args.cwd, raw)
            else:
                items = from_files(state_dir(args.cwd) / "tasks")
            eligible = [item for item in items if item["id"] not in exclude]
            chosen, missing = pick(eligible, claims, args.claim_hours, args.claim_label)
            for item in missing:
                print(f"WRITE_DOD_FIRST: {item['id']} {item['title']}")
            if chosen is None:
                print("QUEUE_EMPTY: nothing ready")
                return 4
            args.bundle = min(args.bundle, 9)  # GitHub links at most 10 issues to one PR
            busy: set[str] | None = set()
            if args.bundle > 0 and source == "issues" and not args.issues_json:
                busy = issues_with_open_prs(args.cwd)
                if busy is None:
                    print("BUNDLE_SKIPPED: open pull requests could not be read; one item only", file=sys.stderr)
            others = [item for item in eligible if item["id"] not in busy] if busy is not None else []
            bundle = same_area(chosen, others, claims, args.claim_hours, args.bundle, args.claim_label)
            for item in (chosen, *bundle):
                if priority(item["labels"]) == 9:
                    print(f"ADD_PRIORITY: {item['id']} {item['title']}", file=sys.stderr)
                for name in ("area", "type", "source"):
                    if dimension(item["labels"], name) is None:
                        print(f"ADD_{name.upper()}: {item['id']} {item['title']}", file=sys.stderr)
            result = {"next": chosen["id"], "title": chosen["title"], "source": source,
                      "priority": priority(chosen["labels"]), "area": area(chosen["labels"]),
                      "type": dimension(chosen["labels"], "type")}
            if bundle:
                result["bundle"] = [item["id"] for item in bundle]
                result["bundle_titles"] = {item["id"]: item["title"] for item in bundle}
            if not args.no_claim:
                allowed, reason = label_consent(args.cwd) if args.claim_label and source == "issues" else (False, "")
                if before_claim:
                    before_claim(result, allowed)
                if args.claim_label and source == "issues" and not allowed:
                    print(f"CLAIM_LABEL_SKIPPED: {reason}; claimed in this checkout only", file=sys.stderr)
                elif args.claim_label and source == "issues":
                    # The shared claim first: a failure takes back the labels it added and
                    # leaves no local claim behind.
                    done: list[str] = []
                    for item in (chosen, *bundle):
                        labelled = subprocess.run(["gh", "issue", "edit", item["id"], "--add-label", args.claim_label],
                                                  cwd=args.cwd, capture_output=True, text=True, check=False)
                        if labelled.returncode != 0:
                            print(f"CLAIM_LABEL_FAILED: {labelled.stderr.strip()[:200]}", file=sys.stderr)
                            for number in done:
                                undone = subprocess.run(["gh", "issue", "edit", number, "--remove-label",
                                                         args.claim_label], cwd=args.cwd, capture_output=True,
                                                        text=True, check=False)
                                if undone.returncode != 0:
                                    print(f"CLAIM_LABEL_LEFT: {number} keeps {args.claim_label}; release it with "
                                          f"flow_queue.py release {number}", file=sys.stderr)
                            return 2
                        done.append(item["id"])
                for item in (chosen, *bundle):
                    claims[item["id"]] = time.time()
                write_atomic(folder / "claims.json", json.dumps(claims) + "\n")
            print(json.dumps(result))
            return 0
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"QUEUE_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
