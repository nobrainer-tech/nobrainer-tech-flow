"""Task files in tracker mode `files`: create, register temporary paths, close and archive."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
TASKS = SCRIPTS / "flow_tasks.py"
sys.path.insert(0, str(SCRIPTS))

import flow_queue  # noqa: E402
import flow_tasks  # noqa: E402

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *IDENTITY, *args], check=True, capture_output=True,
                          text=True).stdout


class TaskCloseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "app.py").write_text("print(1)\n", encoding="utf-8")
        git(self.repo, "add", "app.py")
        git(self.repo, "commit", "-q", "-m", "init")
        self.scratch = self.root / "scratch"
        (self.scratch / "db").mkdir(parents=True)
        (self.scratch / "db" / "data.bin").write_text("x", encoding="utf-8")

    def run_tasks(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(TASKS), "--cwd", str(self.repo), *args], capture_output=True,
                              text=True, check=False)

    def test_new_task_is_a_queue_item_and_close_deletes_only_registered_paths(self) -> None:
        unregistered = self.root / "keep-me"
        unregistered.mkdir()
        task_id = flow_tasks.new(self.repo, "Add login", "P1", ["tests pass `$ true`"], [str(self.scratch)])
        folder = self.repo / ".nobrainer" / "tasks"
        items = flow_queue.from_files(folder)
        self.assertEqual([task_id], [item["id"] for item in items])
        self.assertTrue(items[0]["has_dod"])
        extra = self.repo / ".nobrainer" / "tmp" / "render"
        extra.mkdir(parents=True)
        flow_tasks.register(self.repo, task_id, [str(extra)])
        preview = self.run_tasks("close", task_id, "--dry-run")
        self.assertIn(f"WOULD_DELETE: {self.scratch}", preview.stdout)
        self.assertTrue(self.scratch.exists())
        done = self.run_tasks("close", task_id)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn(f"DELETED: {self.scratch}", done.stdout)
        self.assertFalse(self.scratch.exists())
        self.assertFalse(extra.exists())
        self.assertTrue(unregistered.exists())
        archived = folder / "archive" / f"{task_id}.md"
        self.assertIn("STATUS: DONE", archived.read_text(encoding="utf-8"))
        self.assertIn("CLOSED: ", archived.read_text(encoding="utf-8"))
        self.assertFalse((folder / f"{task_id}.md").exists())
        self.assertEqual([], flow_queue.from_files(folder))
        self.assertTrue((self.repo / "app.py").exists())
        self.assertEqual("", git(self.repo, "status", "--porcelain", "--untracked-files=no"))

    def test_protected_paths_cannot_be_registered(self) -> None:
        task_id = flow_tasks.new(self.repo, "Guarded", "P2", [], [])
        for path in (self.repo, self.repo.parent, Path.home(), self.repo / ".git", self.repo / ".nobrainer",
                     self.repo / "app.py", Path("/")):
            with self.subTest(path=path):
                with self.assertRaises(flow_tasks.TaskError):
                    flow_tasks.register(self.repo, task_id, [str(path)])
        refused = self.run_tasks("new", "--title", "Bad", "--temp", str(self.repo))
        self.assertEqual(2, refused.returncode)
        self.assertEqual(1, len(list((self.repo / ".nobrainer" / "tasks").glob("*.md"))))

    def test_close_keeps_a_path_that_became_unsafe_and_never_follows_links(self) -> None:
        task_id = flow_tasks.new(self.repo, "Links", "P2", [], [])
        target = self.root / "real-data"
        target.mkdir()
        (target / "keep.txt").write_text("keep", encoding="utf-8")
        link = self.root / "link-to-data"
        link.symlink_to(target)
        checkout = self.root / "work-copy"
        git(self.root, "init", "-q", str(checkout))
        flow_tasks.register(self.repo, task_id, [str(link), str(checkout), str(self.root / "never-made")])
        (checkout / "draft.txt").write_text("unsaved", encoding="utf-8")
        done = self.run_tasks("close", task_id)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertFalse(os.path.lexists(link))
        self.assertTrue((target / "keep.txt").exists())
        self.assertIn("KEEP: " + str(checkout), done.stdout)
        self.assertTrue((checkout / "draft.txt").exists())
        self.assertIn("ALREADY_GONE", done.stdout)

    def test_a_checkout_nested_in_a_registered_folder_keeps_the_folder(self) -> None:
        task_id = flow_tasks.new(self.repo, "Nested", "P2", [], [str(self.scratch)])
        nested = self.scratch / "deep" / "checkout"
        git(self.root, "init", "-q", str(nested))
        (nested / "draft.txt").write_text("unsaved", encoding="utf-8")
        done = self.run_tasks("close", task_id)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("KEEP: " + str(self.scratch), done.stdout)
        self.assertTrue((nested / "draft.txt").exists())

    def test_a_folder_above_that_was_redirected_is_not_followed(self) -> None:
        first, second = self.root / "a", self.root / "b"
        for folder in (first, second):
            (folder / "output").mkdir(parents=True)
            (folder / "output" / "file.txt").write_text(folder.name, encoding="utf-8")
        alias = self.root / "alias"
        alias.symlink_to(first)
        task_id = flow_tasks.new(self.repo, "Alias", "P2", [], [str(alias / "output")])
        alias.unlink()
        alias.symlink_to(second)
        done = self.run_tasks("close", task_id)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertTrue((second / "output" / "file.txt").exists())
        self.assertFalse((first / "output").exists())

    def test_a_folder_inside_another_checkout_keeps_its_tracked_files(self) -> None:
        external = self.root / "external"
        git(self.root, "init", "-q", str(external))
        (external / "output").mkdir()
        task_id = flow_tasks.new(self.repo, "External", "P2", [], [str(external / "output")])
        (external / "output" / "draft.txt").write_text("v1", encoding="utf-8")
        git(external, "add", "output/draft.txt")
        git(external, "commit", "-q", "-m", "draft")  # tracked after registration
        (external / "output" / "draft.txt").write_text("v2 unsaved", encoding="utf-8")
        done = self.run_tasks("close", task_id)
        self.assertIn("KEEP: " + str(external / "output"), done.stdout)
        self.assertTrue((external / "output" / "draft.txt").exists())

    def test_a_commit_on_a_detached_head_keeps_the_clone(self) -> None:
        origin = self.root / "origin.git"
        git(self.root, "init", "-q", "--bare", "-b", "main", str(origin))
        git(self.repo, "push", "-q", str(origin), "HEAD:refs/heads/main")
        clone = self.root / "clone"
        git(self.root, "clone", "-q", str(origin), str(clone))
        task_id = flow_tasks.new(self.repo, "Detached", "P2", [], [str(clone)])
        git(clone, "checkout", "-q", "--detach")
        git(clone, "commit", "-q", "--allow-empty", "-m", "only copy")
        done = self.run_tasks("close", task_id)
        self.assertIn("KEEP: " + str(clone), done.stdout)
        self.assertTrue(clone.exists())

    def test_a_git_directory_is_kept_whatever_its_name(self) -> None:
        task_id = flow_tasks.new(self.repo, "Git data", "P2", [], [str(self.scratch)])
        data = self.scratch / "git-data"  # made after registration
        git(self.root, "init", "-q", "--separate-git-dir", str(data), str(self.root / "work"))
        git(self.root / "work", "commit", "-q", "--allow-empty", "-m", "only copy")
        done = self.run_tasks("close", task_id)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("KEEP: " + str(self.scratch), done.stdout)
        self.assertTrue((data / "HEAD").exists())
        with self.assertRaises(flow_tasks.TaskError):  # inside another repository's Git data
            flow_tasks.new(self.repo, "Objects", "P2", [], [str(data / "objects")])
        common = Path(git(self.repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        with self.assertRaises(flow_tasks.TaskError):
            flow_tasks.new(self.repo, "Objects", "P2", [], [str(common / "objects")])

    def test_hidden_untracked_files_and_stashes_keep_the_checkout(self) -> None:
        hidden, stashed = self.root / "hidden", self.root / "stashed"
        for checkout in (hidden, stashed):
            git(self.root, "init", "-q", "-b", "main", str(checkout))
            (checkout / "a.txt").write_text("1", encoding="utf-8")
            git(checkout, "add", "a.txt")
            git(checkout, "commit", "-q", "-m", "one")
        task_id = flow_tasks.new(self.repo, "Hidden", "P2", [], [str(hidden), str(stashed)])
        git(hidden, "config", "status.showUntrackedFiles", "no")
        (hidden / "draft.txt").write_text("new", encoding="utf-8")
        (stashed / "a.txt").write_text("2", encoding="utf-8")
        git(stashed, "stash", "push", "-q")
        done = self.run_tasks("close", task_id)
        self.assertIn("KEEP: " + str(hidden), done.stdout)
        self.assertIn("KEEP: " + str(stashed), done.stdout)

    def test_a_taken_archive_slot_stops_close_before_anything_changes(self) -> None:
        folder = self.repo / ".nobrainer" / "tasks"
        for name in ("md", "temp.json"):
            task_id = flow_tasks.new(self.repo, f"Task {name}", "P2", [], [str(self.scratch)])
            (folder / "archive").mkdir(exist_ok=True)
            earlier = folder / "archive" / f"{task_id}.{name}"
            earlier.write_text("GOAL_ID: earlier\nNEXT_SAFE_ACTION: keep me\n", encoding="utf-8")
            watched = [earlier, folder / f"{task_id}.md", folder / f"{task_id}.temp.json"]
            before = [path.read_bytes() for path in watched]
            for extra in ((), ("--dry-run",)):
                done = self.run_tasks("close", task_id, *extra)
                self.assertEqual(2, done.returncode, done.stdout)
                self.assertIn("archive slot taken", done.stderr)
                self.assertEqual(before, [path.read_bytes() for path in watched])
                self.assertTrue((self.scratch / "db" / "data.bin").exists())
            earlier.unlink()
            self.assertEqual(0, self.run_tasks("close", task_id).returncode)
            (self.scratch / "db").mkdir(parents=True)
            (self.scratch / "db" / "data.bin").write_text("x", encoding="utf-8")

    def test_unknown_task_and_bad_ids_change_nothing(self) -> None:
        self.assertEqual(4, self.run_tasks("close", "missing").returncode)
        self.assertEqual(2, self.run_tasks("close", "../escape").returncode)


if __name__ == "__main__":
    unittest.main()
