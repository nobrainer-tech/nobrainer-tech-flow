#!/usr/bin/env python3
"""One run of the PR-review or issue-review routine: deterministic checks, then an optional agent.

`pr-review`: for each open pull request (or `--pr N`) from this repository, the DoD of
its linked issue (`Fixes #N`) is checked on the PR's head commit in a temporary
worktree that is removed afterwards. Pull requests from forks are listed, never run.
`issue-review`: open issues (or `--issue N`) without a checkable DoD are listed.
A routine kind an installed role pack registers runs only its prompt, with `--agent`.
`--comment` keeps one Flow comment per item up to date (it is edited, not repeated),
only with the `issues` consent; without it the run reports and writes nothing.
`--agent claude-code|codex` then starts that tool headless on the routine
(`references/routines.md`) with hard caps: turns and budget where the CLI has them,
a wall-clock timeout always, and the project's context window (`flow_launch.py`). The result informs; the exit code is 0 unless the
routine itself could not run (2).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_dod  # noqa: E402
import flow_launch  # noqa: E402
import flow_packs  # noqa: E402
import flow_queue  # noqa: E402

LINK = re.compile(r"\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s+#(\d+)\b", re.I)
MARKERS = {"pr-review": "<!-- flow-pr-review -->", "issue-review": "<!-- flow-dod-missing -->"}
PROPOSAL = "<!-- flow-dod-proposal -->"
CAPS = {"max_turns": 40, "max_budget_usd": 5.0, "timeout_minutes": 30}


def gh(cwd: Path, *args: str, stdin: str | None = None) -> str:
    done = subprocess.run(["gh", *args], cwd=cwd, input=stdin, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"gh {args[0]} {args[1] if len(args) > 1 else ''}: {done.stderr.strip()[:300]}")
    return done.stdout


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)


def pull_requests(cwd: Path, number: int | None) -> list[dict]:
    fields = "number,title,headRefOid,isCrossRepository,body"
    if number:
        return [json.loads(gh(cwd, "pr", "view", str(number), "--json", fields))]
    return json.loads(gh(cwd, "pr", "list", "--state", "open", "--limit", "100", "--json", fields))


def dod_on_head(repo: Path, pr: dict, issue: int) -> dict:
    """Check the issue's DoD on the PR head in a temporary detached worktree, then remove it."""
    if git(repo, "fetch", "-q", "origin", f"pull/{pr['number']}/head").returncode != 0:
        return {"verdict": "NOT_RUN", "reason": "could not fetch the PR head"}
    fetched = git(repo, "rev-parse", "FETCH_HEAD").stdout.strip()
    if fetched != pr["headRefOid"]:
        return {"verdict": "NOT_RUN", "reason": "the PR head moved while fetching; the next run checks it"}
    path = flow_config.state_dir(repo) / "routines" / "worktrees" / f"pr-{pr['number']}"
    if path.exists():
        git(repo, "worktree", "remove", "--force", str(path))  # a crashed run's own worktree
    path.parent.mkdir(parents=True, exist_ok=True)
    if git(repo, "worktree", "add", "-q", "--detach", str(path), fetched).returncode != 0:
        return {"verdict": "NOT_RUN", "reason": "could not create the temporary worktree"}
    try:
        text, trusted = flow_dod.issue_source(path, issue)
        return flow_dod.check(path, f"issue-{issue}", text, trusted, timeout=900)
    except (OSError, RuntimeError, ValueError) as exc:
        return {"verdict": "NOT_RUN", "reason": str(exc)[:200]}
    finally:
        git(repo, "worktree", "remove", "--force", str(path))


def review_prs(repo: Path, number: int | None) -> list[dict]:
    results = []
    for pr in pull_requests(repo, number):
        entry = {"item": pr["number"], "kind": "pr", "title": pr.get("title", "")}
        link = LINK.search(pr.get("body") or "")
        if pr.get("isCrossRepository"):
            entry.update(state="FORK_SKIPPED", detail="from a fork: Flow does not run its code; review it by hand")
        elif not link:
            entry.update(state="NO_LINKED_DOD", detail="link the issue that holds the DoD (Fixes #N)")
        else:
            result = dod_on_head(repo, pr, int(link.group(1)))
            entry.update(state=f"DOD_{result['verdict']}", issue=int(link.group(1)), head=pr["headRefOid"][:12],
                         detail=result.get("reason", ""), items=result.get("items", []))
        results.append(entry)
    return results


