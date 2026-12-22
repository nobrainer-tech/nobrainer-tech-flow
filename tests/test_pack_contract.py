"""What a role pack built outside this repository relies on: it is registered once per user and
project, names the Flow it needs, declares the checks its section must hold, and learns from a
CI run what the shallow, detached checkout cannot tell."""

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
EXAMPLE = ROOT / "tests" / "fixtures" / "packs" / "example-qa-pack"
sys.path.insert(0, str(SCRIPTS))

import flow_entry  # noqa: E402
import flow_evidence  # noqa: E402
import flow_packs  # noqa: E402
import flow_tasks  # noqa: E402

CI_KEYS = ("CI", "GITHUB_ACTIONS", "GITHUB_EVENT_NAME", "GITHUB_EVENT_PATH", "GITHUB_REF", "GITHUB_HEAD_REF",
           "CI_PIPELINE_SOURCE", "CI_COMMIT_BRANCH", "CI_DEFAULT_BRANCH", "CI_MERGE_REQUEST_IID")


class PackCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.new_repo("repo")
        env = {key: value for key, value in os.environ.items() if key not in (*CI_KEYS, flow_packs.PATH_ENV)}
        env["NOBRAINER_CONSENT_DIR"] = str(self.tmp / "user" / "consents")
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def new_repo(self, name: str) -> Path:
        repo = self.tmp / name
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        return repo

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name: str = "app.py", text: str = "x\n") -> None:
        (self.repo / name).write_text(text, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def pack(self, **changes) -> Path:
        """A copy of the example pack outside every folder Flow scans."""
        folder = self.tmp / "elsewhere" / "example-qa-pack"
        shutil.rmtree(folder, True)
        shutil.copytree(EXAMPLE, folder)
        manifest = {**json.loads((folder / "flow-pack.json").read_text(encoding="utf-8")), **changes}
        (folder / "flow-pack.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder

    def run_script(self, name: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / name), "--cwd", str(cwd or self.repo), *args],
                              capture_output=True, text=True, env=dict(os.environ))


class RegistryTests(PackCase):
    def test_a_registered_pack_reaches_every_flow_command_in_its_project_only(self) -> None:
        folder = self.pack()
        done = self.run_script("flow_packs.py", "add", str(folder))
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("PACK_ADDED: example-qa-pack (qa)", done.stdout)
        task = self.run_script("flow_tasks.py", "new", "--title", "With the pack", "--dod", "Works")
        self.assertEqual(0, task.returncode, task.stderr)
        self.assertIn("[qa]", next((self.repo / ".nobrainer" / "tasks").glob("*.md")).read_text(encoding="utf-8"))
        other = self.new_repo("other")
        listed = json.loads(self.run_script("flow_packs.py", "list", cwd=other).stdout)
        self.assertEqual([], listed["packs"], "another project does not get the pack")
        self.assertFalse((self.repo / "packs.json").exists(), "the registration is the user's, not the repository's")

    def test_all_projects_and_an_update_replaces_the_older_path(self) -> None:
        self.assertEqual(0, self.run_script("flow_packs.py", "add", str(self.pack()), "--all-projects").returncode)
        moved = self.tmp / "new-version" / "example-qa-pack"
        shutil.copytree(self.pack(), moved)
        self.assertEqual(0, self.run_script("flow_packs.py", "add", str(moved), "--all-projects").returncode)
        listed = json.loads(self.run_script("flow_packs.py", "list", cwd=self.new_repo("other")).stdout)
        self.assertEqual([str(moved)], [pack["path"] for pack in listed["packs"]])
        self.assertEqual([], listed["problems"], "the older path is replaced, not claimed twice")

    def test_a_registered_pack_that_vanished_is_reported_until_it_is_removed(self) -> None:
        folder = self.pack()
        self.run_script("flow_packs.py", "add", str(folder))
        shutil.rmtree(folder)
        listed = self.run_script("flow_packs.py", "list")
        self.assertEqual(1, listed.returncode)
        self.assertIn("PACK_MISSING", listed.stdout)
        with self.assertRaises(flow_tasks.TaskError, msg="its checks must not drop out without a word"):
            flow_tasks.new(self.repo, "Broken", "P2", ["Works"], [])
        self.assertEqual(0, self.run_script("flow_packs.py", "remove", "example-qa-pack").returncode)
        self.assertEqual(0, self.run_script("flow_packs.py", "list").returncode)
        self.assertEqual(1, self.run_script("flow_packs.py", "remove", "example-qa-pack").returncode)

    def test_a_broken_pack_is_not_registered_and_check_names_the_problem(self) -> None:
        folder = self.pack(permissions=["merge"])
        for command in (("add", str(folder)), ("check", str(folder))):
            done = self.run_script("flow_packs.py", *command)
            self.assertEqual(1, done.returncode)
            self.assertIn("PACK_PERMISSION_IN_MANIFEST", done.stderr)
        self.assertEqual(0, self.run_script("flow_packs.py", "check", str(self.pack())).returncode)

    def test_a_linked_worktree_shares_the_registration(self) -> None:
        self.commit()
        self.run_script("flow_packs.py", "add", str(self.pack()))
        self.git("worktree", "add", "-q", "-b", "topic", str(self.tmp / "tree"))
        listed = json.loads(self.run_script("flow_packs.py", "list", cwd=self.tmp / "tree").stdout)
        self.assertEqual(["qa"], [pack["role"] for pack in listed["packs"]])


