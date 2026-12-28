#!/usr/bin/env python3
"""Tell an installed role pack how it enters the project: from zero, taking over,
verifying a change or maintaining.

The mode comes from local signals only: whether the project has code, whether a change
is pending (uncommitted edits outside `.nobrainer/`, or commits not yet on the default
branch) and whether the role already keeps state in `.nobrainer/<role>/`. One case is
ambiguous: a role new to the project meets a pending change, which may mean "take over
the whole project" or "verify only this change". Then the script asks one question and
stores the answer in `.nobrainer/<role>/state.json` (key `entry`), so later runs on the
same branch use it instead of asking again.

In CI the checkout is often shallow and detached and holds no state, so the job's own
variables (GitHub Actions, GitLab CI) name the branch and tell a pull request from a
scheduled run; a run with no change maintains. Nobody answers there: a job passes
`--answer` in its command.

Exit codes: 0 a mode, 1 a pack or state problem, 2 usage error, 3 a question to answer.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_packs  # noqa: E402

MODES = ("from-zero", "take-over", "verify-change", "maintain")
QUESTION_OPTIONS = ("take-over", "verify-change")
STATE_FILE = "state.json"
# Files a fresh repository often holds before any code; a project with only these is empty.
SCAFFOLD = re.compile(r"^(readme|license|licence|copying|\.gitignore$|\.gitattributes$|\.editorconfig$)",
                      re.IGNORECASE)


def git(cwd: Path, *args: str) -> str | None:
    """Stdout of a git command, or None when it fails."""
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def flow_state(path: str) -> bool:
    path = path.strip('"')
    return path.rstrip("/") == ".nobrainer" or path.startswith(".nobrainer/")


def has_code(files: list[str]) -> bool:
    return any(not flow_state(path) and not SCAFFOLD.match(Path(path).name) for path in files)


def base_ref(cwd: Path) -> str | None:
    remote = git(cwd, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if remote and remote.strip():
        return remote.strip()
    for name in ("main", "master"):
        if git(cwd, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}") is not None:
            return name
    return None


def ci_run() -> dict:
    """What GitHub Actions or GitLab CI says about this run; another CI tells only that it is one."""
    env = os.environ
    ref, request = env.get("GITHUB_REF", ""), env.get("CI_MERGE_REQUEST_IID")
    source = env.get("GITHUB_EVENT_NAME") or env.get("CI_PIPELINE_SOURCE") or ""
    default = env.get("CI_DEFAULT_BRANCH")
    if not default and env.get("GITHUB_ACTIONS") == "true" and env.get("GITHUB_EVENT_PATH"):
        try:
            event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
            default = event["repository"]["default_branch"]
        except (OSError, ValueError, KeyError, TypeError):  # an unreadable event names no default branch
            default = None
    pull = ref.startswith("refs/pull/")
    branch = env.get("CI_COMMIT_BRANCH") or (ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else None)
    return {"ci": env.get("CI", "").lower() in ("true", "1") or source == "schedule",
            "scheduled": source == "schedule", "default": default, "branch": branch,
            "change": bool(pull or request or source in ("pull_request", "pull_request_target",
                                                         "merge_request_event")),
            "label": f"merge-request/{request}" if request else ref if pull else env.get("GITHUB_HEAD_REF") or branch}


def signals(cwd: Path, folder: Path) -> dict:
    """What the project shows: code, a pending change, the branch, and whether the role knows it."""
    known, run = (folder / STATE_FILE).exists(), ci_run()
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top is None:
        try:
            files = [p.name for p in cwd.iterdir() if not p.name.startswith(".")]
        except OSError:
            files = []
        return {"code": has_code(files), "pending": False, "branch": None, "head": None, "known": known,
                "top": None, "base": None, "ci": run["ci"]}
    cwd = Path(top.strip())  # the whole working tree counts, whichever folder the pack runs from
    head = git(cwd, "rev-parse", "--verify", "--quiet", "HEAD")
    tracked = (git(cwd, "ls-files") or "").splitlines()
    status = git(cwd, "status", "--porcelain=v1", "--untracked-files=all", "--no-renames") or ""
    changed = [line[3:] for line in status.splitlines() if not flow_state(line[3:])]
    branch = (git(cwd, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip() or None
    named, default = run["branch"] or branch, run["default"]
    base = base_ref(cwd) if head and not (named and named == default) else None
    committed = (git(cwd, "diff", "--name-only", "--no-renames", f"{base}...HEAD") or "").splitlines() if base else []
    ahead = bool(base) and (git(cwd, "rev-list", "--count", f"{base}..HEAD") or "0").strip() != "0"
    change = run["change"] or bool(not run["scheduled"] and named and default and named != default)
    # Untracked new code counts, and so does a change that deletes the last file of it.
    code = has_code(tracked) or has_code(changed) or has_code(committed) or change
    return {"code": code, "pending": bool(head) and (bool(changed) or ahead or change),
            "branch": run["label"] or branch, "head": head.strip() if head else None,
            "known": known, "top": cwd, "base": base, "ci": run["ci"]}


def answer_holds(answer: object, seen: dict) -> bool:
    """A stored answer covers only the change it was given for: the same branch, still
    pending, and either the same commit (uncommitted edits) or later commits on top of it
    whose first one the default branch has not taken in yet."""
    if not (seen["pending"] and isinstance(answer, dict) and answer.get("mode") in QUESTION_OPTIONS
            and answer.get("branch") == seen["branch"] and isinstance(answer.get("head"), str)):
        return False
    if answer["head"] == seen["head"]:
        return True
    top, base = seen["top"], seen["base"]
    if git(top, "merge-base", "--is-ancestor", answer["head"], "HEAD") is None:
        return False
    # The change is what was committed after the answer; it has landed once its first commit
    # is on the default branch. The answered commit itself may already be there (a new branch).
    after = (git(top, "rev-list", "--first-parent", "--reverse", f"{answer['head']}..HEAD") or "").split()
    return not (after and base and git(top, "merge-base", "--is-ancestor", after[0], base) is not None)


def read_state(folder: Path, role: str) -> dict:
    path = folder / STATE_FILE
    if not path.exists():
        return {}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise flow_packs.PackError(f"ENTRY_STATE_INVALID: .nobrainer/{role}/{STATE_FILE}: {exc}") from exc
    if not isinstance(state, dict):
        raise flow_packs.PackError(f"ENTRY_STATE_INVALID: .nobrainer/{role}/{STATE_FILE} is not a JSON object")
    return state


def detect(cwd: Path, role: str) -> dict:
    """{"mode": ..., "source": "signals"|"answer"} or {"question": [options]}, plus the signals."""
    folder = flow_packs.role_dir(cwd, role)
    seen = signals(cwd, folder)
    answer = read_state(folder, role).get("entry")
    if seen.get("ci") and not seen["pending"]:
        return {"mode": "maintain", "source": "signals", "signals": seen}
    if not seen["code"]:
        return {"mode": "from-zero", "source": "signals", "signals": seen}
    if answer_holds(answer, seen):
        return {"mode": answer["mode"], "source": "answer", "signals": seen}
    if seen["known"]:
        return {"mode": "verify-change" if seen["pending"] else "maintain", "source": "signals", "signals": seen}
    if seen["pending"]:
        return {"question": list(QUESTION_OPTIONS), "signals": seen}
    return {"mode": "take-over", "source": "signals", "signals": seen}


def answer(cwd: Path, role: str, mode: str) -> dict:
    """Store the answer to the open question; refused when no question is open."""
    found = detect(cwd, role)
    if "question" not in found:
        raise flow_packs.PackError(f"ENTRY_NO_QUESTION: the mode is already {found['mode']}")
    if mode not in found["question"]:
        raise flow_packs.PackError(f"ENTRY_ANSWER_INVALID: answer one of {', '.join(found['question'])}")
    state = read_state(flow_packs.role_dir(cwd, role), role)
    seen = found["signals"]
    state["entry"] = {"mode": mode, "branch": seen["branch"], "head": seen["head"]}
    flow_packs.write(cwd, role, STATE_FILE, (json.dumps(state, indent=2) + "\n").encode("utf-8"))
    return {"mode": mode, "source": "answer", "signals": seen}


def as_json(found: dict) -> str:
    """The result for a pack's own script: `mode` and `source`, or `question` with its options."""
    seen = {key: found["signals"][key] for key in ("code", "pending", "known", "ci", "branch", "head")}
    return json.dumps({**{key: value for key, value in found.items() if key != "signals"}, **seen}, indent=2)


def report(found: dict) -> int:
    seen = found["signals"]
    flags = " ".join(f"{key}={'yes' if seen[key] else 'no'}" for key in ("code", "pending", "known"))
    if "question" in found:
        where = f"on branch {seen['branch']}" if seen["branch"] else "in the working tree"
        print(f"ENTRY_QUESTION: take over the whole project, or verify only the change {where}?")
        print(f"OPTIONS: {' '.join(found['question'])} (pass one with --answer)")
        print(f"SIGNALS: {flags}")
        return 3
    print(f"ENTRY: {found['mode']} ({found['source']})")
    print(f"SIGNALS: {flags}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--role", required=True, help="the role of an installed pack")
    parser.add_argument("--answer", choices=QUESTION_OPTIONS, help="answer the open entry question")
    parser.add_argument("--json", action="store_true", help="print the result as JSON; exit codes stay the same")
    args = parser.parse_args(argv)
    try:
        found = answer(args.cwd, args.role, args.answer) if args.answer else detect(args.cwd, args.role)
    except flow_packs.PackError as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.json:
        print(as_json(found))
        return 3 if "question" in found else 0
    return report(found)


if __name__ == "__main__":
    raise SystemExit(main())
