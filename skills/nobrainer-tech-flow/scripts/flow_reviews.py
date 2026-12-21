#!/usr/bin/env python3
"""Does an automatic review, or its author's verdict, cover a pull request's head?

A review bot audits, the author judges, in at most three rounds. After a review the author
answers on the PR with one line per finding, `VALID finding <n>: <reason>` or
`NOT_VALID finding <n>: <reason>`, pushes the fixes and closes with one decision:

    DECISION: PUBLISH <head sha>     the fixes are small or nothing valid was left
    DECISION: RE_REVIEW <head sha>   the fixes change behaviour: review the new head

`PUBLISH` counts as the review of that head when the PR's author posted it, can write to the
repository, and an automatic review of an earlier head came before it (#299). Without a SHA it
must be newer than the head commit. A head that only took its base branch in, with a clean
automatic merge, keeps the earlier head's review. A PR no automatic reviewer has touched is not
held here: a pending review request and open threads still hold it in flow_merge.py.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

MAX_ROUNDS = 3
CODEX = "chatgpt-codex-connector"
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")  # an outside author cannot approve their own PR
CODEX_STATE = re.compile(r"codex-review-state:v1 (\{.*?\}) -->", re.S)
CODEX_TIME = re.compile(r'datetime="([^"]+)"')
FALLBACK = re.compile(r"<!-- nb-fallback-review head=([0-9a-f]{40}) [^>]*?verdict=(approve|changes) -->")
DECISION = re.compile(r"^[ \t>*_`]*DECISION:[ \t]*(PUBLISH|RE_REVIEW)\b[ \t]*([0-9a-f]{7,40})?", re.M)
VERDICT = re.compile(r"^[ \t>*_`-]*((?:NOT_)?VALID\b[^\n]*)", re.M)
EPOCH = datetime.min.replace(tzinfo=timezone.utc)


def _login(node: dict) -> str:
    return str((node.get("author") or {}).get("login") or "").removesuffix("[bot]")


def _time(value: object) -> datetime:
    try:
        found = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return EPOCH
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def automatic_reviews(facts: dict) -> list[tuple[datetime, str, str]]:
    """(when, head sha, outcome) of each finished automatic review: the Codex connector's, and
    the marked fallback review (references/fallback-review.md) a repository writer posted."""
    found = []
    for review in facts.get("reviews") or []:
        sha = (review.get("commit") or {}).get("oid")
        if _login(review) == CODEX and sha and review.get("state") != "PENDING":
            found.append((_time(review.get("submittedAt")), sha, "reviewed"))
    for comment in facts.get("comments") or []:
        body, when = comment.get("body") or "", _time(comment.get("createdAt"))
        if _login(comment) == CODEX:
            match = CODEX_STATE.search(body)
            try:
                state = (json.loads(match[1]).get("code_review") or {}) if match else {}
            except ValueError:
                state = {}
            if state.get("status") == "completed" and state.get("commit_sha"):
                edited = CODEX_TIME.search(body)  # Codex edits one comment for every round
                found.append((_time(edited[1]) if edited else when, state["commit_sha"], "reviewed"))
        elif comment.get("authorAssociation") in TRUSTED:
            found += [(when, sha, verdict) for sha, verdict in FALLBACK.findall(body)]
    return sorted(found)


def _decision(facts: dict, head: str, after: datetime) -> tuple[str | None, list[str]]:
    """The author's newest decision posted later than AFTER that speaks about HEAD, and its verdict lines."""
    author = _login(facts)
    pushed = next((_time(c.get("committedDate")) for c in facts.get("commits") or [] if c.get("oid") == head), None)
    newest: tuple[str | None, list[str]] = (None, [])
    for comment in sorted(facts.get("comments") or [], key=lambda c: _time(c.get("createdAt"))):
        when, body = _time(comment.get("createdAt")), comment.get("body") or ""
        decisions = DECISION.findall(body)
        if not decisions or not author or _login(comment) != author or when <= after \
                or comment.get("authorAssociation") not in TRUSTED:
            continue
        word, sha = decisions[-1]
        if head.startswith(sha) if sha else (pushed is not None and when >= pushed):
            newest = (word, [line.strip() for line in VERDICT.findall(body)])
    return newest


def _git(cwd: Path | str | None, *args: str) -> str | None:
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def before_base_merge(cwd: Path | str | None, head: str, base: str) -> str | None:
    """The head before HEAD, when HEAD only merged the base branch in and git makes the same tree
    by itself; None for any other commit or when this checkout does not hold the commits."""
    parents = (_git(cwd, "rev-list", "--parents", "-n", "1", head) or "").split()[1:]
    if len(parents) != 2 or _git(cwd, "merge-base", "--is-ancestor", parents[1], f"origin/{base}") is None:
        return None
    clean = _git(cwd, "merge-tree", "--write-tree", *parents)
    return parents[0] if clean and clean == _git(cwd, "rev-parse", f"{head}^{{tree}}") else None


def review_state(cwd: Path | str | None, facts: dict) -> tuple[str | None, list[str]]:
    """(blocker or None, the author's verdict lines that stand in for the review)."""
    reviews = automatic_reviews(facts)
    if not reviews:
        return None, []
    head = facts.get("headRefOid") or ""
    approvals = {(r.get("commit") or {}).get("oid") for r in facts.get("reviews") or []
                 if r.get("state") == "APPROVED" and _login(r) != _login(facts)}
    seen, at = head, head
    for _ in range(20):  # base merges stacked on the reviewed head
        outcomes = {outcome for _, sha, outcome in reviews if sha == at}
        word, lines = _decision(facts, at, reviews[-1][0])
        if word == "PUBLISH":
            return None, lines or ["DECISION: PUBLISH (no finding lines)"]
        if at in approvals or (outcomes and "changes" not in outcomes and word != "RE_REVIEW"):
            return None, []
        if outcomes or word:
            break
        at = before_base_merge(cwd, at, facts.get("baseRefName") or "main") or ""
        if not at:
            break
    rounds = len({sha for _, sha, _ in reviews})
    asked = (f"{rounds} review rounds are used up (cap {MAX_ROUNDS}): start no other; fix the valid blocking findings "
             "and post DECISION: PUBLISH <head>, or make the PR a draft" if rounds >= MAX_ROUNDS else
             "get a review of this head, or as the PR's author answer each finding (VALID / NOT_VALID finding <n>: "
             "<reason>) and post DECISION: PUBLISH <head>")
    return f"no review covers the head {seen[:12]}: {asked}", []
