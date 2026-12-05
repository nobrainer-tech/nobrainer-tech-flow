#!/usr/bin/env python3
"""Print whether a review bot has reviewed a pull request's current head commit.

Usage: pr_review_state.py OWNER/REPO NUMBER [any|copilot|codex]

Prints one line for wait_for.py:
  WORKING                       no finished bot review of the head commit yet
  REVIEWED <bot> head=<sha7> ...  a bot finished reviewing the head commit
  REVIEW_FAILED codex head=...  Codex reports a failed review
  MERGED / CLOSED               the pull request is no longer open
Exit 1 with no output when gh or the response fails, so wait_for.py counts a
failed check. "0 comments" is not a review: only REVIEWED for the current head counts. Stdlib only; needs an authenticated gh.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

BOTS = {"copilot": "copilot-pull-request-reviewer", "codex": "chatgpt-codex-connector"}
MAX_PAGES = 20
CODEX_STATE = re.compile(r"codex-review-state:v1 (\{.*?\}) -->", re.S)
QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      state headRefOid
      reviews(last: 100) { nodes { author { login } commit { oid } comments { totalCount } } }
      comments(last: 100, before: $cursor) {
        pageInfo { hasPreviousPage startCursor } nodes { author { login } body }
      }
    }
  }
}"""


def login(node):
    return ((node.get("author") or {}).get("login") or "").removesuffix("[bot]")


def fetch(repo, number, cursor=None):
    owner, name = repo.split("/", 1)
    args = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={owner}",
            "-f", f"name={name}", "-F", f"number={number}"]
    if cursor:
        args += ["-f", f"cursor={cursor}"]
    out = subprocess.run(
        args, capture_output=True, text=True, timeout=30, check=True).stdout
    return json.loads(out)["data"]["repository"]["pullRequest"]


def copilot_state(pr, head):
    for r in pr["reviews"]["nodes"]:
        if login(r) == BOTS["copilot"] and (r.get("commit") or {}).get("oid") == head:
            return f"REVIEWED copilot head={head[:7]} comments={r['comments']['totalCount']}"
    return None


def newest_comments(pr, older):
    """Yield comments newest first, fetching older pages while needed."""
    page = pr["comments"]
    for _ in range(MAX_PAGES):
        yield from reversed(page["nodes"])
        info = page.get("pageInfo") or {}
        if not info.get("hasPreviousPage"):
            return
        page = older(info["startCursor"])["comments"]


def codex_state(pr, head, older):
    for c in newest_comments(pr, older):
        if login(c) != BOTS["codex"]:
            continue
        m = CODEX_STATE.search(c.get("body") or "")
        if not m:
            continue
        cr = json.loads(m.group(1)).get("code_review") or {}
        if cr.get("commit_sha") != head:
            continue  # a marker for an older head; keep looking, then try the review fallback
        status = cr.get("status")
        if status == "completed":
            found = "yes" if cr.get("has_unresolved_findings") else "no"
            return f"REVIEWED codex head={head[:7]} findings={found}"
        if status == "failed":
            return f"REVIEW_FAILED codex head={head[:7]}"
        return None
    # Older Codex runs leave only a review, without the state comment.
    for r in pr["reviews"]["nodes"]:
        if login(r) == BOTS["codex"] and (r.get("commit") or {}).get("oid") == head:
            return f"REVIEWED codex head={head[:7]} comments={r['comments']['totalCount']}"
    return None


def main(argv):
    if (len(argv) not in (3, 4) or "/" not in argv[1]
            or (len(argv) == 4 and argv[3] not in ("any", *BOTS))):
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    want = argv[3] if len(argv) == 4 else "any"
    pr = fetch(argv[1], int(argv[2]))
    if pr["state"] != "OPEN":
        print(pr["state"])
        return 0
    head = pr["headRefOid"]
    older = lambda cursor: fetch(argv[1], int(argv[2]), cursor)
    checks = {"copilot": lambda: copilot_state(pr, head),
              "codex": lambda: codex_state(pr, head, older)}
    names = list(checks) if want == "any" else [want]
    for name in names:
        state = checks[name]()
        if state:
            print(state)
            return 0
    print("WORKING")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError):
        sys.exit(1)