class FlowVersionTests(PackCase):
    def test_a_pack_for_a_newer_flow_says_which_one_before_it_complains_about_keys(self) -> None:
        with self.assertRaisesRegex(flow_packs.PackError, r"PACK_NEEDS_FLOW: .*99\.1\.0"):
            flow_packs.read_manifest(self.pack(requires_flow="99.1.0", a_key_of_the_future=True))
        with self.assertRaisesRegex(flow_packs.PackError, "unknown keys a_key_of_the_future"):
            flow_packs.read_manifest(self.pack(requires_flow="2.0.0", a_key_of_the_future=True))
        with self.assertRaisesRegex(flow_packs.PackError, "requires_flow"):
            flow_packs.read_manifest(self.pack(requires_flow="latest"))
        self.assertEqual("qa", flow_packs.read_manifest(self.pack(requires_flow="2.0.0"))["role"])


class RequiredCheckTests(PackCase):
    def test_a_required_check_nobody_ran_keeps_the_report_from_done(self) -> None:
        self.commit()
        flow_packs.add(self.repo, self.pack(checks=["quality", "journey"]))
        flow_evidence.record(self.repo, "tests", [sys.executable, "-c", "pass"])
        self.assertIn("- section qa: not run at this commit: quality, journey", flow_evidence.report(self.repo))
        self.assertNotIn("STATUS: done", flow_evidence.report(self.repo))
        for name in ("quality", "journey"):
            flow_evidence.record(self.repo, name, [sys.executable, "-c", "pass"], "qa")
        self.assertEqual([], flow_evidence.section(self.repo, "qa")["missing"])
        self.assertIn("STATUS: done", flow_evidence.report(self.repo))
        self.commit("next.py")
        self.assertIn("not run at this commit: quality, journey", flow_evidence.report(self.repo))

    def test_check_names_are_validated(self) -> None:
        for bad in ("quality", ["Has Space"], ["one", "one"], [1]):
            with self.subTest(bad=bad), self.assertRaisesRegex(flow_packs.PackError, "checks"):
                flow_packs.read_manifest(self.pack(checks=bad))


