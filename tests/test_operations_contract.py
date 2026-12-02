"""Operations contract: delegation table, templates, autopilot caps, routines and hygiene."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFS = ROOT / "skills" / "nobrainer-tech-flow" / "references"


def text(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


class OperationsContractTests(unittest.TestCase):
    def test_delegation_table_names_every_route_with_main_first(self) -> None:
        delivery = text(REFS / "delivery.md")
        section = delivery[delivery.index("## Operations: who does the work"):delivery.index("## GDD")]
        routes = ("MAIN, no delegation", "One foreground native worker", "One standing worker for the whole series",
                  "A background job without a model", "A background session", "A scheduled routine",
                  "Experimental team features stay off")
        positions = [section.index(route) for route in routes]
        self.assertEqual(sorted(positions), positions)
        for rule in ("Packets sized to the context", "Compaction at a task boundary",
                     "Handoff = tracker link + `AGENTS.md`", "Three times becomes a script",
                     "the agent never changes it mid-run"):
            self.assertIn(rule, section)
        for field in ("GOAL:", "DONE WHEN (checkable):", "MUST NOT:", "LIMITS:", "LOAD: can-do",
                      "STATUS: done | blocked | failed | needs-decision", "NOT VERIFIED:", "COST:"):
            self.assertIn(field, section)

    def test_issue_autopilot_has_hard_caps_and_moves_on_at_a_gate(self) -> None:
        autopilot = text(REFS / "issue-autopilot.md")
        for rule in ("max_turns", "budget", "3 failed rounds", "Push only to this branch", "--claim-label in-progress",
                     "`ready-to-merge`", "resumed on that PR's branch",
                     "send one notification", "take the next item", "Never wait idle",
                     "An agent's approval never counts as a human review", "flow_queue.py next",
                     "flow_dod.py check"):
            self.assertIn(rule, autopilot)
        self.assertIn("issue-autopilot.md", text(REFS / "autopilot.md"))

    def test_routines_check_dod_dedupe_and_prefer_events(self) -> None:
        routines = text(REFS / "routines.md")
        for rule in ("Prefer an event", "One routine per repository and kind", "flow_dod.py check",
                     "<!-- flow-dod-proposal -->", "Never post a second proposal", "never both",
                     "Run one runner per repository at a time", "not a lock",
                     "flow_worktrees.py prune", "Never merge without the `auto_merge` consent",
                     "sees only committed files"):
            self.assertIn(rule, routines)

    def test_sessions_and_worktrees_carry_the_same_rules(self) -> None:
        sessions = text(ROOT / "skills" / "nobrainer-sessions" / "SKILL.md")
        self.assertIn("## Standing workers and task-boundary compaction", sessions)
        self.assertIn("delivery.md#operations-who-does-the-work", sessions)
        hygiene = text(REFS / "worktrees.md")
        for rule in ("fresh `origin/<default>`", "`.git/info/exclude`", "never moved to a trash folder",
                     "flow_worktrees.py prune --apply", "writer readback", "no running process uses"):
            self.assertIn(rule, hygiene)


if __name__ == "__main__":
    unittest.main()