def review_issues(repo: Path, number: int | None) -> list[dict]:
    results = []
    raw = None
    if number:  # read the named issue itself, not a bounded list
        issue = json.loads(gh(repo, "issue", "view", str(number), "--json", "number,title,labels,createdAt,body,state"))
        raw = json.dumps([issue] if issue.get("state", "OPEN").upper() == "OPEN" else [])
    for issue in flow_queue.from_issues(repo, raw):
        state = "DOD_PRESENT" if issue["has_dod"] else "NO_DOD"
        detail = "" if issue["has_dod"] else "write a checkable DoD in the issue body"
        results.append({"item": int(issue["id"]), "kind": "issue", "title": issue["title"], "state": state,
                        "detail": detail})
    return results


def comment_body(kind: str, entry: dict) -> str:
    lines = [MARKERS[kind], f"**Flow {kind}:** `{entry['state']}`" + (f" on `{entry['head']}`" if "head" in entry else "")]
    if entry.get("detail"):
        lines.append(entry["detail"])
    for item in entry.get("items", []):
        lines.append(f"- `{item.get('status', '-')}` {item['text']}")
    lines.append("This informs; it does not block. A person can merge at any time.")
    return "\n".join(lines) + "\n"


def all_pages(text: str) -> list:
    """The items of `gh api --paginate`: one JSON array per page, printed back to back."""
    decoder, items, index = json.JSONDecoder(), [], 0
    while index < len(text.strip()):
        while text[index].isspace():
            index += 1
        page, index = decoder.raw_decode(text, index)
        items += page
    return items


def author(repo: Path) -> str:
    """Who Flow comments as: the token's user, or the Actions bot when the token has no user."""
    try:
        return json.loads(gh(repo, "api", "user"))["login"]
    except (RuntimeError, ValueError, KeyError):
        return "github-actions[bot]"


def upsert_comment(repo: Path, kind: str, entry: dict, me: str) -> str:
    """One Flow comment per item, written by ME: post it, edit it when it changed, or leave it."""
    if kind == "issue-review" and entry["state"] != "NO_DOD":
        return "NO_COMMENT"
    body = comment_body(kind, entry)
    comments = all_pages(gh(repo, "api", f"repos/{{owner}}/{{repo}}/issues/{entry['item']}/comments?per_page=100",
                            "--paginate"))
    if kind == "issue-review" and any(PROPOSAL in (c.get("body") or "") for c in comments):
        return "PROPOSAL_PENDING"
    mine = next((c for c in comments if MARKERS[kind] in (c.get("body") or "")
                 and (c.get("user") or {}).get("login") == me), None)
    if mine and mine.get("body") == body:
        return "UNCHANGED"
    payload = json.dumps({"body": body})
    if mine:
        gh(repo, "api", "-X", "PATCH", f"repos/{{owner}}/{{repo}}/issues/comments/{mine['id']}", "--input", "-",
           stdin=payload)
        return "EDITED"
    gh(repo, "api", "-X", "POST", f"repos/{{owner}}/{{repo}}/issues/{entry['item']}/comments", "--input", "-",
       stdin=payload)
    return "POSTED"


def comment_permission(repo: Path, installed: bool) -> tuple[bool, str]:
    """Comments need the `issues` consent: from the local store, or recorded when a
    workflow was installed (`--comment-consent-at-install`, written only then). A fork's
    event gives a read-only token (`FLOW_READ_ONLY`): then the run only reports."""
    if os.environ.get("FLOW_READ_ONLY") == "true":
        return False, "read-only token (an event from a fork)"
    if installed:
        return True, "issues consent recorded at install"
    project = consent_store.project_identity(repo)
    return consent_store.check(project, "issues", project)


def run_capped(command: list[str], cwd: Path, env: dict, minutes: float,
               *, on_start: Callable[[int], None] | None = None) -> tuple[int | None, str]:
    """Run COMMAND in its own process group; at the cap stop the whole group, children
    included. Returns (exit code, or None at the cap; the combined output)."""
    posix = os.name == "posix"
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, start_new_session=posix)
    try:
        if on_start is not None:
            on_start(process.pid)
        output, _ = process.communicate(timeout=minutes * 60)
        return process.returncode, output or ""
    except OSError:
        try:
            os.killpg(process.pid, signal.SIGKILL) if posix else process.kill()
        except ProcessLookupError:
            pass
        process.communicate()
        raise
    except subprocess.TimeoutExpired:
        for sig in (signal.SIGTERM, signal.SIGKILL if posix else signal.SIGTERM):
            try:
                os.killpg(process.pid, sig) if posix else process.kill()
                output, _ = process.communicate(timeout=5)
                return None, output or ""
            except subprocess.TimeoutExpired:
                continue
            except ProcessLookupError:
                break
        output, _ = process.communicate()
        return None, output or ""


