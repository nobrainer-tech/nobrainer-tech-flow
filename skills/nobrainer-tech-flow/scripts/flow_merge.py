#!/usr/bin/env python3
"""Merge readiness: may this pull request merge now, without asking anyone?

Flow's default (`pr.auto_merge` true): a pull request merges as soon as its definition
of done is met on the current head commit. That means all of:

- a DoD `PASS` that `flow_dod.py check` recorded on a clean tree for that exact commit
  (and no other verdict recorded for it), for every issue the PR closes and every task
  file its body names, with criteria that still read the same;
- GitHub reports it open, not a draft, and mergeable with the required checks green
  (merge state `CLEAN`, `HAS_HOOKS` or `UNSTABLE`), and no check on the head, required or
  not, is failing, cancelled or still pending; an explicit skip or a neutral result counts
  as done (a repository with no required checks once passed a cancelled CI run, #295), and
  a helper job named in `pr.optional_checks` does not count;
- no requested review is still pending (a review bot counts) and no change request stands;
- once a review bot has reviewed the PR, the head has a review too, or the author's
  `DECISION: PUBLISH` verdict stands in for it (flow_reviews.py, three rounds at most);
- every review thread is resolved.

Auto-merge can be switched off per project (`pr.auto_merge=false`), per user and project
(a `deny` record for `auto_merge` in consent_store.py, optionally for one base branch) or
for every project of a user (`NOBRAINER_FLOW_AUTO_MERGE=off`). When it is off, a merge
needs the user's recorded consent, as before. Releases, tags, deploys, publishing,
spending, credentials and deletes keep their own gates; this covers the merge only.

`check [PR] [-R owner/name]` prints `MERGE_READY` or `MERGE_NOT_READY: <reasons>`.
Exit 0 ready, 1 not ready, 2 when the pull request cannot be read.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_dod  # noqa: E402
from flow_checks import check_blockers, optional_checks  # noqa: E402
from flow_config import state_dir  # noqa: E402
from flow_reviews import review_state  # noqa: E402

FIELDS = ("number,url,state,isDraft,baseRefName,headRefOid,mergeStateStatus,reviewDecision,reviewRequests,"
          "body,closingIssuesReferences,statusCheckRollup,author,comments,reviews")  # closingIssuesReferences: each issue's repository
TASK_FILE = re.compile(r"\.nobrainer/tasks/([^`'\"\n/]+?)\.md")  # spaces allowed, as task files allow them
TASK_CODE = re.compile(r"`\.nobrainer/tasks/([^`\n/]+?)\.md`")  # in backticks, as the runner writes it: ' allowed
TASK_LOOSE = re.compile(r"\.nobrainer/tasks/([^`\"\n/]+?)\.md")  # ' allowed: finds bare paths TASK_FILE cannot read
CLOSES = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)\b")  # own issues only: no owner/repo
QUOTED = re.compile(  # code and comments quote a keyword; anything unclear stays a claim (fails safe)
    r"^[ \t]{0,3}(?:(?P<bt>`{3,})[^`\n]*|(?P<tl>~{3,})[^\n]*)\n"  # a fence opener: no ` after ``` (CommonMark)
    r".*?(?:^[ \t]{0,3}(?:(?P=bt)`*|(?P=tl)~*)[ \t]*$|\Z)"  # to its closing fence or the end
    r"|(?<![`\\])(?P<span>`+)(?!`)[^\n]+?(?<!`)(?P=span)(?!`)"  # a code span: whole runs, unescaped, one line
    r"|<!--.*?-->", re.S | re.M)
MERGEABLE = ("CLEAN", "HAS_HOOKS", "UNSTABLE")  # UNSTABLE: only checks that are not required fail
PR_URL = re.compile(r"https?://([^/]+)/([^/]+)/([^/]+)/pull/(\d+)")
THREADS = ("query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name)"
           "{pullRequest(number:$number){reviewThreads(first:100){totalCount nodes{isResolved}}}}}")


def _gh(cwd: Path | str | None, *args: str, timeout: float = 8) -> str | None:
    try:
        done = subprocess.run(["gh", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def pr_facts(cwd: Path | str | None, selector: list[str]) -> dict | None:
    """The fields in FIELDS for the PR that SELECTOR names (number, branch or URL and an
    optional `-R owner/name`), or None when GitHub cannot be read."""
    raw = _gh(cwd, "pr", "view", *selector, "--json", FIELDS, timeout=20)
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def unresolved_threads(cwd: Path | str | None, url: str) -> int | None:
    """Unresolved review threads of the PR at URL; None when they cannot be read."""
    match = PR_URL.fullmatch(url or "")
    if not match:
        return None
    host, owner, name, number = match.groups()
    raw = _gh(cwd, "api", "graphql", "--hostname", host, "-f", f"query={THREADS}",
              "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}")
    try:
        threads = json.loads(raw)["data"]["repository"]["pullRequest"]["reviewThreads"]
        nodes = threads["nodes"]
    except (TypeError, ValueError, KeyError):
        return None
    if threads.get("totalCount", 0) > len(nodes):
        return None  # more threads than one page: let a person look
    return sum(1 for node in nodes if not node.get("isResolved"))


def github_blockers(cwd: Path | str | None, facts: dict) -> list[str]:
    """What GitHub still holds against the merge; empty when nothing does."""
    blockers = []
    if facts.get("state") != "OPEN":
        blockers.append(f"the pull request is {str(facts.get('state') or 'unknown').lower()}")
    if facts.get("isDraft"):
        blockers.append("the pull request is a draft")
    status = facts.get("mergeStateStatus")
    if status not in MERGEABLE:
        blockers.append(f"GitHub merge state is {status or 'unknown'} (required checks, reviews, "
                        "conflicts or an out-of-date branch)")
    blockers += check_blockers(facts.get("statusCheckRollup"), optional_checks(cwd, pr_repo(facts)))
    if facts.get("reviewDecision") == "CHANGES_REQUESTED":
        blockers.append("a reviewer requested changes")
    if facts.get("reviewRequests"):
        blockers.append("a requested review (a review bot counts) has not arrived for this head")
    unreviewed, _ = review_state(cwd, facts)
    if unreviewed:
        blockers.append(unreviewed)
    threads = unresolved_threads(cwd, facts.get("url", ""))
    if threads is None:
        blockers.append("the review threads could not be read")
    elif threads:
        blockers.append(f"{threads} review thread(s) unresolved: reply to each and resolve it")
    return blockers


def dod_records(cwd: Path | str, head: str) -> list[dict]:
    """Every DoD result flow_dod.py recorded for the commit HEAD."""
    if not re.fullmatch(r"[0-9a-f]{40}", head or ""):
        return []
    folder = state_dir(Path(cwd)) / "dod"
    records = []
    for path in sorted(folder.glob(f"*-{head}.json")) if folder.is_dir() else []:
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            records.append({"verdict": "UNREADABLE"})
    return records


def task_path(cwd: Path | str, stem: str) -> Path:
    """Where a task file a PR names lives: the project's `.nobrainer/tasks/`, shared by its worktrees."""
    return (state_dir(Path(cwd)) / "tasks" / f"{stem}.md").resolve()


