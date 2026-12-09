"""Autopilot regressions found in a head-to-head trial: ten parallel items, CI on a busy pool."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also as `python3 -m unittest tests.<module>`

from test_flow_autopilot import DOD, AutopilotCase, git  # noqa: E402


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

    def test_a_conflict_gets_its_round_after_the_last_round_was_used(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CHECKS"] = "1"
        self.autopilot("--execute", "--max-rounds", "1", plan={"5": "commit"})  # passed on its only round
        self.move_base("feature.txt", "someone else's line\n")
        self.env["FAKE_CHECKS"] = "0"
        self.autopilot("--execute", "--max-rounds", "1", plan={"5": "commit"})
        agents = sum("args" in c for c in self.calls())
        self.autopilot("--execute", "--max-rounds", "1", plan={"5": "nothing"})
        self.assertEqual(agents + 1, sum("args" in c for c in self.calls()))
        self.assertEqual("BLOCKED", self.state()["items"]["5"]["state"])  # unresolved: no endless rounds
        self.autopilot("--execute", "--max-rounds", "1", plan={"5": "nothing"})
        self.assertEqual(agents + 1, sum("args" in c for c in self.calls()))

    def test_a_conflict_round_counts_against_max_items(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CHECKS"] = "1"
        self.autopilot("--execute", plan={"5": "commit"})
        self.move_base("feature.txt", "someone else's line\n")
        self.env["FAKE_CHECKS"] = "0"
        self.autopilot("--execute", plan={"5": "commit"})
        agents = sum("args" in c for c in self.calls())
        capped = self.autopilot("--execute", "--max-items", "0", plan={"5": "nothing"})
        self.assertIn("ITEM 5: NEEDS_SYNC (waits for a run with room under --max-items)", capped.stdout)
        self.assertEqual(agents, sum("args" in c for c in self.calls()))

    def held_issue(self) -> list:
        return [{"number": 5, "title": "Add feature", "labels": [{"name": "P1"}], "createdAt": "2026-12-01",
                 "body": DOD},
                {"number": 7, "title": "Agent idea", "labels": [], "createdAt": "2099-01-01T00:00:00Z", "body": DOD}]

    def test_an_issue_opened_during_a_round_is_held_until_a_person_removes_the_label(self) -> None:
        self.grant("open_pr")
        self.grant("issues")
        done = self.autopilot("--execute", plan={"5": "commit", "7": "commit"}, issues=self.held_issue())
        self.assertIn("ITEM 5: MERGED", done.stdout)
        self.assertNotIn("ITEM 7", done.stdout)
        listed = [c["gh"] for c in self.calls() if c.get("gh", [])[:2] == ["issue", "list"] and "--search" in c["gh"]]
        self.assertTrue(listed and all("@me" in call for call in listed))  # only the runner's own account
        held = [c["gh"] for c in self.calls() if c.get("gh", [])[:3] == ["issue", "edit", "7"]]
        self.assertIn(["issue", "edit", "7", "--add-label", "needs-decision"], held)
        self.assertIn("remove the label to queue it", self.notes.read_text(encoding="utf-8"))
        self.assertNotIn("7", self.state()["items"])  # the label holds it, not local state
        prompts = [c["args"] for c in self.calls() if "args" in c]
        self.assertTrue(all("Do not open issues" in json.dumps(p) for p in prompts))
        issues = self.held_issue()[1:]
        issues[0]["createdAt"] = "2026-12-02"  # a person removed the label: the queue offers it again
        again = self.autopilot("--execute", plan={"7": "commit"}, issues=issues)
        self.assertIn("ITEM 7:", again.stdout)

    def test_a_held_issue_found_in_a_conflict_round_does_not_break_the_run(self) -> None:
        self.grant("open_pr")  # no issues consent: the hold is recorded locally
        self.env["FAKE_CHECKS"] = "1"
        self.autopilot("--execute", plan={"5": "commit"})
        self.move_base("feature.txt", "someone else's line\n")
        self.env["FAKE_CHECKS"] = "0"
        self.autopilot("--execute", plan={"5": "commit"})
        last = self.autopilot("--execute", plan={"5": "nothing"}, issues=self.held_issue())
        self.assertNotIn("AUTOPILOT_ERROR", last.stderr)
        self.assertEqual("AGENT_OPENED", self.state()["items"]["7"]["state"])

    def test_an_update_whose_push_failed_is_pushed_on_the_next_run(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CHECKS"] = "1"
        self.autopilot("--execute", plan={"5": "commit"})
        self.move_base("other.txt", "another change\n")
        hook = self.origin / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.env["FAKE_CHECKS"] = "0"
        self.autopilot("--execute", plan={"5": "commit"})  # merged locally, the push is refused
        hook.unlink()
        again = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: CHECKS_PENDING (checks rechecked)", again.stdout)
        branch = self.state()["items"]["5"]["branch"]
        self.assertIn("another merge", git(self.repo, "log", "--format=%s", f"origin/{branch}"))

if __name__ == "__main__":
    unittest.main()
