"""The unattended runner keeps every bundled item's claim and state honest."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import autopilot_github  # noqa: E402
import flow_config  # noqa: E402
import flow_merge  # noqa: E402
from test_flow_autopilot import AutopilotCase  # noqa: E402
from test_issue_labels_bundles import item  # noqa: E402

ISSUES = [item(5, ["prio:P1", "area:web"], "2026-12-01"), item(6, ["prio:P2", "area:web"], "2026-12-02"),
          item(7, ["prio:P2", "area:docs"], "2026-12-03")]


class BundleSafetyTests(AutopilotCase):
    def setUp(self) -> None:
        super().setUp()
        self.grant("open_pr")

    def no_auto_merge(self) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=false"])

    def write_state(self, items: dict) -> None:
        path = self.repo / ".nobrainer" / "autopilot" / "state.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"items": items, "notifications": []}), encoding="utf-8")

    def test_a_failed_release_waits_and_is_retried_on_its_own(self) -> None:
        self.no_auto_merge()
        self.grant("issues")
        self.env.update(FAKE_UNBUNDLE="6", FAKE_REMOVE_FAIL="6")
        done = self.autopilot("--execute", "--max-items", "1", plan={"5": "commit"}, issues=ISSUES)
        self.assertEqual(0, done.returncode, done.stderr)
        entry = self.state()["items"]["6"]
        self.assertEqual("CLAIM_RELEASE_PENDING", entry["state"])
        self.assertNotIn("lead", entry)
        del self.env["FAKE_REMOVE_FAIL"]
        self.autopilot("--execute", "--max-items", "0", issues=ISSUES)
        self.assertEqual("INTERRUPTED", self.state()["items"]["6"]["state"])

    def test_a_retry_never_touches_an_item_another_lead_holds(self) -> None:
        self.write_state({"5": {"state": "WORKING", "rounds": 1, "bundle": ["6"]},
                          "6": {"state": "BUNDLED", "rounds": 0, "lead": "9"},
                          "9": {"state": "NEEDS_REVIEW", "rounds": 1, "bundle": ["6"]}})
        self.autopilot("--execute", "--max-items", "0", issues=ISSUES)
        items = self.state()["items"]
        self.assertEqual("INTERRUPTED", items["5"]["state"])
        self.assertEqual(("BUNDLED", "9"), (items["6"]["state"], items["6"]["lead"]))

    def test_no_merge_while_the_pr_misses_a_bundled_issue(self) -> None:
        self.env["FAKE_CLOSES"] = "5"  # someone took `Fixes #6` out of the body
        done = self.autopilot("--execute", "--max-items", "1", plan={"5": "commit"}, issues=ISSUES)
        self.assertIn("ITEM 5: AWAITING_REVIEW", done.stdout)
        self.assertIn("no longer closes or names 6", self.notes.read_text(encoding="utf-8"))
        self.assertFalse(any(c.get("gh", [])[:2] == ["pr", "merge"] for c in self.calls()))

    def test_a_merged_pr_that_missed_an_item_releases_it(self) -> None:
        self.no_auto_merge()
        self.env["FAKE_CLOSES"] = "5"
        Path(str(self.log) + ".merged").touch()  # merged by a person meanwhile
        done = self.autopilot("--execute", "--max-items", "1", plan={"5": "commit"}, issues=ISSUES)
        self.assertIn("ITEM 5: MERGED", done.stdout)
        items = self.state()["items"]
        self.assertEqual("RELEASED", items["6"]["state"])
        self.assertEqual([], items["5"]["bundle"])

    def test_an_issue_with_an_open_pr_is_not_bundled(self) -> None:
        self.env["FAKE_OPEN_PRS"] = json.dumps([{"closingIssuesReferences": [{"number": 6}]}])
        done = self.autopilot(plan={"5": "commit"}, issues=ISSUES)
        self.assertIn("DRY_RUN: next issues item 5", done.stdout)
        self.assertNotIn("bundled", done.stdout)

    def test_a_blocked_member_stays_out_with_its_lead(self) -> None:
        self.write_state({"5": {"state": "BLOCKED", "rounds": 3, "bundle": ["6"]},
                          "6": {"state": "BLOCKED", "rounds": 0, "lead": "5"}})
        done = self.autopilot(issues=ISSUES)
        self.assertIn("DRY_RUN: next issues item 7", done.stdout)

    def test_a_dropped_item_waits_for_a_later_run(self) -> None:
        self.no_auto_merge()
        self.env["FAKE_UNBUNDLE"] = "6"
        done = self.autopilot("--execute", "--max-items", "2", plan={"5": "commit", "7": "commit"}, issues=ISSUES)
        self.assertIn("ITEM 7:", done.stdout)
        self.assertNotIn("ITEM 6:", done.stdout)


class CoveredKeyTests(unittest.TestCase):
    def test_only_own_linked_issues_and_named_task_files_count(self) -> None:
        facts = {"url": "https://github.com/acme/app/pull/3",
                 "body": "Fixes #8\nTask file `.nobrainer/tasks/don't break.md`\nReplace '.nobrainer/tasks/old' with MIGRATION.md",
                 "closingIssuesReferences": [{"number": 6, "repository": {"name": "other", "owner": {"login": "acme"}}},
                                             {"number": 7, "repository": {"name": "app", "owner": {"login": "acme"}}}]}
        self.assertEqual({"issue-7", "file-don't break"}, flow_merge.covered_keys(facts))  # a keyword alone: no

    def test_unmark_reopens_a_task_file_the_runner_put_in_review(self) -> None:
        import tempfile  # noqa: PLC0415
        with tempfile.TemporaryDirectory() as tmp:
            task = Path(tmp) / "6.md"
            task.write_text("# Task 6\nSTATUS: IN_REVIEW\n", encoding="utf-8")
            autopilot_github.unmark(Path(tmp), Path(tmp), {"source": "files", "next": "6"}, False)
            self.assertIn("STATUS: OPEN", task.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
