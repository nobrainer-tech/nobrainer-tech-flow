"""Bot review of the autopilot runner: verdict parsing, claim-label consent, pending checks, PRs for any verdict."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_flow_autopilot as base  # noqa: E402
from test_flow_autopilot import flow_config  # noqa: E402

TRICK = "## DoD\n- [ ] the feature exists `$ test -f feature.txt`\n- [ ] report `$ echo DOD_PASS: x at y; false`\n"
MANUAL = "## DoD\n- [ ] the feature exists `$ test -f feature.txt`\n- [ ] a person likes the wording\n"


class ReviewFixTests(base.AutopilotCase):
    def issue_body(self, body: str) -> None:
        issues = json.loads(self.env["FAKE_ISSUES"])
        issues[0]["body"] = body
        self.env["FAKE_ISSUES"] = json.dumps(issues)

    def merges(self) -> list:
        return [c["gh"] for c in self.calls() if "gh" in c and c["gh"][:2] == ["pr", "merge"]]

    def auto_merge(self) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=true"])
        self.grant("open_pr")
        self.grant("auto_merge", "main")

    def test_text_in_a_dod_item_is_never_read_as_the_verdict(self) -> None:
        self.issue_body(TRICK)
        self.auto_merge()
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertNotIn("MERGED", done.stdout)
        self.assertEqual([], self.merges())
        self.assertIn("DoD FAIL", done.stdout)

    def test_the_claim_label_needs_the_issues_consent(self) -> None:
        self.grant("issues", decision="deny")
        self.autopilot("--execute", plan={"5": "commit"})
        edits = [c["gh"] for c in self.calls() if "gh" in c and c["gh"][:2] == ["issue", "edit"]]
        self.assertEqual([], edits)

    def test_running_checks_are_checked_again_on_the_next_run(self) -> None:
        self.auto_merge()
        self.env["FAKE_CHECKS"] = "8"
        first = self.autopilot("--execute", "--checks-wait-minutes", "0", plan={"5": "commit"})
        self.assertIn("ITEM 5: CHECKS_PENDING", first.stdout)
        self.assertEqual([], self.merges())
        self.env["FAKE_CHECKS"] = "0"
        second = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED (checks rechecked)", second.stdout)
        self.assertEqual(1, len(self.merges()))

    def test_a_manual_dod_item_opens_the_pr_and_hands_over(self) -> None:
        self.issue_body(MANUAL)
        self.auto_merge()
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: NEEDS_REVIEW (rounds 1, DoD NEEDS_MANUAL)", done.stdout)
        self.assertTrue(any(c["gh"][:2] == ["pr", "create"] for c in self.calls() if "gh" in c))
        self.assertEqual([], self.merges())
        self.assertEqual(1, len(self.notes.read_text(encoding="utf-8").splitlines()))


if __name__ == "__main__":
    import unittest

    unittest.main()
