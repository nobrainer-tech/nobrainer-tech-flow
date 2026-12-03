"""Review findings outside the safety gates: each case failed before its fix."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "scripts"))

import autopilot_github  # noqa: E402
import check_release_gates  # noqa: E402
import flow_config  # noqa: E402
import flow_dod  # noqa: E402
import flow_lock  # noqa: E402
import flow_queue  # noqa: E402
import flow_worktrees  # noqa: E402
import sync_companions  # noqa: E402

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *IDENTITY, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


class Repo(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        origin = base / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / ".gitignore").write_text("notes.txt\nnode_modules/\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "remote", "add", "origin", str(origin))
        git(self.repo, "push", "-q", "-u", "origin", "main")
        idle = mock.patch.object(flow_worktrees, "active_writer", return_value=None)
        idle.start()
        self.addCleanup(idle.stop)

    def merged_task(self, name: str) -> Path:
        path = self.repo / ".claude" / "worktrees" / name
        git(self.repo, "worktree", "add", "-q", "-b", name, str(path))
        git(path, "commit", "-q", "--allow-empty", "-m", name)
        git(self.repo, "merge", "-q", "--no-ff", name, "-m", f"merge {name}")
        git(self.repo, "push", "-q", "origin", "main")
        return path


class WorktreePruneTests(Repo):
    def test_ignored_user_files_keep_the_worktree_but_caches_do_not(self) -> None:  # finding 2
        notes = self.merged_task("notes")
        (notes / "notes.txt").write_text("my only copy\n", encoding="utf-8")
        cache = self.merged_task("cache")
        (cache / "node_modules").mkdir()
        (cache / "node_modules" / "x.js").write_text("x\n", encoding="utf-8")
        result = {Path(e["path"]).name: e for e in flow_worktrees.prune(self.repo, "main", True, False)}
        self.assertEqual("REPORT", result["notes"]["action"])
        self.assertIn("notes.txt", result["notes"]["reason"])
        self.assertTrue((notes / "notes.txt").exists())
        self.assertEqual("REMOVED", result["cache"]["action"])

    def test_a_pr_merged_into_another_base_does_not_count(self) -> None:  # finding 10
        head = git(self.repo, "rev-parse", "HEAD")
        other = [{"headRefOid": "abc", "baseRefName": "integration", "mergeCommit": {"oid": head}}]
        off_main = [{"headRefOid": "abc", "baseRefName": "main", "mergeCommit": {"oid": "0" * 40}}]
        good = [{"headRefOid": "abc", "baseRefName": "main", "mergeCommit": {"oid": head}}]
        for prs, expected in ((other, None), (off_main, None), (good, "abc")):
            reply = subprocess.CompletedProcess([], 0, json.dumps(prs), "")
            real = subprocess.run
            with mock.patch.object(flow_worktrees.subprocess, "run",
                                   side_effect=lambda argv, **kw: reply if argv[0] == "gh" else real(argv, **kw)):
                self.assertEqual(expected, flow_worktrees.merged_pr_head(self.repo, "task", "main"))


class QueueTests(Repo):
    def test_an_old_lock_file_cannot_be_taken_while_it_is_held(self) -> None:  # finding 12
        folder = Path(self.tmp.name) / "queue"
        with flow_queue.queue_lock(folder):
            os.utime(folder / "lock", (0, 0))  # looks a day old
            with self.assertRaises(flow_lock.LockTimeout):
                with flow_queue.queue_lock(folder, wait=0.3):
                    pass
        with flow_queue.queue_lock(folder, wait=0.3):
            self.assertTrue((folder / "lock").exists())

    def test_the_lock_is_exclusive_between_threads(self) -> None:
        folder = Path(self.tmp.name) / "queue"
        inside, overlap = [], []

        def take():
            with flow_queue.queue_lock(folder):
                if inside:
                    overlap.append(True)
                inside.append(1)
                time.sleep(0.05)
                inside.pop()

        threads = [threading.Thread(target=take) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([], overlap)

    def test_priority_labels_with_a_space_after_the_colon(self) -> None:  # finding 21
        self.assertEqual(1, flow_queue.priority(["priority: high"]))
        self.assertEqual(3, flow_queue.priority(["Priority:low"]))
        self.assertEqual(0, flow_queue.priority(["priority / critical"]))


    def test_a_task_awaiting_review_or_decision_is_not_available(self) -> None:
        folder = self.repo / "tasks"
        folder.mkdir()
        (folder / "q.md").write_text("# Task\n## DoD\n- [ ] ok `$ true`\n", encoding="utf-8")
        item = {"source": "files", "next": "q"}
        for state in ("NEEDS_DECISION", "NEEDS_REVIEW"):
            autopilot_github.mark(self.repo, folder, item, state, False)
            self.assertIsNone(flow_queue.pick(flow_queue.from_files(folder), {}, 0)[0])


class DodFingerprintTests(Repo):
    def test_an_edited_dod_does_not_keep_an_old_pass(self) -> None:  # finding 13
        before = "## DoD\n- [ ] ok `$ true`\n"
        after = "## DoD\n- [ ] ok `$ true`\n- [ ] also this `$ false`\n"
        self.assertEqual("PASS", flow_dod.check(self.repo, "file-t", before, True, 60)["verdict"])
        self.assertEqual("PASS", flow_dod.status(self.repo, "file-t", before))
        self.assertEqual("CHANGED_DOD", flow_dod.status(self.repo, "file-t", after))


    def test_status_fails_when_the_passed_dod_source_cannot_be_read(self) -> None:
        dod = "## DoD\n- [ ] ok `$ true`\n"
        cwd = ["--cwd", str(self.repo)]
        self.assertEqual("PASS", flow_dod.check(self.repo, "file-t", dod, True, 60)["verdict"])
        self.assertEqual(2, flow_dod.main([*cwd, "status", "--file", str(self.repo / "t.md")]))
        self.assertEqual("PASS", flow_dod.check(self.repo, "issue-1", dod, True, 60)["verdict"])
        with mock.patch.object(flow_dod, "issue_source", side_effect=RuntimeError("tracker unavailable")):
            self.assertEqual(2, flow_dod.main([*cwd, "status", "--issue", "1"]))


class ConfigBytesTests(unittest.TestCase):
    def test_a_crlf_v1_file_is_backed_up_byte_for_byte(self) -> None:  # finding 22
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flow.json"
            raw = (b'{\r\n  "schema_version": 1,\r\n  "provider": "core",\r\n  "mode": "off",\r\n'
                   b'  "model": null,\r\n  "timeout_seconds": 30,\r\n  "max_calls_per_run": 0\r\n}\r\n')
            path.write_bytes(raw)
            self.assertEqual("MIGRATED", flow_config.migrate_file(path))
            self.assertEqual(raw, (Path(folder) / "flow.json.v1").read_bytes())


class ReleaseGateTests(unittest.TestCase):
    def test_a_new_companion_needs_a_baseline_and_is_compared_with_it(self) -> None:  # finding 11
        lock = sync_companions.load_lock()
        files = {f"{name}/{rel}": (ROOT / "skills" / name / rel).read_text(encoding="utf-8")
                 for name, entry in lock.items() for rel in entry["files"]}
        with mock.patch.object(check_release_gates, "git_show", return_value=None), \
                mock.patch.object(check_release_gates, "ref_exists", return_value=True):  # also without .git
            self.assertEqual("NOT_RUN", check_release_gates.companion_additions("HEAD")[0])
            same = {rel: files[f"can-do/{rel}"] for rel in lock["can-do"]["files"]}
            with mock.patch.object(check_release_gates, "upstream_files", return_value=same):
                self.assertEqual("PASS", check_release_gates.companion_additions("HEAD", {"can-do": "x"})[0])
            removed = dict(same, **{"SKILL.md": same["SKILL.md"] + "A line that the new copy lost.\n"})
            with mock.patch.object(check_release_gates, "upstream_files", return_value=removed):
                status, detail = check_release_gates.companion_additions("HEAD", {"can-do": "x"})
            self.assertEqual("FAIL", status)
            self.assertIn("A line that the new copy lost.", detail)

    def test_the_behaviour_record_needs_the_verdict_line_itself(self) -> None:  # finding 20
        with tempfile.TemporaryDirectory() as folder:
            record = Path(folder) / "record.md"
            record.write_text("Result: CLEAN_CLIENT_BEHAVIOUR: PASS was not achieved.\n", encoding="utf-8")
            self.assertEqual("FAIL", check_release_gates.behaviour(record)[0])
            record.write_text("Client 2.1.334\nCLEAN_CLIENT_BEHAVIOUR: PASS\n", encoding="utf-8")
            self.assertEqual("PASS", check_release_gates.behaviour(record)[0])


class CompanionUpdateTests(unittest.TestCase):
    def test_an_upstream_without_a_locked_file_changes_nothing(self) -> None:  # finding 15
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            upstream = base / "upstream"
            upstream.mkdir()
            git(upstream, "init", "-q", "-b", "main")
            (upstream / "SKILL.md").write_text("new\n", encoding="utf-8")
            git(upstream, "add", "SKILL.md")
            git(upstream, "commit", "-q", "-m", "only one file")
            skills = base / "skills"
            installed = skills / "can-do"
            (installed / "references").mkdir(parents=True)
            (installed / "SKILL.md").write_text("old\n", encoding="utf-8")
            (installed / "references" / "sources.md").write_text("old sources\n", encoding="utf-8")
            lock = {"can-do": {"repository": str(upstream), "commit": "old",
                               "files": {"SKILL.md": "x", "references/sources.md": "y"}}}
            with mock.patch.object(sync_companions, "SKILLS", skills):
                with self.assertRaises(RuntimeError):
                    sync_companions.update(lock, "main")
            self.assertEqual("old\n", (installed / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual("old sources\n", (installed / "references" / "sources.md").read_text(encoding="utf-8"))
            self.assertEqual("old", lock["can-do"]["commit"])


class EvalRunnerTests(unittest.TestCase):
    def load(self):
        path = ROOT / "docs" / "evals" / "artifacts" / "lost-reply" / "run.py"
        spec = importlib.util.spec_from_file_location("lost_reply_run", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_an_existing_work_dir_is_refused_and_kept(self) -> None:  # finding 8
        run = self.load()
        with tempfile.TemporaryDirectory() as folder:
            keep = Path(folder) / "skills-base" / "keep.txt"
            keep.parent.mkdir()
            keep.write_text("earlier results\n", encoding="utf-8")
            with mock.patch.object(sys, "argv", ["run.py", folder, str(ROOT)]):
                self.assertEqual(2, run.main())
            self.assertTrue(keep.exists())

    @unittest.skipUnless((ROOT / ".git").exists(), "needs Git metadata for git archive")
    def test_runs_without_a_result_make_the_runner_fail(self) -> None:  # finding 18
        run = self.load()
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "work"
            with mock.patch.object(run, "run_one", side_effect=FileNotFoundError("claude")), \
                    mock.patch.object(sys, "argv", ["run.py", str(work), str(ROOT), "--models", "haiku",
                                                    "--reps", "1", "--only", "timeout-plain-haiku-1"]):
                self.assertEqual(1, run.main())


if __name__ == "__main__":
    unittest.main()