def pr_repo(facts: dict) -> str | None:
    """`host/owner/name` of the PR, so an Enterprise host is kept."""
    match = PR_URL.fullmatch(facts.get("url") or "")
    return f"{match[1]}/{match[2]}/{match[3]}" if match else None


def criteria_text(cwd: Path | str, record: dict, repo: str | None = None) -> str | None:
    """The DoD text as it reads now in the record's issue (in REPO, the PR's repository,
    when given) or task file; None if unreadable."""
    key = str(record.get("key") or "")
    try:
        issue = re.fullmatch(r"issue-(\d+)", key)
        if issue and repo:
            host, owner_name = repo.split("/", 1)
            raw = _gh(cwd, "api", f"repos/{owner_name}/issues/{issue[1]}", "--hostname", host)
            return (json.loads(raw).get("body") or "") if raw else None
        if issue:
            return flow_dod.issue_source(Path(cwd), int(issue[1]))[0]
        source = record.get("source") or (str(task_path(cwd, key[5:])) if key.startswith("file-") else None)
        return Path(source).read_text(encoding="utf-8") if source else None
    except (OSError, RuntimeError, ValueError, AttributeError):
        return None


def own_refs(facts: dict) -> list[dict]:
    """Closing references to issues of the PR's own repository (a foreign #6 is not our #6)."""
    own = (pr_repo(facts) or "").split("/", 1)[-1].lower()
    def repo(ref: dict) -> str:
        found = ref.get("repository") or {}
        return f"{(found.get('owner') or {}).get('login', '')}/{found.get('name', '')}".lower()
    return [ref for ref in facts.get("closingIssuesReferences") or []
            if ref.get("number") and (not own or not ref.get("repository") or repo(ref) == own)]


def covered_keys(facts: dict) -> set[str]:
    """The DoD keys a PR covers: each issue of its own repository GitHub links as closed by it (a
    keyword alone does not count: off the default branch GitHub leaves the issue open) and each
    task file its body names."""
    body = facts.get("body") or ""
    keys = {f"issue-{ref['number']}" for ref in own_refs(facts)}
    return keys | {f"file-{stem}" for stem in {*TASK_FILE.findall(body), *TASK_CODE.findall(body)}}