class ContinuousIntegrationTests(PackCase):
    def setUp(self) -> None:
        super().setUp()
        flow_packs.add(self.repo, self.pack())

    def entry(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        with mock.patch.dict(os.environ, env):
            return self.run_script("flow_entry.py", "--role", "qa", *args)

    def detach(self) -> None:
        self.git("switch", "-q", "--detach")
        self.git("branch", "-q", "-D", "main")

    def test_a_detached_pull_request_checkout_is_a_change(self) -> None:
        self.commit()
        self.detach()
        for env in ({"GITHUB_REF": "refs/pull/42/merge"}, {"GITHUB_EVENT_NAME": "pull_request"},
                    {"CI_PIPELINE_SOURCE": "merge_request_event"}, {"CI_MERGE_REQUEST_IID": "7"},
                    {"CI_COMMIT_BRANCH": "topic", "CI_DEFAULT_BRANCH": "main"}):
            with self.subTest(env=env):
                asked = self.entry(CI="true", **env)
                self.assertEqual(3, asked.returncode, asked.stdout)
                self.assertIn("--answer", asked.stdout, "a job answers in its own command")
        answered = self.entry("--answer", "verify-change", CI="true", GITHUB_REF="refs/pull/42/merge")
        self.assertIn("ENTRY: verify-change (answer)", answered.stdout)

    def test_an_answer_for_one_ci_branch_does_not_cover_another(self) -> None:
        self.commit()
        self.detach()
        env = {"CI": "true", "CI_DEFAULT_BRANCH": "main"}
        self.assertEqual(0, self.entry("--answer", "take-over", CI_COMMIT_BRANCH="one", **env).returncode)
        self.assertIn("take-over (answer)", self.entry(CI_COMMIT_BRANCH="one", **env).stdout)
        self.assertIn("verify-change (signals)", self.entry(CI_COMMIT_BRANCH="two", **env).stdout)

    def test_a_clean_or_scheduled_run_maintains_and_never_starts_from_zero(self) -> None:
        self.git("commit", "-q", "--allow-empty", "-m", "init")
        self.assertIn("ENTRY: maintain", self.entry(GITHUB_EVENT_NAME="schedule").stdout)
        self.commit()
        self.assertIn("ENTRY: maintain", self.entry(CI="true").stdout)
        self.assertIn("ENTRY: maintain", self.entry(CI="true", GITHUB_REF="refs/tags/v1").stdout)
        self.assertIn("ENTRY: take-over", self.entry().stdout, "outside CI nothing changed")

    def test_the_default_branch_named_by_the_event_beats_a_local_main(self) -> None:
        self.commit()
        self.git("switch", "-q", "-c", "trunk")
        self.commit("more.py")
        event = self.tmp / "event.json"
        event.write_text(json.dumps({"repository": {"default_branch": "trunk"}}), encoding="utf-8")
        env = {"CI": "true", "GITHUB_ACTIONS": "true", "GITHUB_EVENT_PATH": str(event), "GITHUB_EVENT_NAME": "push"}
        self.assertIn("ENTRY: maintain", self.entry(GITHUB_REF="refs/heads/trunk", **env).stdout)
        self.assertEqual(3, self.entry(GITHUB_REF="refs/heads/main", **env).returncode)
        event.write_text("not json", encoding="utf-8")
        self.assertIn(self.entry(GITHUB_REF="refs/heads/trunk", **env).returncode, (0, 3), "never a traceback")

    def test_deleting_the_last_code_file_and_hidden_untracked_code_count(self) -> None:
        self.git("config", "status.showUntrackedFiles", "no")
        (self.repo / "app.py").write_text("x\n", encoding="utf-8")
        self.assertIn("ENTRY: take-over", self.entry().stdout, "untracked code counts whatever the user's Git shows")
        self.commit()
        self.git("switch", "-q", "-c", "topic")
        self.git("rm", "-q", "app.py")
        self.git("commit", "-q", "-m", "remove the last file")
        self.assertEqual(3, self.entry().returncode, "removing the code is a change to verify, not a start from zero")

    def test_json_output_carries_the_mode_and_the_question(self) -> None:
        self.commit()
        taken = json.loads(self.entry("--json").stdout)
        self.assertEqual(("take-over", "signals", False), (taken["mode"], taken["source"], taken["ci"]))
        (self.repo / "app.py").write_text("changed\n", encoding="utf-8")
        asked = self.entry("--json")
        self.assertEqual(3, asked.returncode)
        self.assertEqual(list(flow_entry.QUESTION_OPTIONS), json.loads(asked.stdout)["question"])


if __name__ == "__main__":
    unittest.main()
