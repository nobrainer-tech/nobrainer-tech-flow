"""A role pack's section of the evidence report: bound to the commit it was recorded at,
refused once HEAD has moved past it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "packs"
sys.path.insert(0, str(SCRIPTS))

import flow_packs  # noqa: E402


class PackSectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("app.py")
        patcher = mock.patch.dict(os.environ, {flow_packs.PATH_ENV: str(FIXTURE)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name: str) -> None:
        (self.repo / name).write_text("x\n", encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "flow_evidence.py"), "--cwd", str(self.repo), *args],
                              capture_output=True, text=True, env=dict(os.environ))

    def test_a_pack_section_is_bound_to_head_and_shown_in_the_report(self) -> None:
        self.assertEqual(0, self.cli("record", "--name", "tests", "--", sys.executable, "-c", "pass").returncode)
        done = self.cli("record", "--name", "skipped-tests", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.assertEqual(0, done.returncode, done.stderr)
        shown = self.cli("section", "--role", "qa")
        self.assertEqual(0, shown.returncode, shown.stderr)
        card = json.loads(shown.stdout)
        self.assertEqual(("qa", self.git("rev-parse", "HEAD")), (card["role"], card["commit"]))
        self.assertEqual(["skipped-tests"], [item["name"] for item in card["records"]])
        report = self.cli("report").stdout
        self.assertIn("- section qa:", report)
        self.assertLess(report.index("-c pass` -> exit 0"), report.index("- section qa:"))
        self.assertIn("STATUS: done", report)

    def test_a_section_from_an_older_commit_is_refused(self) -> None:
        self.cli("record", "--name", "skipped-tests", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.commit("next.py")
        stale = self.cli("section", "--role", "qa")
        self.assertEqual(1, stale.returncode)
        self.assertIn("SECTION_STALE: qa was last recorded at", stale.stderr)
        self.assertIn("- section qa: not run at this commit: skipped-tests", self.cli("report").stdout,
                      "the old section does not count for the new head")
        self.cli("record", "--name", "skipped-tests", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.assertEqual(0, self.cli("section", "--role", "qa").returncode)

    def test_a_later_record_at_an_older_commit_does_not_hide_the_section_at_head(self) -> None:
        self.commit("next.py")
        self.cli("record", "--name", "smoke", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.git("checkout", "-q", "HEAD~1")  # as another worktree at the older commit would
        self.cli("record", "--name", "smoke", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.git("checkout", "-q", "main")
        shown = self.cli("section", "--role", "qa")
        self.assertEqual(0, shown.returncode, shown.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), json.loads(shown.stdout)["records"][0]["head"])

    def test_a_newer_record_on_another_branch_does_not_hide_an_older_one(self) -> None:
        self.cli("record", "--name", "smoke", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.git("checkout", "-q", "-b", "other")
        self.commit("other.py")
        self.cli("record", "--name", "smoke", "--section", "qa", "--", sys.executable, "-c", "pass")
        self.git("checkout", "-q", "main")
        self.commit("next.py")
        stale = self.cli("section", "--role", "qa")
        self.assertEqual(1, stale.returncode)
        self.assertIn("SECTION_STALE", stale.stderr)

    def test_a_failing_section_record_keeps_the_report_from_saying_done(self) -> None:
        self.cli("record", "--name", "tests", "--", sys.executable, "-c", "pass")
        self.cli("record", "--name", "smoke", "--section", "qa", "--", sys.executable, "-c", "raise SystemExit(3)")
        self.assertNotIn("STATUS: done", self.cli("report").stdout)

    def test_a_section_for_a_role_no_pack_has_is_refused(self) -> None:
        done = self.cli("record", "--name", "smoke", "--section", "ops", "--", sys.executable, "-c", "pass")
        self.assertEqual(2, done.returncode)
        self.assertIn("PACK_NOT_INSTALLED", done.stderr)
        self.assertFalse((self.repo / ".nobrainer" / "evidence" / "log.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
