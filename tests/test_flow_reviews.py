"""The review rule of the merge gate: a reviewed head, or the author's verdict on the fixed one."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))

import flow_merge  # noqa: E402
import flow_reviews  # noqa: E402

OLD, HEAD = "b" * 40, "a" * 40
CODEX = flow_reviews.CODEX
FINDINGS = "VALID finding 1: the limit was off by one\nNOT_VALID finding 2: the path cannot be empty\n"


def at(minute: int) -> str:
    return f"2026-12-15T10:{minute:02d}:00Z"


def codex(sha: str, minute: int) -> dict:
    return {"author": {"login": CODEX}, "state": "COMMENTED", "commit": {"oid": sha}, "submittedAt": at(minute)}


def comment(body: str, minute: int, login: str = "writer", role: str = "MEMBER") -> dict:
    return {"author": {"login": login}, "authorAssociation": role, "body": body, "createdAt": at(minute)}


def facts(reviews: list[dict], comments: list[dict], **changes) -> dict:
    return {"url": "https://github.com/owner/repo/pull/5", "state": "OPEN", "headRefOid": HEAD,
            "baseRefName": "main", "mergeStateStatus": "CLEAN", "author": {"login": "writer"},
            "reviews": reviews, "comments": comments, **changes}


def setUpModule() -> None:
    patcher = mock.patch.object(flow_reviews, "can_write", side_effect=lambda cwd, login, repo: login != "reader")
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


def blocker(reviews: list[dict], comments: list[dict], **changes) -> str | None:
    return flow_reviews.review_state(None, facts(reviews, comments, **changes))[0]


class VerdictTests(unittest.TestCase):
    def test_the_authors_publish_covers_the_fixed_head_and_the_output_lists_the_verdicts(self) -> None:
        for decision in (f"DECISION: PUBLISH {HEAD}", f"**DECISION: PUBLISH {HEAD[:7]}**"):
            with self.subTest(decision):
                pr = facts([codex(OLD, 10)], [comment(FINDINGS + decision, 30)])
                self.assertEqual((None, FINDINGS.strip().splitlines()), flow_reviews.review_state(None, pr))
        out = io.StringIO()
        with mock.patch.object(flow_merge, "pr_facts", return_value=pr), redirect_stdout(out), \
                mock.patch.object(flow_merge, "unresolved_threads", return_value=0), \
                mock.patch.object(flow_merge, "dod_blocker", return_value=None):
            self.assertEqual(0, flow_merge.main(["check", "5"]))
        self.assertIn("MERGE_READY", out.getvalue())
        self.assertIn("author's verdict: NOT_VALID finding 2: the path cannot be empty", out.getvalue())

    def test_only_the_author_with_write_access_after_a_review_may_publish(self) -> None:
        publish = f"{FINDINGS}DECISION: PUBLISH {HEAD}"
        reviewed = [codex(OLD, 10)]
        self.assertIn("no review covers", blocker(reviewed, [comment(publish, 30, login="someone")]))
        self.assertIn("no review covers", blocker(reviewed, [comment(publish, 30, role="CONTRIBUTOR")]))
        self.assertIn("no review covers", blocker(reviewed, [comment(publish, 30, login="reader")],
                                                  author={"login": "reader"}))  # a member who can only read
        self.assertIn("no review covers", blocker([codex(OLD, 40)], [comment(publish, 30)]))  # before the review
        self.assertEqual((None, []), flow_reviews.review_state(None, facts([], [comment(publish, 30)])))  # no review

    def test_a_verdict_covers_only_the_head_it_names(self) -> None:
        for decision in ("DECISION: PUBLISH", f"DECISION: PUBLISH {'c' * 40}"):
            with self.subTest(decision):  # without a SHA, a commit made earlier and pushed later would pass
                self.assertIn("no review covers", blocker([codex(OLD, 10)], [comment(decision, 30)]))

    def test_re_review_or_no_decision_needs_a_review_of_the_head(self) -> None:
        for comments in ([], [comment(FINDINGS, 30)], [comment("DECISION: RE_REVIEW", 30)],
                         [comment(f"DECISION: PUBLISH {HEAD}", 30), comment("DECISION: RE_REVIEW", 31)],
                         [comment("should this be DECISION: PUBLISH?", 30)]):
            with self.subTest(comments):
                self.assertIn("no review covers", blocker([codex(OLD, 10)], comments))
        self.assertIsNone(blocker([codex(OLD, 10), codex(HEAD, 40)], [comment("DECISION: RE_REVIEW", 30)]))

    def test_the_cap_refuses_a_fourth_round_but_not_a_covered_head(self) -> None:
        three = [codex(sha * 40, minute) for sha, minute in (("c", 5), ("d", 7), (OLD[0], 10))]
        self.assertIn("get a review of this head", blocker(three[1:], []))
        self.assertIn("3 review rounds are used up", blocker(three, []))
        self.assertIsNone(blocker(three, [comment(f"DECISION: PUBLISH {HEAD}", 30)]))


class ReviewSourceTests(unittest.TestCase):
    def test_codex_state_comment_counts_at_the_time_of_its_last_edit(self) -> None:
        def state(sha: str, status: str = "completed") -> dict:
            marker = json.dumps({"code_review": {"commit_sha": sha, "status": status}})
            return comment(f"<!-- codex-review-state:v1 {marker} -->\n<relative-time datetime=\"{at(25)}\">", 1, CODEX, "NONE")
        self.assertIsNone(blocker([], [state(HEAD)]))
        self.assertIn("no review covers", blocker([], [state(OLD)]))
        self.assertIn("no review covers", blocker([], [state(OLD), comment(f"DECISION: PUBLISH {HEAD}", 24)]))
        self.assertIsNone(blocker([], [state(OLD), comment(f"DECISION: PUBLISH {HEAD}", 26)]))
        self.assertIsNone(blocker([], [state(HEAD, "running")]))  # nothing finished: the pending request holds it

    def test_a_copilot_review_counts_like_a_codex_one(self) -> None:
        def copilot(sha: str, minute: int) -> dict:
            return {**codex(sha, minute), "author": {"login": "copilot-pull-request-reviewer"}}
        self.assertIn("no review covers", blocker([copilot(OLD, 10)], []))
        self.assertIsNone(blocker([codex(OLD, 10), copilot(HEAD, 20)], []))

    def test_the_marked_fallback_review_binds_and_only_a_writer_may_post_it(self) -> None:
        def marked(sha: str, verdict: str, role: str = "OWNER") -> dict:
            return comment(f"Review\n<!-- nb-fallback-review head={sha} base=main diff=0123456789ab reviewer=x "
                           f"verdict={verdict} -->", 25, role=role)
        self.assertIsNone(blocker([codex(OLD, 10)], [marked(HEAD, "approve")]))
        self.assertIn("no review covers", blocker([codex(OLD, 10)], [marked(HEAD, "approve", "NONE")]))
        self.assertIn("no review covers", blocker([codex(OLD, 10)], [{**marked(HEAD, "approve"), "author": {"login": "reader"}}]))
        self.assertIn("no review covers", blocker([], [marked(HEAD, "approve"), marked(HEAD, "changes")]))

    def test_a_persons_approval_of_the_head_counts(self) -> None:
        def approval(login: str, sha: str) -> dict:
            return {**codex(sha, 30), "author": {"login": login}, "state": "APPROVED"}
        self.assertIsNone(blocker([codex(OLD, 10), approval("maintainer", HEAD)], []))
        self.assertIn("no review covers", blocker([codex(OLD, 10), approval("maintainer", OLD)], []))
        self.assertIn("no review covers", blocker([codex(OLD, 10), approval("writer", HEAD)], []))


class BaseMergeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.commit("base.txt", "base")
        self.git("switch", "-qc", "fix")
        self.reviewed = self.commit("fix.txt", "fix")
        self.git("switch", "-q", "main")
        self.commit("other.txt", "other")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "fix")

    def git(self, *args: str) -> str:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
        return subprocess.run(["git", "-C", str(self.repo), *identity, *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, name: str, text: str) -> str:
        (self.repo / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", name)
        return self.git("rev-parse", "HEAD")

    def state(self) -> str | None:
        head = self.git("rev-parse", "HEAD")
        return flow_reviews.review_state(self.repo, facts([codex(self.reviewed, 10)], [], headRefOid=head))[0]

    def test_a_clean_base_merge_keeps_the_review(self) -> None:
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.assertIsNone(self.state())

    def test_a_base_merge_that_carries_other_edits_does_not(self) -> None:
        self.git("merge", "-q", "--no-commit", "origin/main")
        self.commit("fix.txt", "slipped in")
        self.assertIn("no review covers", self.state())

    def test_a_merge_of_another_branch_does_not(self) -> None:
        self.git("switch", "-qc", "side", "main")
        self.commit("side.txt", "side")
        self.git("switch", "-q", "fix")
        self.git("merge", "-q", "--no-edit", "side")
        self.assertIn("no review covers", self.state())


if __name__ == "__main__":
    unittest.main()
