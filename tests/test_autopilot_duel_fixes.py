"""Autopilot regressions found in a head-to-head trial: ten parallel items, CI on a busy pool."""

from __future__ import annotations

import json
import unittest

from test_flow_autopilot import DOD, AutopilotCase, git


class DuelFixes(AutopilotCase):
    def test_a_check_that_has_not_started_yet_waits_instead_of_failing(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_NO_CHECKS"] = "1"
        done = self.autopilot("--execute", "--checks-wait-minutes", "0", plan={"5": "commit"})
        self.assertIn("ITEM 5: CHECKS_PENDING", done.stdout)
        del self.env["FAKE_NO_CHECKS"]  # CI started and passed
        again = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED (checks rechecked)", again.stdout)

    def test_red_checks_are_read_again_on_the_next_run(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CHECKS"] = "1"
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: CHECKS_FAILED", done.stdout)
        self.env["FAKE_CHECKS"] = "0"  # a re-run turned them green
        again = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED (checks rechecked)", again.stdout)

    def move_base(self, name: str, text: str) -> None:
        other = self.repo.parent / "other"
        git(self.repo.parent, "clone", "-q", str(self.origin), str(other))
        (other / name).write_text(text, encoding="utf-8")
        git(other, "add", name)
        git(other, "commit", "-q", "-m", "another merge")
        git(other, "push", "-q", "origin", "main")

    def test_a_base_that_moved_is_taken_in_before_the_merge(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CHECKS"] = "1"  # hold the first PR open while another one lands
        self.autopilot("--execute", plan={"5": "commit"})
        self.move_base("other.txt", "another change\n")
        self.env["FAKE_CHECKS"] = "0"
        again = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: CHECKS_PENDING (checks rechecked)", again.stdout)
        branch = self.state()["items"]["5"]["branch"]
        self.assertIn("another merge", git(self.repo, "log", "--format=%s", f"origin/{branch}"))
        last = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED (checks rechecked)", last.stdout)

    def test_a_conflict_with_the_base_goes_back_to_the_agent(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CHECKS"] = "1"
        self.autopilot("--execute", plan={"5": "commit"})
        self.move_base("feature.txt", "someone else's line\n")
        self.env["FAKE_CHECKS"] = "0"
        again = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: NEEDS_SYNC", again.stdout)
        self.assertIn("keep the changes of both sides", self.state()["items"]["5"]["feedback"])
        self.assertFalse(any("gh" in c and c["gh"][:2] == ["pr", "merge"] for c in self.calls()))
        agents = sum("args" in c for c in self.calls())
        self.autopilot("--execute", plan={"5": "nothing"})
        self.assertEqual(agents + 1, sum("args" in c for c in self.calls()))  # one round on the conflict

    def test_an_issue_opened_during_a_round_is_held_for_a_person(self) -> None:
        self.grant("open_pr")
        self.grant("issues")
        issues = [{"number": 5, "title": "Add feature", "labels": [{"name": "P1"}], "createdAt": "2026-12-01",
                   "body": DOD},
                  {"number": 7, "title": "Agent idea", "labels": [], "createdAt": "2099-01-01T00:00:00Z",
                   "body": DOD}]
        done = self.autopilot("--execute", plan={"5": "commit", "7": "commit"}, issues=issues)
        self.assertIn("ITEM 5: MERGED", done.stdout)
        self.assertNotIn("ITEM 7", done.stdout)
        self.assertEqual("AGENT_OPENED", self.state()["items"]["7"]["state"])
        held = [c["gh"] for c in self.calls() if c.get("gh", [])[:3] == ["issue", "edit", "7"]]
        self.assertIn(["issue", "edit", "7", "--add-label", "needs-decision"], held)
        self.assertIn("kept out of the queue", self.notes.read_text(encoding="utf-8"))
        prompts = [c["args"] for c in self.calls() if "args" in c]
        self.assertTrue(all("Do not open issues" in json.dumps(p) for p in prompts))


if __name__ == "__main__":
    unittest.main()
