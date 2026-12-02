"""Bot review of the routines change: no overwrite, consent before comments, a named issue read directly."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_flow_routines as base  # noqa: E402


class NoOverwriteTests(base.RoutineCase):
    def test_a_workflow_already_at_the_path_is_never_replaced(self) -> None:
        self.grant()
        path = self.repo / ".github" / "workflows" / "flow-pr-review.yml"
        path.parent.mkdir(parents=True)
        path.write_text("name: my own review\non: push\n", encoding="utf-8")
        done = self.routines("apply", "--kind", "pr-review")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("EXISTS_DIFFERENT", done.stdout)
        self.assertEqual("name: my own review\non: push\n", path.read_text(encoding="utf-8"))

    def test_a_marker_moved_below_a_longer_header_still_counts(self) -> None:
        self.grant()
        path = self.repo / ".github" / "workflows" / "review.yml"
        path.parent.mkdir(parents=True)
        path.write_text("# a\n# b\n# c\n# flow-routine: pr-review edited\nname: x\n", encoding="utf-8")
        done = self.routines("apply", "--kind", "pr-review")
        self.assertIn("EXISTS_DIFFERENT", done.stdout)
        self.assertFalse((path.parent / "flow-pr-review.yml").exists())

    def test_without_the_issues_consent_the_workflow_cannot_comment(self) -> None:
        self.grant()
        done = self.routines("apply", "--kind", "pr-review")
        self.assertEqual(0, done.returncode, done.stderr)
        text = (self.repo / ".github" / "workflows" / "flow-pr-review.yml").read_text(encoding="utf-8")
        self.assertNotIn("--comment", text)
        self.assertIn("issues: read", text)
        self.assertIn("pull-requests: read", text)
        self.assertIn("no comments: record the `issues` consent", done.stdout)


class CommentConsentTests(base.RoutineCase):
    run_routine = base.RunTests.run_routine

    def setUp(self) -> None:
        super().setUp()
        base.seed_pull_requests(self)

    def test_no_comment_without_the_issues_consent(self) -> None:
        for kind in ("pr-review", "issue-review"):
            done = self.run_routine(kind, "--comment")
            self.assertEqual(0, done.returncode, done.stderr)
            self.assertIn("COMMENTS_SKIPPED: CONSENT_MISSING: issues", done.stdout)
            self.assertNotIn("[comment", done.stdout)
        self.assertEqual({}, json.loads(self.state.read_text(encoding="utf-8"))["comments"])
        log = Path(str(self.state) + ".log").read_text(encoding="utf-8")
        self.assertNotIn("POST", log)

    def test_a_named_issue_is_read_directly(self) -> None:
        state = json.loads(self.state.read_text(encoding="utf-8"))
        state["more"] = [{"number": 999, "title": "Old", "labels": [], "createdAt": "2020-01-01", "body": "x",
                          "state": "OPEN"}]
        self.state.write_text(json.dumps(state), encoding="utf-8")
        done = self.run_routine("issue-review", "--issue", "999")
        self.assertIn("ISSUE #999: NO_DOD", done.stdout)


if __name__ == "__main__":
    import unittest

    unittest.main()