def headless_command(agent: str, prompt: str, caps: dict) -> list[str]:
    """The tool's headless command with its own caps (Claude Code: turns and budget)."""
    if agent == "claude-code":
        return ["claude", "-p", prompt, "--max-turns", str(caps["max_turns"]),
                "--max-budget-usd", str(caps["max_budget_usd"]), "--permission-mode", "auto"]
    if agent == "codex":  # no turn or budget flag: the wall-clock timeout is the cap
        return ["codex", "exec", "--sandbox", "workspace-write", "-c",
                "sandbox_workspace_write.network_access=true", prompt]
    raise ValueError(f"unknown agent {agent!r}")


def agent_prompt(kind: str, results: list[dict]) -> str:
    routines = HERE.parent / "references" / "routines.md"
    findings = "\n".join(f"- #{r['item']}: {r['state']} {r.get('detail', '')}".rstrip() for r in results)
    return (f"Run the Flow {kind.replace('-', ' ')} routine for this repository. Follow {routines} "
            f"(section {'PR review' if kind == 'pr-review' else 'Issue review'}) and its run limits. "
            "Push only to the pull request's own branch, never to the base branch. Merge only when "
            "flow_merge.py check prints MERGE_READY for the head (DoD met) and auto-merge is not switched off "
            "for this project or user. At a human decision, comment once "
            f"and move on. Deterministic findings from this run:\n{findings or '- nothing open'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", help="pr-review, issue-review or a routine kind an installed role pack registers")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--pr", type=int)
    parser.add_argument("--issue", type=int)
    parser.add_argument("--comment", action="store_true", help="keep one Flow comment per item up to date")
    parser.add_argument("--comment-consent-at-install", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--agent", choices=("claude-code", "codex"))
    parser.add_argument("--max-turns", type=int, default=CAPS["max_turns"])
    parser.add_argument("--max-budget-usd", type=float, default=CAPS["max_budget_usd"])
    parser.add_argument("--timeout-minutes", type=float, default=CAPS["timeout_minutes"])
    args = parser.parse_args(argv)
    repo = flow_config.main_checkout(args.cwd)
    try:
        pack_prompt = None
        if args.kind not in MARKERS:  # a role pack's routine: its prompt, run by the agent under the same caps
            pack = flow_packs.routine(args.kind, repo)
            if not args.agent:
                raise ValueError(f"{args.kind} is a role pack's routine; it runs only with --agent")
            if not pack["text"].strip():  # never fall back to Flow's own review prompt
                raise ValueError(f"{args.kind}: the pack's prompt file is empty")
            pack_prompt, args.comment, results = pack["text"], False, []
        else:
            results = review_prs(repo, args.pr) if args.kind == "pr-review" else review_issues(repo, args.issue)
        if args.comment:
            args.comment, reason = comment_permission(repo, args.comment_consent_at_install)
            if not args.comment:
                print(f"COMMENTS_SKIPPED: {reason}; this run only reports. Record the issues consent to comment.")
        me = author(repo) if args.comment else ""
        for entry in results:
            try:
                note = upsert_comment(repo, args.kind, entry, me) if args.comment else ""
            except RuntimeError as exc:  # one refused write never stops the other items
                note = f"FAILED: {str(exc)[:120]}"
            print(f"{entry['kind'].upper()} #{entry['item']}: {entry['state']} {entry.get('detail', '')}".rstrip()
                  + (f" [comment {note}]" if note else ""))
        if not results and pack_prompt is None:
            print(f"ROUTINE {args.kind}: nothing open")
        if args.agent:
            caps = {"max_turns": args.max_turns, "max_budget_usd": args.max_budget_usd}
            prompt = pack_prompt if pack_prompt is not None else agent_prompt(args.kind, results)
            command = headless_command(args.agent, prompt, caps)
            window = flow_launch.plan(flow_launch.context_policy(repo), "small")  # set before the run
            command, env, _ = flow_launch.command(window, command, dict(os.environ))
            code, output = run_capped(command, repo, env, args.timeout_minutes)
            print(output, end="" if output.endswith("\n") or not output else "\n")
            print(f"AGENT {args.agent}: exit {code}" if code is not None
                  else f"AGENT {args.agent}: stopped at the {args.timeout_minutes}-minute cap, its child processes too")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:  # PackError is a ValueError
        print(f"ROUTINE_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
