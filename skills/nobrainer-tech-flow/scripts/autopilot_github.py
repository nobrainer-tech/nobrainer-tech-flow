"""The Git and GitHub steps of the autopilot runner (flow_autopilot.py): worktree, push, DoD
verdict, PR, checks, merge, labels.

Each function runs one `gh` or Flow command and returns a plain value; the runner decides.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flow_config  # noqa: E402

PR_LINK = re.compile(r"https://\S+/pull/\d+")
VERDICT = re.compile(r"^DOD_([A-Z_]+): .+ at \S+$")  # a task key may hold spaces
CHECKS_PENDING = 8  # `gh pr checks` exit code for checks still running
NO_CHECKS = "no checks reported"  # `gh pr checks` before any check has started
LABELS = {"BLOCKED": "blocked", "NEEDS_DECISION": "needs-decision", "READY_TO_MERGE": "ready-to-merge",
          "NEEDS_REVIEW": "needs-review", "AWAITING_REVIEW": "needs-review", "CHECKS_FAILED": "needs-review"}
FILE_STATUS = {"BLOCKED": "BLOCKED", "NEEDS_DECISION": "OWNER_DECISION_REQUIRED", "READY_TO_MERGE": "IN_REVIEW",
               "NEEDS_REVIEW": "IN_REVIEW", "AWAITING_REVIEW": "IN_REVIEW", "CHECKS_FAILED": "IN_REVIEW",
               "MERGED": "DONE"}


def gh(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], cwd=repo, capture_output=True, text=True, check=False)


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)


def alive(pid: int | None, *, group: bool = False) -> bool:
    """Whether a process or its group still runs; unknown counts as running (and on Windows,
    where a signal-0 probe would end the process)."""
    if not pid:
        return False
    if os.name == "nt":
        return True
    try:
        probe = os.killpg if group else os.kill
        probe(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:  # it exists but belongs to someone else
        return True
    return True


def origin_repo(repo: Path) -> str | None:
    """The configured GitHub host/owner/name, independent of gh's default repository."""
    url = git(repo, "config", "--get", "remote.origin.url").stdout.strip()
    if "://" in url:
        parsed = urlsplit(url)
        host, path = parsed.hostname or "", parsed.path.lstrip("/")
        if parsed.scheme not in {"https", "http", "ssh"} or parsed.query or parsed.fragment:
            return None
    else:
        host, sep, path = url.partition(":")
        if not sep or "@" not in host:
            return None
        host = host.rsplit("@", 1)[-1]
    parts = path.rstrip("/").removesuffix(".git").split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[a-zA-Z0-9._-]+", name) for name in (host, *parts)):
        return None
    return "/".join((host, *parts)).lower()


def prepare_worktree(repo: Path, base: str, path: Path, branch: str) -> None:
    """A fresh worktree on BRANCH from the just-fetched origin/BASE, or the item's own one."""
    if path.exists():
        return  # resume the item's own worktree
    fetched = git(repo, "fetch", "-q", "origin", base)
    if fetched.returncode != 0:  # never start from a stale base
        raise RuntimeError(f"could not fetch origin/{base}: {fetched.stderr.strip()[:200]}")
    made = git(repo, "worktree", "add", "-q", "-b", branch, str(path), f"origin/{base}")
    if made.returncode != 0:  # the branch exists from an earlier run: reuse it
        made = git(repo, "worktree", "add", "-q", str(path), branch)
    if made.returncode != 0:
        raise RuntimeError(f"worktree {path.name}: {made.stderr.strip()[:200]}")


def push_own_branch(path: Path, base: str, branch: str) -> bool:
    """Push HEAD to BRANCH only; False when there is nothing new or the push failed."""
    if git(path, "rev-list", "--count", f"origin/{base}..HEAD").stdout.strip() in ("", "0"):
        return False
    return git(path, "push", "-q", "origin", f"HEAD:refs/heads/{branch}").returncode == 0


def dod_verdict(path: Path, source: list[str]) -> str:
    """The verdict line of `flow_dod.py check` (item lines start with their status, so only
    the verdict starts with `DOD_`); PASS also needs exit code 0, so text inside a DoD item
    can never pass for the verdict."""
    done = subprocess.run([sys.executable, str(HERE / "flow_dod.py"), "--cwd", str(path), "check", *source],
                          capture_output=True, text=True, check=False)
    found = [m.group(1) for m in map(VERDICT.match, done.stdout.splitlines()) if m]
    verdict = found[-1] if len(found) == 1 else "NOT_RUN"
    return "FAIL" if verdict == "PASS" and done.returncode != 0 else verdict


def open_pr(repo: Path, branch: str, base: str, title: str, body: str, head: str) -> str | None:
    # A previous attempt can have created the PR before the local process lost its reply.
    existing = gh(repo, "pr", "view", branch, "--json", "url,state,baseRefName,headRefOid,isCrossRepository")
    try:
        pr = json.loads(existing.stdout) if existing.returncode == 0 else {}
    except ValueError:
        pr = {}
    if (pr.get("state") in {"OPEN", "MERGED"} and pr.get("baseRefName") == base
            and pr.get("headRefOid") == head and pr.get("isCrossRepository") is False
            and PR_LINK.fullmatch(pr.get("url", ""))):
        return pr["url"]
    made = gh(repo, "pr", "create", "--head", branch, "--base", base, "--title", title[:200], "--body", body)
    link = PR_LINK.search(made.stdout) if made.returncode == 0 else None
    return link.group(0) if link else None


