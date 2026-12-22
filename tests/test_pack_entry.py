"""Entry detection for a role pack: from zero, taking over, verifying a change, maintaining,
and one stored answer when the signals conflict."""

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

import flow_entry  # noqa: E402
import flow_packs  # noqa: E402


class EntryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        # The job that runs these tests may itself be a pull request; the entry reads those variables.
        env = {key: value for key, value in os.environ.items() if key != "CI" and not key.startswith(("CI_", "GITHUB_"))}
        patcher = mock.patch.dict(os.environ, {**env, flow_packs.PATH_ENV: str(FIXTURE)}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        *args], check=True, capture_output=True)

    def commit(self, name: str, text: str = "x\n") -> None:
        (self.repo / name).write_text(text, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "flow_entry.py"), "--cwd", str(self.repo),
                               "--role", "qa", *args], capture_output=True, text=True, env=dict(os.environ))

    def state(self) -> Path:
        return self.repo / ".nobrainer" / "qa" / "state.json"

    def test_a_repository_with_no_code_is_from_zero(self) -> None:
        self.assertEqual("from-zero", flow_entry.detect(self.repo, "qa")["mode"])
        self.commit("README.md")
        self.commit(".gitignore")
        done = self.cli()
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ENTRY: from-zero (signals)", done.stdout)

    def test_code_the_role_has_not_seen_is_taken_over(self) -> None:
        self.commit("app.py")
        done = self.cli()
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ENTRY: take-over (signals)", done.stdout)
        self.assertFalse(self.state().exists(), "detection alone writes nothing")
        (self.repo / "docs").mkdir()
        self.commit("docs/README.md")
        self.assertEqual("take-over", flow_entry.detect(self.repo / "docs", "qa")["mode"],
                         "run from a folder holding only a README, the whole tree still counts")

    def test_a_known_project_is_maintained_and_a_branch_ahead_is_a_change_to_verify(self) -> None:
        self.commit("app.py")
        flow_packs.write(self.repo, "qa", "state.json", b"{}\n")
        self.assertEqual("maintain", flow_entry.detect(self.repo, "qa")["mode"],
                         "the untracked .nobrainer folder is not a pending change")
        self.git("checkout", "-q", "-b", "feature")
        self.commit("feature.py")
        self.assertEqual("verify-change", flow_entry.detect(self.repo, "qa")["mode"])

    def test_conflicting_signals_ask_once_and_the_stored_answer_is_reused(self) -> None:
        self.commit("app.py")
        (self.repo / "app.py").write_text("changed\n", encoding="utf-8")
        asked = self.cli()
        self.assertEqual(3, asked.returncode, asked.stderr)
        self.assertIn("ENTRY_QUESTION: take over the whole project, or verify only the change on branch main?",
                      asked.stdout)
        self.assertIn("OPTIONS: take-over verify-change", asked.stdout)
        self.assertFalse(self.state().exists())
        answered = self.cli("--answer", "take-over")
        self.assertEqual(0, answered.returncode, answered.stderr)
        self.assertIn("ENTRY: take-over (answer)", answered.stdout)
        stored = json.loads(self.state().read_text(encoding="utf-8"))["entry"]
        self.assertEqual(("take-over", "main"), (stored["mode"], stored["branch"]))
        again = self.cli()
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertIn("ENTRY: take-over (answer)", again.stdout, "the same branch is not asked again")
        self.git("commit", "-q", "-am", "edit")
        self.assertEqual("maintain", flow_entry.detect(self.repo, "qa")["mode"],
                         "with the change committed on the default branch the answer no longer applies")
        (self.repo / "app.py").write_text("another\n", encoding="utf-8")
        self.assertEqual(("verify-change", "signals"), self.mode(),
                         "a later, unrelated change on the same branch does not bring the answer back")

    def test_an_answer_on_a_branch_lasts_until_its_commits_land(self) -> None:
        self.commit("app.py")
        self.git("checkout", "-q", "-b", "feature")
        self.commit("feature.py")
        flow_entry.answer(self.repo, "qa", "take-over")
        self.commit("more.py")
        self.assertEqual(("take-over", "answer"), self.mode(), "more commits on the branch are the same change")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feature")
        self.git("branch", "-q", "-D", "feature")
        self.git("checkout", "-q", "-b", "feature")
        self.commit("next.py")
        self.assertEqual(("verify-change", "signals"), self.mode(), "a new branch of the same name is a new change")

    def test_an_answer_before_a_new_branch_first_commit_survives_that_commit(self) -> None:
        self.commit("app.py")
        self.git("checkout", "-q", "-b", "feature")
        (self.repo / "app.py").write_text("changed\n", encoding="utf-8")
        flow_entry.answer(self.repo, "qa", "take-over")
        self.git("commit", "-q", "-am", "edit")
        self.assertEqual(("take-over", "answer"), self.mode(), "the change is on the branch, not yet on main")

    def test_new_untracked_code_after_a_readme_commit_is_code(self) -> None:
        self.commit("README.md")
        (self.repo / "app.py").write_text("x\n", encoding="utf-8")
        self.assertIn("question", flow_entry.detect(self.repo, "qa"))

    def mode(self) -> tuple[str, str]:
        found = flow_entry.detect(self.repo, "qa")
        return found.get("mode", "question"), found.get("source", "")

    def test_an_answer_keeps_what_the_pack_stored_and_needs_an_open_question(self) -> None:
        self.commit("app.py")
        refused = self.cli("--answer", "verify-change")
        self.assertEqual(1, refused.returncode)
        self.assertIn("ENTRY_NO_QUESTION: the mode is already take-over", refused.stderr)
        self.git("checkout", "-q", "-b", "feature")
        self.commit("feature.py")
        self.assertIn("question", flow_entry.detect(self.repo, "qa"))
        flow_entry.answer(self.repo, "qa", "verify-change")
        state = json.loads(self.state().read_text(encoding="utf-8"))
        state["baseline"] = "kept"
        self.state().write_text(json.dumps(state), encoding="utf-8")
        found = flow_entry.detect(self.repo, "qa")
        self.assertEqual(("verify-change", "answer"), (found["mode"], found["source"]))
        self.assertEqual("kept", json.loads(self.state().read_text(encoding="utf-8"))["baseline"])

    def test_a_state_file_that_is_not_an_object_is_refused_and_left_as_it_is(self) -> None:
        self.commit("app.py")
        (self.repo / "app.py").write_text("changed\n", encoding="utf-8")
        self.state().parent.mkdir(parents=True)
        self.state().write_text("[1]\n", encoding="utf-8")
        done = self.cli("--answer", "take-over")
        self.assertEqual(1, done.returncode)
        self.assertIn("ENTRY_STATE_INVALID", done.stderr)
        self.assertEqual("[1]\n", self.state().read_text(encoding="utf-8"))

    def test_a_role_no_installed_pack_has_is_refused(self) -> None:
        done = subprocess.run([sys.executable, str(SCRIPTS / "flow_entry.py"), "--cwd", str(self.repo),
                               "--role", "ops"], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(1, done.returncode)
        self.assertIn("PACK_NOT_INSTALLED", done.stderr)
        self.assertFalse((self.repo / ".nobrainer").exists())


if __name__ == "__main__":
    unittest.main()
