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


def check_blockers(rollup: list | None) -> list[str]:
    """Checks on the head that are not done: failing, cancelled, timed out or still pending.
    A check reported more than once (a re-run, or a job moved to another runner) counts by
    its latest start. A missing rollup adds nothing; the merge state still applies."""
    latest: dict[str, dict] = {}
    for item in rollup or []:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("context") or "unnamed check")
            key = f"{item.get('workflowName') or ''}/{name}"
            if key not in latest or str(item.get("startedAt") or "") >= str(latest[key].get("startedAt") or ""):
                latest[key] = item
    failed, pending = [], []
    for key, item in sorted(latest.items()):
        name = key.split("/", 1)[1]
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