def checks(repo: Path, branch: str, wait_minutes: float) -> str:
    """PASS, FAIL or PENDING, waiting up to WAIT_MINUTES for running checks. Right after a push
    GitHub may report no checks yet: that waits too, and is PENDING at the deadline, so a run
    that asks too early never reads a missing check as a failed one."""
    deadline = time.monotonic() + wait_minutes * 60
    while True:
        done = gh(repo, "pr", "checks", branch)
        not_started = done.returncode != 0 and NO_CHECKS in (done.stdout + done.stderr).lower()
        if done.returncode != CHECKS_PENDING and not not_started:
            return "PASS" if done.returncode == 0 else "FAIL"
        if time.monotonic() >= deadline:
            return "PENDING"
        time.sleep(min(30.0, max(1.0, deadline - time.monotonic())))


def sync_base(path: Path, base: str) -> str:
    """Bring the item's branch up to date with the just-fetched origin/BASE before a merge:
    CURRENT when it already contains it, UPDATED after a clean merge commit, CONFLICT when
    git cannot merge it (the merge is aborted, the worktree is left clean), FAILED otherwise."""
    if git(path, "fetch", "-q", "origin", base).returncode != 0:
        return "FAILED"
    if git(path, "merge-base", "--is-ancestor", f"origin/{base}", "HEAD").returncode == 0:
        return "CURRENT"
    # The checkout's own identity; a placeholder only where none is configured.
    identity = [] if git(path, "config", "user.email").stdout.strip() else [
        "-c", "user.name=Flow autopilot", "-c", "user.email=autopilot@example.invalid"]
    merged = git(path, *identity, "merge", "--no-edit", "-q", f"origin/{base}")
    if merged.returncode == 0:
        return "UPDATED"
    conflicted = git(path, "diff", "--name-only", "--diff-filter=U").stdout.strip()
    git(path, "merge", "--abort")
    return "CONFLICT" if conflicted else "FAILED"


def issues_opened_since(repo: Path, since: str) -> list[str]:
    """Open issues the runner's own GitHub account created at or after SINCE (ISO UTC): the agent
    can only write as that account, so issues by anyone else are never taken for its own.
    Empty when GitHub cannot be read."""
    done = gh(repo, "issue", "list", "--state", "open", "--limit", "50", "--author", "@me",
              "--search", f"created:>={since[:19]}Z", "--json", "number,createdAt")
    try:
        found = json.loads(done.stdout) if done.returncode == 0 else []
    except ValueError:
        return []
    return [str(issue["number"]) for issue in found if issue.get("createdAt", "") >= since[:19]]


def hold_issue(repo: Path, number: str) -> bool:
    return gh(repo, "issue", "edit", number, "--add-label", LABELS["NEEDS_DECISION"]).returncode == 0


def pr_state(repo: Path, branch: str) -> dict:
    """The PR's state (OPEN, MERGED, CLOSED) and actual base; empty when GitHub cannot tell."""
    done = gh(repo, "pr", "view", branch, "--json", "state,baseRefName")
    try:
        return json.loads(done.stdout) if done.returncode == 0 else {}
    except ValueError:
        return {}


def merge(repo: Path, branch: str, head: str) -> bool:
    return gh(repo, "pr", "merge", branch, "--squash", "--match-head-commit", head).returncode == 0


def unmark(repo: Path, tasks: Path, picked: dict, labels_ok: bool) -> bool:
    """Undo the review marker the runner set (label or task STATUS), so the queue offers it again;
    False when GitHub refused, so the caller can tell a person."""
    if picked["source"] == "issues":
        if labels_ok:
            return gh(repo, "issue", "edit", picked["next"], "--remove-label", "needs-review",
                      "--remove-label", "ready-to-merge").returncode == 0
        return True
    task = tasks / f"{picked['next']}.md"
    if task.exists():
        text = task.read_text(encoding="utf-8")
        flow_config.write_atomic(task, re.sub(r"(?m)^STATUS: IN_REVIEW$", "STATUS: OPEN", text, count=1))
    return True


def mark(repo: Path, tasks: Path, picked: dict, state: str, labels_ok: bool) -> None:
    """An issue gets the state's label (only when LABELS_OK); a task file gets its STATUS."""
    if picked["source"] == "issues":
        if labels_ok and state in LABELS:
            gh(repo, "issue", "edit", picked["next"], "--add-label", LABELS[state], "--remove-label", "in-progress")
        return
    task = tasks / f"{picked['next']}.md"
    if task.exists():
        text, status = task.read_text(encoding="utf-8"), f"STATUS: {FILE_STATUS[state]}"
        text = re.sub(r"(?m)^STATUS:.*$", status, text, count=1) if "STATUS:" in text else text + status + "\n"
        flow_config.write_atomic(task, text)
