"""Bot review of the routines change: no overwrite, consent before comments, a named issue read directly."""

from __future__ import annotations

import json
import subprocess
import sys
import time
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

    def test_event_and_daily_runs_of_one_kind_never_overlap(self) -> None:
        for kind in ("pr-review", "issue-review"):
            text = base.routine_templates.workflow(kind, "9.9.9", "none", True)
            self.assertIn(f"  group: flow-{kind}-${{{{ github.repository }}}}\n", text)
            self.assertIn("cancel-in-progress: false", text)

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



class SecondReviewTests(base.RoutineCase):
    run_routine = base.RunTests.run_routine

    def setUp(self) -> None:
        super().setUp()
        base.seed_pull_requests(self)
        self.grant("issues")

    def comments(self) -> list:
        return json.loads(self.state.read_text(encoding="utf-8"))["comments"].get("1", [])

    def seed(self, comments: list) -> None:
        state = json.loads(self.state.read_text(encoding="utf-8"))
        state["comments"]["1"] = comments
        self.state.write_text(json.dumps(state), encoding="utf-8")

    def test_a_marked_comment_by_someone_else_is_never_edited(self) -> None:
        quoted = {"id": 7, "body": "quoting <!-- flow-pr-review --> from before", "user": {"login": "someone"}}
        self.seed([quoted])
        done = self.run_routine("pr-review", "--comment", "--pr", "1")
        self.assertIn("[comment POSTED]", done.stdout)
        self.assertEqual(quoted, self.comments()[0])

    def test_flow_finds_its_comment_beyond_the_first_page(self) -> None:
        self.run_routine("pr-review", "--comment", "--pr", "1")
        mine = self.comments()[0]
        self.seed([{"id": 1000 + n, "body": f"chat {n}", "user": {"login": "someone"}} for n in range(150)] + [mine])
        again = self.run_routine("pr-review", "--comment", "--pr", "1")
        self.assertIn("[comment UNCHANGED]", again.stdout)
        self.assertEqual(151, len(self.comments()))

    def test_a_read_only_token_reports_instead_of_failing(self) -> None:
        env = dict(self.env, FLOW_READ_ONLY="true")
        done = subprocess.run([sys.executable, str(base.RUN), "pr-review", "--comment", "--cwd", str(self.repo)],
                              capture_output=True, text=True, env=env, check=False)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("COMMENTS_SKIPPED: read-only token", done.stdout)
        self.env["FAKE_WRITE_DENIED"] = "1"
        denied = self.run_routine("pr-review", "--comment")
        self.assertEqual(0, denied.returncode, denied.stderr)
        self.assertIn("PR #2: FORK_SKIPPED", denied.stdout)
        self.assertIn("[comment FAILED", denied.stdout)
        text = base.routine_templates.workflow("pr-review", "9.9.9", "none", True)
        self.assertIn("FLOW_READ_ONLY: ${{ github.event.pull_request.head.repo.full_name != '' && "
                      "github.event.pull_request.head.repo.full_name != github.repository }}", text)

    def test_the_agents_children_stop_at_the_cap(self) -> None:
        marker = Path(self.tmp.name) / "late-write"
        fake = self.bin_dir / "claude"
        fake.write_text(f"#!/bin/sh\n(sleep 3; touch {marker}) &\nsleep 60\n", encoding="utf-8")
        fake.chmod(0o755)
        done = subprocess.run([sys.executable, str(base.RUN), "issue-review", "--agent", "claude-code",
                               "--timeout-minutes", "0.02", "--cwd", str(self.repo)], capture_output=True, text=True,
                              env=self.env, check=False, timeout=60)
        self.assertIn("stopped at the", done.stdout)
        time.sleep(4)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    import unittest

    unittest.main()
