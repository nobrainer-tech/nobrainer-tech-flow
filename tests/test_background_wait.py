"""wait_for.py and pr_review_state.py: waiting for an outside state without a model."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pr_review_state  # noqa: E402
import wait_for  # noqa: E402


def sequence_check(words: list[str]) -> tuple[list[str], Path]:
    """A check command that prints the next word from a file on each call; '!' fails."""
    folder = Path(tempfile.mkdtemp())
    queue = folder / "queue.txt"
    queue.write_text("\n".join(words), encoding="utf-8")
    script = folder / "check.py"
    script.write_text(
        "import sys\nfrom pathlib import Path\n"
        f"q = Path({str(queue)!r})\nlines = q.read_text(encoding='utf-8').splitlines()\n"
        "word = lines[0] if lines else 'WORKING'\n"
        "q.write_text('\\n'.join(lines[1:]), encoding='utf-8')\n"
        "sys.exit(1) if word == '!' else print(word)\n",
        encoding="utf-8",
    )
    return [sys.executable, str(script)], folder


class WaitForTests(unittest.TestCase):
    def run_wait(self, words: list[str], limit: float = 100.0) -> tuple[str, int]:
        command, folder = sequence_check(words)
        self.addCleanup(shutil.rmtree, folder, True)
        ticks = iter(range(0, 10_000))
        return wait_for.wait(1.0, limit, command, sleep=lambda _s: None, clock=lambda: float(next(ticks)))

    def test_new_state_ends_the_wait(self) -> None:
        self.assertEqual(("REVIEWED", 0), self.run_wait(["WORKING", "WORKING", "REVIEWED"]))

    def test_any_word_other_than_working_is_a_state_even_failure(self) -> None:
        self.assertEqual(("FAILURE", 0), self.run_wait(["FAILURE"]))

    def test_five_failed_checks_in_a_row_stop_with_exit_3(self) -> None:
        self.assertEqual(("CHECK_FAILED", 3), self.run_wait(["!"] * 5))

    def test_a_good_check_resets_the_failure_count(self) -> None:
        self.assertEqual(("DONE", 0), self.run_wait(["!", "!", "!", "!", "WORKING", "!", "DONE"]))

    def test_limit_stops_with_exit_124(self) -> None:
        self.assertEqual(("TIMEOUT", 124), self.run_wait(["WORKING"] * 50, limit=3))

    def test_a_slow_check_cannot_outlast_the_limit(self) -> None:
        slow = [sys.executable, "-c", "import time; time.sleep(5); print('DONE')"]
        started = time.monotonic()
        self.assertEqual(("TIMEOUT", 124), wait_for.wait(0.05, 0.5, slow))
        self.assertLess(time.monotonic() - started, 3.0)

    def test_command_line_prints_one_state_line(self) -> None:
        command, folder = sequence_check(["MERGED"])
        self.addCleanup(shutil.rmtree, folder, True)
        done = subprocess.run([sys.executable, str(SCRIPTS / "wait_for.py"), "1", "10", "--", *command],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode)
        self.assertEqual("STATE: MERGED", done.stdout.strip())

    def test_the_whole_state_line_is_kept(self) -> None:
        self.assertEqual(("REVIEWED codex head=abc1234 findings=no", 0),
                         self.run_wait(["WORKING", "REVIEWED codex head=abc1234 findings=no"]))

    def test_usage_errors_exit_2(self) -> None:
        for args in ([], ["1", "10", "check"], ["x", "10", "--", "check"], ["0", "10", "--", "check"]):
            with self.subTest(args=args):
                self.assertEqual(2, wait_for.main(args))


class PrReviewStateTests(unittest.TestCase):
    HEAD = "a" * 40

    def pr(self, reviews=(), comments=()) -> dict:
        return {"state": "OPEN", "headRefOid": self.HEAD,
                "reviews": {"nodes": list(reviews)},
                "comments": {"pageInfo": {"hasPreviousPage": False}, "nodes": list(comments)}}

    @staticmethod
    def codex_comment(sha: str, status: str, unresolved: bool = False) -> dict:
        state = ('{"code_review":{"commit_sha":"%s","status":"%s","has_unresolved_findings":%s}}'
                 % (sha, status, "true" if unresolved else "false"))
        return {"author": {"login": "chatgpt-codex-connector[bot]"},
                "body": f"<!-- codex-review-state:v1 {state} -->"}

    def test_copilot_review_counts_only_for_the_head_commit(self) -> None:
        old = {"author": {"login": "copilot-pull-request-reviewer[bot]"}, "commit": {"oid": "b" * 40},
               "comments": {"totalCount": 0}}
        self.assertIsNone(pr_review_state.copilot_state(self.pr([old]), self.HEAD))
        new = dict(old, commit={"oid": self.HEAD})
        self.assertIn("REVIEWED copilot", pr_review_state.copilot_state(self.pr([new]), self.HEAD))

    def test_repository_names_are_sent_as_strings(self) -> None:
        calls = []

        def fake_run(args, **_kwargs):
            calls.append(args)
            raise subprocess.SubprocessError("stop")

        original = pr_review_state.subprocess.run
        pr_review_state.subprocess.run = fake_run
        self.addCleanup(setattr, pr_review_state.subprocess, "run", original)
        with self.assertRaises(subprocess.SubprocessError):
            pr_review_state.fetch("owner/123", 7)
        args = calls[0]
        self.assertEqual("-f", args[args.index("name=123") - 1])
        self.assertEqual("-F", args[args.index("number=7") - 1])

    def test_codex_running_is_not_a_review(self) -> None:
        pr = self.pr(comments=[self.codex_comment(self.HEAD, "running")])
        self.assertIsNone(pr_review_state.codex_state(pr, self.HEAD, lambda _c: {}))

    def test_codex_completed_reports_findings(self) -> None:
        pr = self.pr(comments=[self.codex_comment(self.HEAD, "completed", unresolved=True)])
        self.assertEqual(f"REVIEWED codex head={self.HEAD[:7]} findings=yes",
                         pr_review_state.codex_state(pr, self.HEAD, lambda _c: {}))

    def test_codex_review_of_an_older_commit_does_not_count(self) -> None:
        pr = self.pr(comments=[self.codex_comment("c" * 40, "completed")])
        self.assertIsNone(pr_review_state.codex_state(pr, self.HEAD, lambda _c: {}))

    def test_a_stale_marker_does_not_hide_a_current_head_review(self) -> None:
        review = {"author": {"login": "chatgpt-codex-connector[bot]"}, "commit": {"oid": self.HEAD},
                  "comments": {"totalCount": 1}}
        pr = self.pr([review], [self.codex_comment("c" * 40, "completed")])
        self.assertIn("REVIEWED codex", pr_review_state.codex_state(pr, self.HEAD, lambda _c: {}))

    def test_codex_failure_is_its_own_state(self) -> None:
        pr = self.pr(comments=[self.codex_comment(self.HEAD, "failed")])
        self.assertTrue(pr_review_state.codex_state(pr, self.HEAD, lambda _c: {}).startswith("REVIEW_FAILED"))


if __name__ == "__main__":
    unittest.main()
