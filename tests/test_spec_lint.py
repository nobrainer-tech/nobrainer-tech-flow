"""Opt-in scenario profile check for spec acceptance criteria (issue #225)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "nobrainer-spec-driven-development" / "scripts" / "spec_lint.py"
sys.path.insert(0, str(SCRIPT.parent))

import spec_lint  # noqa: E402

HEADER = "| ACCEPTANCE_ID | Stimulus | Expected result | Evidence |\n|---|---|---|---|\n"
GOOD = "| AC01 | user submits an empty form | the form shows 'Name is required' | `npm test -- form` |\n"


def spec(rows: str, profile: str = "ACCEPTANCE_PROFILE: scenario\n") -> str:
    return f"# Demo\n\nSPEC_ID: demo\n{profile}\n## Acceptance\n\n{HEADER}{rows}"


class SpecLintTests(unittest.TestCase):
    def test_a_complete_scenario_passes(self) -> None:
        self.assertEqual(("OK", []), spec_lint.lint(spec(GOOD)))

    def test_a_missing_stimulus_or_result_is_named_per_criterion(self) -> None:
        rows = GOOD + "| AC02 |  | the page loads | `curl -sI /` |\n| AC03 | user clicks Save | <result> | `npm test` |\n"
        status, findings = spec_lint.lint(spec(rows))
        self.assertEqual("WARN", status)
        self.assertEqual(["AC02: MISSING_STIMULUS", "AC03: MISSING_RESULT"], findings)

    def test_joining_words_alone_do_not_count(self) -> None:
        rows = "| AC01 | AND | and TBD | - |\n"
        self.assertEqual(
            ["AC01: MISSING_STIMULUS", "AC01: MISSING_RESULT", "AC01: MISSING_EVIDENCE"],
            spec_lint.lint(spec(rows))[1],
        )

    def test_a_table_or_profile_inside_a_code_block_is_ignored(self) -> None:
        fenced = "ACCEPTANCE_PROFILE: scenario\n\n```markdown\n" + HEADER + GOOD + "```\n"
        self.assertEqual("WARN", spec_lint.lint(fenced)[0])
        self.assertIn("NO_SCENARIO_TABLE", spec_lint.lint(fenced)[1][0])
        only_fenced_profile = "```\nACCEPTANCE_PROFILE: scenario\n```\n" + HEADER + "| AC01 |  |  |  |\n"
        self.assertEqual("SKIPPED", spec_lint.lint(only_fenced_profile)[0])

    def test_an_escaped_pipe_stays_inside_its_cell(self) -> None:
        self.assertEqual(["AC01: MISSING_EVIDENCE"], spec_lint.lint(spec("| AC01 | user enters a\\|b | error shown | |\n"))[1])
        self.assertEqual(("OK", []), spec_lint.lint(spec("| AC01 | user enters a\\|b | error shown | `npm test` |\n")))

    def test_emphasis_does_not_hide_a_placeholder(self) -> None:
        self.assertEqual(
            ["AC01: MISSING_STIMULUS", "AC01: MISSING_RESULT", "AC01: MISSING_EVIDENCE"],
            spec_lint.lint(spec("| AC01 | **<stimulus>** | **TBD** | _TODO_ |\n"))[1],
        )

    def test_rows_without_outer_pipes_are_checked(self) -> None:
        self.assertEqual(["AC02: MISSING_STIMULUS", "AC02: MISSING_RESULT", "AC02: MISSING_EVIDENCE"],
                         spec_lint.lint(spec(GOOD + "AC02 | | |\n"))[1])

    def test_a_longer_fence_is_not_closed_by_a_shorter_one(self) -> None:
        example = "````markdown\n```\n| AC08 | | | |\n```\n````\n\n"
        text = spec(GOOD) + "\n" + example + HEADER + "| AC03 |  | x | y |\n"
        self.assertEqual(["AC03: MISSING_STIMULUS"], spec_lint.lint(text)[1])

    def test_an_autolink_counts_as_evidence(self) -> None:
        row = "| AC01 | user opens the report | it lists AC01 | <https://ci.example.com/runs/1> |\n"
        self.assertEqual(("OK", []), spec_lint.lint(spec(row)))
        self.assertEqual(["AC01: MISSING_EVIDENCE"], spec_lint.lint(spec("| AC01 | a | b | <evidence> |\n"))[1])

    def test_a_fully_empty_row_is_reported_not_skipped(self) -> None:
        findings = spec_lint.lint(spec(GOOD + "|  |  |  |  |\n"))[1]
        self.assertEqual(["row 2: MISSING_STIMULUS", "row 2: MISSING_RESULT", "row 2: MISSING_EVIDENCE"], findings)

    def test_a_fence_closes_only_with_its_own_marker(self) -> None:
        text = "ACCEPTANCE_PROFILE: scenario\n```\n~~~\n| AC09 |  |  |  |\n```\n" + HEADER + GOOD
        self.assertEqual(("OK", []), spec_lint.lint(text))

    def test_other_profiles_and_specs_without_a_profile_are_skipped(self) -> None:
        empty_row = "| AC01 |  |  |  |\n"
        self.assertEqual("SKIPPED", spec_lint.lint(spec(empty_row, "ACCEPTANCE_PROFILE: gherkin\n"))[0])
        self.assertEqual("SKIPPED", spec_lint.lint(spec(empty_row, ""))[0])

    def test_criteria_in_another_language_pass_by_column(self) -> None:
        row = "| AC01 | użytkownik wysyła pusty formularz | formularz pokazuje błąd | `npm test` |\n"
        self.assertEqual(("OK", []), spec_lint.lint(spec(row)))

    def test_existing_repository_specs_need_no_migration(self) -> None:
        for path in sorted((ROOT / "docs" / "specs").glob("*.md")):
            with self.subTest(path=path.name):
                self.assertEqual("SKIPPED", spec_lint.lint(path.read_text(encoding="utf-8"))[0])

    def test_strict_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            bad, good = Path(folder) / "bad.md", Path(folder) / "good.md"
            bad.write_text(spec("| AC01 |  | x | y |\n"), encoding="utf-8")
            good.write_text(spec(GOOD), encoding="utf-8")

            def run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)

            self.assertEqual(0, run(str(bad)).returncode)
            strict = run("--strict", str(bad))
            self.assertEqual(1, strict.returncode)
            self.assertIn("AC01: MISSING_STIMULUS", strict.stdout)
            self.assertIn("not ACCEPTED", strict.stdout)
            self.assertEqual(0, run("--strict", str(good)).returncode)
            self.assertEqual(2, run(str(Path(folder) / "missing.md")).returncode)


if __name__ == "__main__":
    unittest.main()
