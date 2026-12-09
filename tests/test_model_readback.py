"""A model readback that names another model is reported as a mismatch, never as proof."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = ROOT / "skills" / "nobrainer-sessions"
POLICY = ROOT / "skills" / "nobrainer-tech-flow" / "references" / "model-routing.md"


def words(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


class ModelReadbackTests(unittest.TestCase):
    def test_worker_report_has_a_mismatch_value(self) -> None:
        protocol = (SESSIONS / "references" / "protocol.md").read_text(encoding="utf-8")
        field = re.search(r"^MODEL_READBACK: (.+)$", protocol, re.M)
        self.assertIsNotNone(field)
        self.assertEqual(
            [value.strip() for value in field.group(1).split("|")],
            ["VERIFIED", "MISMATCH", "UNSUPPORTED", "UNKNOWN"],
        )

    def test_policy_and_sessions_never_count_a_mismatch_as_proof(self) -> None:
        policy = words(POLICY)
        self.assertIn("is `MISMATCH`: never proof of the request", policy)
        self.assertIn("do not send a configuration the host is known not to support", policy)
        self.assertIn("is `MISMATCH`, never proof", words(SESSIONS / "SKILL.md"))

    def test_receive_audit_moved_out_of_the_protocol_and_is_linked(self) -> None:
        audit = SESSIONS / "references" / "receive-audit.md"
        text = audit.read_text(encoding="utf-8")
        for section in ("## RECEIVE_AUDIT checklist", "## Retry and recovery record"):
            self.assertIn(section, text)
        self.assertIn("(receive-audit.md)", (SESSIONS / "references" / "protocol.md").read_text(encoding="utf-8"))
        self.assertIn("(references/receive-audit.md)", (SESSIONS / "SKILL.md").read_text(encoding="utf-8"))

    def test_session_files_stay_under_300_lines(self) -> None:
        for path in (SESSIONS / "SKILL.md", *sorted((SESSIONS / "references").glob("*.md"))):
            with self.subTest(path=path.name):
                self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), 300)


if __name__ == "__main__":
    unittest.main()
