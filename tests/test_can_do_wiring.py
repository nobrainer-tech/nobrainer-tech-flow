"""can-do is wired into every Flow entry surface with one precedence order."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def normalized(relative: str) -> str:
    return " ".join((ROOT / relative).read_text(encoding="utf-8").split())


def load_personalization():
    spec = importlib.util.spec_from_file_location(
        "install_personalization_for_can_do", ROOT / "scripts" / "install_personalization.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # Dataclasses look up their defining module in sys.modules while the module runs.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class CanDoWiringTests(unittest.TestCase):
    def test_entry_skill_states_the_precedence_order(self) -> None:
        text = normalized("skills/nobrainer-tech-flow/SKILL.md")
        section = text[text.index("## Working method: can-do") : text.index("Read a reference only")]
        # Soft wording: Flow must keep working when can-do is absent.
        self.assertIn("When a `can-do` skill is installed, load it before your first action", section)
        user = section.index("the user's and the host's instructions")
        can_do = section.index("then can-do for working behaviour")
        flow = section.index("then this skill for procedure")
        self.assertLess(user, can_do)
        self.assertLess(can_do, flow)
        self.assertIn("can-do's wording wins", section)
        self.assertIn("without can-do, this skill's contracts are the minimum", section)
        self.assertIn("Never load two copies", section)

    def test_work_to_done_points_to_can_do_and_keeps_its_fallback(self) -> None:
        text = normalized("skills/nobrainer-tech-flow/SKILL.md")
        contract = text[text.index("## Work to done") : text.index("## Choose the smallest workflow")]
        self.assertIn("can-do owns this behaviour when installed", contract)
        # The fallback contract stays (tests/test_work_to_done.py checks the rest).
        self.assertIn("Silence is never consent", contract)

    def test_entry_skill_stays_within_its_budget(self) -> None:
        # The always-loaded entry skill pays for the can-do pointer by dropping lines
        # that can-do now owns; the budget from tests/test_suite.py still holds.
        skill = (ROOT / "skills" / "nobrainer-tech-flow" / "SKILL.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(skill.split()), 1600)
        self.assertLessEqual(len(skill.splitlines()), 200)

    def test_bootstrap_and_both_installer_blocks_name_can_do_softly(self) -> None:
        bootstrap = normalized("adapters/bootstrap.md")
        self.assertIn("When installed, `can-do` owns working behaviour beneath user and host instructions", bootstrap)
        block = load_personalization().build_block(None, True, False, None)
        line = (
            "- When the `can-do` skill is installed, load it with `nobrainer-tech-flow`: it owns "
            "working behaviour beneath the user's and the host's instructions, and Flow owns the procedure."
        )
        self.assertIn(line, block.splitlines())
        self.assertIn(line, (ROOT / "scripts" / "install.sh").read_text(encoding="utf-8").splitlines())

    def test_curation_records_the_ownership_decision(self) -> None:
        curation = normalized("docs/SKILL_CURATION.md")
        self.assertIn("can-do wins on behaviour, beneath the user's and the host's instructions", curation)
        self.assertIn("can-do grows only by additions upstream", curation)

    def test_overlapping_behaviour_prose_defers_to_can_do(self) -> None:
        delivery = normalized("skills/nobrainer-tech-flow/references/delivery.md")
        self.assertIn("its communication section owns progress and report style", delivery)
        self.assertIn("this section is Flow's procedure before any `BLOCKED` status", delivery)
        # The procedural contracts stay.
        for kept in ("OWNER_ACTION", "EXTERNAL_UNAVAILABLE", "POLICY_DENIED", "TECHNICAL_FAILURE", "Blocked: <acceptance item>"):
            self.assertIn(kept, delivery)


if __name__ == "__main__":
    unittest.main()
