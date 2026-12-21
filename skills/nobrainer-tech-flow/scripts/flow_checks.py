#!/usr/bin/env python3
"""Checks on a pull request's head that hold its merge, read from `statusCheckRollup`.

GitHub's merge state only looks at required checks, so in a repository with none a
cancelled CI run left the merge state `UNSTABLE` and `flow_merge.py check` printed
`MERGE_READY` (nobrainer-harness#1230, nobrainer-tech-flow#295). Every check counts here.
"""

from __future__ import annotations

import re

CHECK_DONE = ("SUCCESS", "NEUTRAL", "SKIPPED")  # NEUTRAL: CodeRabbit's "skipping" check run
NOT_AWAITED = re.compile(r"(?i)coderabbit")  # never waited for (owner, 2026-12-07); its failure still counts


RUN_ID = re.compile(r"/actions/runs/(\d+)/")


def current(rollup: list | None) -> list[dict]:
    """The checks that still count. Checks that share a workflow and name are independent
    (matrix jobs may share a display name) unless they come from different workflow runs:
    then only the newest run counts, as when a job is re-dispatched to another runner. A
    check whose run cannot be told counts as it is, so a doubt holds the merge."""
    groups: dict[str, list[dict]] = {}
    for item in rollup or []:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("context") or "unnamed check")
            groups.setdefault(f"{item.get('workflowName') or ''}/{name}", []).append(item | {"name": name})
    kept = []
    for items in groups.values():
        runs = [RUN_ID.search(str(i.get("detailsUrl") or "")) for i in items]
        if len(items) > 1 and all(runs) and len({r.group(1) for r in runs}) > 1:
            newest = max(int(r.group(1)) for r in runs)
            items = [i for i, r in zip(items, runs) if int(r.group(1)) == newest]
        kept += items
    return sorted(kept, key=lambda i: i["name"])


def check_blockers(rollup: list | None) -> list[str]:
    """Checks on the head that are not done: failing, cancelled, timed out or still pending.
    A missing rollup adds nothing; the merge state still applies."""
    failed, pending = [], []
    for item in current(rollup):
        name = item["name"]
        if item.get("__typename") == "StatusContext":
            state = str(item.get("state") or "").upper()
            done, waiting = state == "SUCCESS", state in ("PENDING", "EXPECTED", "")
        else:
            state = str(item.get("conclusion") or "").upper()
            waiting = str(item.get("status") or "").upper() != "COMPLETED"
            done = not waiting and state in CHECK_DONE
        if done or (waiting and NOT_AWAITED.search(name)):
            continue
        (pending if waiting else failed).append(name if waiting else f"{name} ({state.lower() or 'no result'})")
    blockers = []
    if failed:
        blockers.append(f"check(s) not passed on the head: {', '.join(failed)}; re-run or fix them")
    if pending:
        blockers.append(f"check(s) still running on the head: {', '.join(pending)}")
    return blockers
