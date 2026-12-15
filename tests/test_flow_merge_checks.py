"""Every check on the head holds the merge, not only the required ones (nobrainer-tech-flow#295).

nobrainer-harness#1230 had no required checks; its only CI run was cancelled after
"841 passed; 0 failed", GitHub said `UNSTABLE`, and `flow_merge.py check` printed
`MERGE_READY`.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import flow_merge  # noqa: E402
from test_flow_merge import MergeCase, facts  # noqa: E402


def run(name: str, conclusion: str | None, status: str = "COMPLETED", run_id: int = 100, job: int = 1,
        workflow: str = "check") -> dict:
    url = f"https://github.com/owner/repo/actions/runs/{run_id}/job/{job}"
    return {"__typename": "CheckRun", "name": name, "workflowName": workflow, "status": status,
            "conclusion": conclusion, "detailsUrl": url}


def status(context: str, state: str) -> dict:
    return {"__typename": "StatusContext", "context": context, "state": state}


CODERABBIT_SKIP = run("CodeRabbit", "NEUTRAL", workflow="")  # what "Review skipped" looks like


class CheckGateTests(MergeCase):
    def blockers(self, rollup: list[dict], merge_state: str = "UNSTABLE") -> str:
        self.dod("PASS")
        return " ".join(flow_merge.readiness(self.repo, facts(mergeStateStatus=merge_state,
                                                             statusCheckRollup=rollup)))

    def test_a_cancelled_check_blocks_without_required_checks(self) -> None:
        reason = self.blockers([run("check", "CANCELLED"), CODERABBIT_SKIP])
        self.assertIn("not passed on the head: check (cancelled)", reason)

    def test_failing_timed_out_and_errored_checks_block(self) -> None:
        for rollup, name in (([run("check", "FAILURE")], "check (failure)"),
                             ([run("check", "TIMED_OUT")], "check (timed_out)"),
                             ([run("check", "STARTUP_FAILURE")], "check (startup_failure)"),
                             ([status("ci/legacy", "ERROR")], "ci/legacy (error)"),
                             ([status("ci/legacy", "FAILURE")], "ci/legacy (failure)")):
            self.assertIn(name, self.blockers(rollup), rollup)

    def test_a_pending_check_blocks(self) -> None:
        self.assertIn("still running on the head: check",
                      self.blockers([run("check", None, status="IN_PROGRESS")], merge_state="CLEAN"))
        self.assertIn("still running on the head: ci/legacy",
                      self.blockers([status("ci/legacy", "PENDING")], merge_state="CLEAN"))

    def test_an_explicit_skip_or_neutral_result_is_not_a_failure(self) -> None:
        self.assertEqual("", self.blockers([run("check", "SUCCESS"), CODERABBIT_SKIP,
                                            run("docs", "SKIPPED"), status("ci/legacy", "SUCCESS")]))

    def test_coderabbit_is_never_waited_for_but_its_failure_counts(self) -> None:
        self.assertEqual("", self.blockers([run("check", "SUCCESS"),
                                            run("CodeRabbit", None, status="IN_PROGRESS", workflow="")]))
        self.assertIn("CodeRabbit (failure)", self.blockers([run("CodeRabbit", "FAILURE", workflow="")]))

    def test_a_newer_workflow_run_replaces_the_cancelled_one(self) -> None:
        cancelled = run("check", "CANCELLED", run_id=100)
        passed = run("check", "SUCCESS", run_id=101, job=7)
        self.assertEqual("", self.blockers([cancelled, passed]))
        self.assertEqual("", self.blockers([passed, cancelled]))
        self.assertIn("check (cancelled)", self.blockers([run("check", "SUCCESS", run_id=99), cancelled]))

    def test_same_name_jobs_of_one_run_are_independent(self) -> None:
        """Matrix jobs with one display name in the same run (Codex review of #296)."""
        failed, passed = run("test", "FAILURE", job=1), run("test", "SUCCESS", job=2)
        self.assertIn("test (failure)", self.blockers([failed, passed]))
        self.assertIn("test (failure)", self.blockers([passed, failed]))
        self.assertIn("still running", self.blockers([passed, run("test", None, status="QUEUED", job=3)]))

    def test_a_check_whose_run_cannot_be_told_is_never_dropped(self) -> None:
        unknown = run("check", "CANCELLED") | {"detailsUrl": ""}
        self.assertIn("check (cancelled)", self.blockers([unknown, run("check", "SUCCESS", run_id=200)]))

    def test_a_pr_with_no_checks_or_no_rollup_is_not_held_by_this_rule(self) -> None:
        self.assertEqual("", self.blockers([], merge_state="CLEAN"))
        self.dod("PASS")
        self.assertEqual([], flow_merge.readiness(self.repo, facts()))

    def test_the_pr_query_asks_github_for_the_checks(self) -> None:
        self.assertIn("statusCheckRollup", flow_merge.FIELDS.split(","))


if __name__ == "__main__":
    unittest.main()
