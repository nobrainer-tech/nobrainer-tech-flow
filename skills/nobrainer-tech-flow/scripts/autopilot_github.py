"""The GitHub steps of the autopilot runner (flow_autopilot.py): DoD verdict, PR, checks, merge, labels.

Each function runs one `gh` or Flow command and returns a plain value; the runner decides.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flow_config  # noqa: E402

PR_LINK = re.compile(r"https://\S+/pull/\d+")
VERDICT = re.compile(r"^DOD_([A-Z_]+): \S+ at \S+$")
CHECKS_PENDING = 8  # `gh pr checks` exit code for checks still running
LABELS = {"BLOCKED": "blocked", "NEEDS_DECISION": "needs-decision", "READY_TO_MERGE": "ready-to-merge",
          "NEEDS_REVIEW": "needs-review"}
FILE_STATUS = {"BLOCKED": "BLOCKED", "NEEDS_DECISION": "OWNER_DECISION_REQUIRED", "READY_TO_MERGE": "IN_REVIEW",
               "NEEDS_REVIEW": "IN_REVIEW"}


def gh(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], cwd=repo, capture_output=True, text=True, check=False)


def dod_verdict(path: Path, source: list[str]) -> str:
    """The verdict line of `flow_dod.py check` (item lines start with their status, so only
    the verdict starts with `DOD_`); PASS also needs exit code 0, so text inside a DoD item
    can never pass for the verdict."""
    done = subprocess.run([sys.executable, str(HERE / "flow_dod.py"), "--cwd", str(path), "check", *source],
                          capture_output=True, text=True, check=False)
    found = [m.group(1) for m in map(VERDICT.match, done.stdout.splitlines()) if m]
    verdict = found[-1] if len(found) == 1 else "NOT_RUN"
    return "FAIL" if verdict == "PASS" and done.returncode != 0 else verdict


def open_pr(repo: Path, branch: str, base: str, title: str, body: str) -> str | None:
    made = gh(repo, "pr", "create", "--head", branch, "--base", base, "--title", title[:200], "--body", body)
    link = PR_LINK.search(made.stdout)
    return link.group(0) if link else None


def checks(repo: Path, branch: str, wait_minutes: float) -> str:
    """PASS, FAIL or PENDING, waiting up to WAIT_MINUTES for running checks."""
    deadline = time.monotonic() + wait_minutes * 60
    while True:
        done = gh(repo, "pr", "checks", branch)
        if done.returncode != CHECKS_PENDING:
            return "PASS" if done.returncode == 0 else "FAIL"
        if time.monotonic() >= deadline:
            return "PENDING"
        time.sleep(min(30.0, max(1.0, deadline - time.monotonic())))


def pr_state(repo: Path, branch: str) -> dict:
    """The PR's state (OPEN, MERGED, CLOSED) and actual base; empty when GitHub cannot tell."""
    done = gh(repo, "pr", "view", branch, "--json", "state,baseRefName")
    try:
        return json.loads(done.stdout) if done.returncode == 0 else {}
    except ValueError:
        return {}


def merge(repo: Path, branch: str, head: str) -> bool:
    return gh(repo, "pr", "merge", branch, "--squash", "--match-head-commit", head).returncode == 0


def mark(repo: Path, tasks: Path, picked: dict, state: str, labels_ok: bool) -> None:
    """An issue gets the state's label (only when LABELS_OK); a task file gets its STATUS."""
    if picked["source"] == "issues":
        if labels_ok:
            gh(repo, "issue", "edit", picked["next"], "--add-label", LABELS[state], "--remove-label", "in-progress")
        return
    task = tasks / f"{picked['next']}.md"
    if task.exists():
        text, status = task.read_text(encoding="utf-8"), f"STATUS: {FILE_STATUS[state]}"
        text = re.sub(r"(?m)^STATUS:.*$", status, text, count=1) if "STATUS:" in text else text + status + "\n"
        flow_config.write_atomic(task, text)
