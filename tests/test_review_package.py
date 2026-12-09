"""review_package.py covers the whole task range and never hides what it leaves out (#222)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/nobrainer-tech-flow/scripts/review_package.py"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class ReviewPackageTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.repo)])
        self.git("init", "-q", "-b", "main")
        self.commit("app.py", "print('base')\n", "base")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], env=ENV, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, name, text, message):
        path = self.repo / name
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", message)

    def package(self, base="main", head="HEAD", *extra):
        return subprocess.run([sys.executable, str(SCRIPT), "--cwd", str(self.repo), "--base", base,
                               "--head", head, *extra], env=ENV, capture_output=True, text=True,
                              timeout=60)

    def task_branch(self):
        self.git("checkout", "-q", "-b", "task")

    def test_one_commit(self):
        self.task_branch()
        self.commit("app.py", "print('one')\n", "one change")
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("COMMITS: 1", result.stdout)
        self.assertIn("+print('one')", result.stdout)
        self.assertIn("WARNINGS: none", result.stdout)

    def test_several_commits_give_the_net_diff_of_the_whole_task_not_head_1(self):
        self.task_branch()
        self.commit("first.py", "A = 1\n", "first part")
        self.commit("second.py", "B = 2\n", "second part")
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("COMMITS: 2", result.stdout)
        for text in ("first part", "second part", "+A = 1", "+B = 2", "first.py", "second.py"):
            self.assertIn(text, result.stdout)

    def test_an_empty_range_is_blocked(self):
        self.task_branch()
        result = self.package()
        self.assertEqual(result.returncode, 2)
        self.assertIn("PACKAGE_BLOCKED: empty range", result.stderr)

    def test_a_head_from_another_branch_is_blocked(self):
        self.task_branch()
        self.commit("task.py", "T = 1\n", "task work")
        self.git("checkout", "-q", "main")
        self.commit("other.py", "O = 1\n", "unrelated work on main")
        result = self.package(base="main", head="task")
        self.assertEqual(result.returncode, 2)
        self.assertIn("is not an ancestor", result.stderr)
        self.assertIn("unknown ref", self.package(base="no-such-ref").stderr)
        dash = subprocess.run([sys.executable, str(SCRIPT), "--cwd", str(self.repo), "--base=--output=x"],
                              env=ENV, capture_output=True, text=True, timeout=60)
        self.assertEqual((dash.returncode, dash.stderr.strip()), (2, "PACKAGE_BLOCKED: unknown ref: --output=x"))

    def test_uncommitted_changes_are_named_not_packaged(self):
        self.task_branch()
        self.commit("app.py", "print('committed')\n", "committed change")
        (self.repo / "app.py").write_text("print('not committed')\n")
        (self.repo / "loose.txt").write_text("x\n")
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DIRTY: 2 uncommitted path(s) are not in this package", result.stdout)
        self.assertNotIn("not committed", result.stdout)

    def test_fixes_after_a_review_need_a_new_package_for_the_new_head(self):
        self.task_branch()
        self.commit("app.py", "print('v1')\n", "first version")
        reviewed = self.git("rev-parse", "HEAD")
        first = self.package()
        self.commit("app.py", "print('v2')\n", "fix after review")
        second = self.package()
        old = self.package(head=reviewed)
        self.assertIn(f"HEAD: {reviewed}", first.stdout)
        self.assertNotIn(f"HEAD: {reviewed}", second.stdout)
        self.assertIn("+print('v2')", second.stdout)
        self.assertIn("fix after review", second.stdout)
        # The old head's package does not change; only the ref label in parentheses differs.
        label = f" ({reviewed})"
        self.assertEqual(first.stdout.replace(" (HEAD)", label, 1), old.stdout)
        self.assertIn("a new HEAD needs a new package", second.stdout)

    def test_binary_files_and_a_cut_diff_are_named(self):
        self.task_branch()
        self.commit("logo.bin", b"\x00\x01\x02binary", "add a binary")
        self.commit("big.py", "X = 1\n" * 500, "a long file")
        result = self.package("main", "HEAD", "--max-diff-bytes", "300")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("BINARY: 1 binary file(s) shown without content: logo.bin", result.stdout)
        self.assertIn("TRUNCATED: the diff shows 300 of", result.stdout)

    def test_a_subdirectory_with_relative_diffs_still_gets_the_whole_range(self):
        self.task_branch()
        (self.repo / "subdir").mkdir()
        self.commit("subdir/in.py", "IN = 1\n", "inside")
        self.commit("outside.py", "OUT = 1\n", "outside")
        self.git("config", "diff.relative", "true")
        result = self.package("main", "HEAD", "--cwd", str(self.repo / "subdir"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("+OUT = 1", result.stdout)
        self.assertIn("outside.py", result.stdout)

    def test_a_textconv_driver_neither_runs_nor_replaces_the_committed_text(self):
        self.task_branch()
        marker = self.repo / "textconv-ran"
        self.git("config", "diff.redact.textconv", f"touch {marker}; echo REDACTED #")
        self.commit(".gitattributes", "*.py diff=redact\n", "attributes")
        self.commit("app.py", "SECRET_LOGIC = 1\n", "change")
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("+SECRET_LOGIC = 1", result.stdout)
        self.assertNotIn("REDACTED", result.stdout)
        self.assertFalse(marker.exists())

    def test_a_submodule_pointer_change_is_shown_even_when_config_ignores_submodules(self):
        self.task_branch()
        old, new = "1" * 40, "2" * 40
        for sha, message in ((old, "add gitlink"), (new, "bump gitlink")):
            self.git("update-index", "--add", "--cacheinfo", f"160000,{sha},vendor/lib")
            self.git("commit", "-q", "-m", message)
        self.git("config", "diff.ignoreSubmodules", "all")
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("vendor/lib", result.stdout)
        self.assertIn(f"+Subproject commit {new}", result.stdout)

    def test_untracked_files_count_as_dirty_even_when_status_hides_them(self):
        self.task_branch()
        self.commit("app.py", "print('x')\n", "change")
        self.git("config", "status.showUntrackedFiles", "no")
        (self.repo / "loose.txt").write_text("x\n")
        self.assertIn("DIRTY: 1 uncommitted path(s)", self.package().stdout)

    def test_it_writes_nothing(self):
        self.task_branch()
        self.commit("app.py", "print('x')\n", "change")
        before = self.git("status", "--porcelain", "--ignored"), self.git("rev-parse", "HEAD")
        self.package()
        self.assertEqual((self.git("status", "--porcelain", "--ignored"), self.git("rev-parse", "HEAD")),
                         before)


if __name__ == "__main__":
    unittest.main()