def required_keys(facts: dict) -> set[str]:
    """The DoD keys the merge gate requires: every covered key and each issue the body closes by
    keyword. Off the default branch GitHub links none of them, so the keyword is the only sign that
    the PR claims the issue; the gate must not pass it without that issue's DoD. A keyword in code
    or an HTML comment is a quote, not a claim."""
    body = re.sub(r"\r\n?", "\n", facts.get("body") or "")  # CRLF: a fence must still find its end
    prose = QUOTED.sub(" ", body)
    return covered_keys(facts) | {f"issue-{number}" for number in CLOSES.findall(prose)}


def unread_task_paths(facts: dict) -> list[str]:
    """Bare task paths with an apostrophe: TASK_FILE stops at ' (a quote may close the path), so
    such a name is reported rather than silently left out of the DoD."""
    body = facts.get("body") or ""
    quoted = set(TASK_CODE.findall(body))
    return sorted({stem for stem in TASK_LOOSE.findall(body) if "'" in stem and stem not in quoted})


def foreign_issues(facts: dict) -> list[str]:
    """Issues the PR closes in another repository: their DoD cannot be checked in this one."""
    own, found = (pr_repo(facts) or "").split("/", 1)[-1], []
    for ref in facts.get("closingIssuesReferences") or []:
        repository = ref.get("repository") or {}
        name = f"{(repository.get('owner') or {}).get('login', '')}/{repository.get('name', '')}"
        if own and repository and name.lower() != own.lower():
            found.append(f"{name}#{ref.get('number')}")
    return found


def dod_blocker(cwd: Path | str, facts: dict) -> str | None:
    head, covered, repo = facts.get("headRefOid", ""), required_keys(facts), pr_repo(facts)
    unread = unread_task_paths(facts)
    if unread:
        names = ", ".join(f".nobrainer/tasks/{stem}.md" for stem in unread)
        return f"the PR names {names} outside backticks, so its DoD cannot be read: put each such path in backticks"
    records = dod_records(cwd, head)
    if covered:  # an item dropped from the PR keeps its old record: only the items it covers count
        records = [record for record in records if record.get("key") in covered]
    short = (head or "?")[:12]
    if not records:
        return f"no DoD verdict recorded for the head commit {short}: run flow_dod.py check on that commit"
    foreign = foreign_issues(facts)
    if foreign:
        return f"the PR closes {', '.join(foreign)}, outside its own repository; check and merge it there"
    missing = sorted(covered - {record.get("key") for record in records})
    if missing:  # a bundled PR needs every item's DoD met, not just one
        return f"no DoD verdict recorded for {', '.join(missing)} on the head commit {short}"
    for record in records:
        key = record.get("key") or "?"
        if record.get("verdict") != "PASS":
            return f"DoD {record.get('verdict')} on the head commit {short}"
        if record.get("tree_clean") is not True:  # --allow-dirty checked files the commit does not hold
            return (f"the DoD PASS of {key} was not recorded on a clean tree: "
                    "run flow_dod.py check again without uncommitted changes")
        source = record.get("source")
        if key in covered and key.startswith("file-") and source and Path(source).resolve() != task_path(cwd, key[5:]):
            return f"the DoD PASS of {key} was checked against {Path(source).name} elsewhere, not the PR's task file"
    for record in records:  # an edited DoD makes the recorded pass describe other criteria
        key = record.get("key") or "?"
        text = criteria_text(cwd, record, repo)
        if text is None:
            return f"the DoD of {key} could not be read again to confirm it is unchanged"
        if record.get("dod_fingerprint") != flow_dod.fingerprint(flow_dod.parse(text)):
            return f"the DoD of {key} changed after the check: run flow_dod.py check again"
    return None


def readiness(cwd: Path | str, facts: dict) -> list[str]:
    """Every reason the PR may not merge yet; empty means its DoD is met on the head."""
    blockers = github_blockers(cwd, facts)
    dod = dod_blocker(cwd, facts)
    return blockers + ([dod] if dod else [])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="is the PR's DoD met on its head commit?")
    check.add_argument("pr", nargs="?", help="number, branch or URL (default: the current branch's PR)")
    check.add_argument("-R", "--repo", help="owner/name when the PR is not in this checkout's repository")
    args = parser.parse_args(argv)
    selector = ([args.pr] if args.pr else []) + (["-R", args.repo] if args.repo else [])
    facts = pr_facts(args.cwd, selector)
    if not facts:
        print("MERGE_UNKNOWN: the pull request could not be read from GitHub", file=sys.stderr)
        return 2
    blockers = readiness(args.cwd, facts)
    if blockers:
        print("MERGE_NOT_READY: " + "; ".join(blockers))
        return 1
    print(f"MERGE_READY: {facts.get('url')} at {str(facts.get('headRefOid'))[:12]}")
    for line in review_state(args.cwd, facts)[1]:
        print(f"  author's verdict: {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
