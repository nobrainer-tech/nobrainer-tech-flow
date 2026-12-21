"""The parallel test runner reports what the serial one would, and never a false success."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

GOOD = """
    import unittest

    class Plain(unittest.TestCase):
        def test_one(self):
            print("noise from a passing test")

        @unittest.skip("not here")
        def test_two(self):
            pass

    class Shared(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.seen = []

        def test_a(self):
            self.seen.append("a")

        def test_b(self):
            self.assertEqual(["a"], self.seen)
"""


class ParallelRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "scripts").mkdir()
        (self.root / "tests").mkdir()
        shutil.copy(ROOT / "scripts" / "run_tests.py", self.root / "scripts")

    def run_suite(self, *args: str, **modules: str) -> subprocess.CompletedProcess[str]:
        for name, source in modules.items():
            (self.root / "tests" / f"{name}.py").write_text(textwrap.dedent(source), encoding="utf-8")
        return subprocess.run([sys.executable, "scripts/run_tests.py", "--jobs", "2", *args], cwd=self.root,
                              text=True, encoding="utf-8", capture_output=True, check=False, timeout=120)

    def test_a_green_suite_passes_and_a_class_with_a_shared_setup_stays_together(self) -> None:
        result = self.run_suite(test_good=GOOD)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"Ran 4 of 4 tests in .* \(1 skipped\)\nOK\n$")
        self.assertNotIn("noise", result.stdout)

    def test_one_failing_test_fails_the_run_and_shows_its_output(self) -> None:
        bad = """
            import unittest

            class Bad(unittest.TestCase):
                def test_bad(self):
                    print("what the test printed")
                    self.fail("the reason")
        """
        result = self.run_suite(test_good=GOOD, test_bad=bad)
        self.assertEqual(1, result.returncode)
        for expected in ("the reason", "what the test printed", "Ran 5 of 5", "test_bad.Bad.test_bad"):
            self.assertIn(expected, result.stdout)

    def test_a_worker_that_dies_fails_the_run(self) -> None:
        dead = """
            import os, unittest

            class Dead(unittest.TestCase):
                def test_dead(self):
                    os._exit(0)
        """
        result = self.run_suite(test_good=GOOD, test_dead=dead)
        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn("a worker process died", result.stderr)

    def test_a_module_that_cannot_be_imported_or_an_empty_suite_fails_the_run(self) -> None:
        self.assertIn("no tests found", self.run_suite().stderr)
        result = self.run_suite(test_good=GOOD, test_broken="import a_module_that_does_not_exist\n")
        self.assertEqual(1, result.returncode)
        self.assertIn("a_module_that_does_not_exist", result.stdout + result.stderr)

    def test_a_class_setup_error_fails_the_run(self) -> None:
        broken = """
            import unittest

            class Broken(unittest.TestCase):
                @classmethod
                def setUpClass(cls):
                    raise RuntimeError("setup broke")

                def test_never_runs(self):
                    pass
        """
        result = self.run_suite(test_broken=broken)
        self.assertEqual(1, result.returncode)
        self.assertIn("setup broke", result.stdout)

    def test_a_module_with_its_own_setup_runs_it_once(self) -> None:
        module = """
            import pathlib, unittest

            def setUpModule():
                pathlib.Path("prepared").mkdir()  # a second setup fails here

            class First(unittest.TestCase):
                def test_first(self):
                    pass

            class Second(unittest.TestCase):
                def test_second(self):
                    pass
        """
        result = self.run_suite(test_module=module)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Ran 2 of 2", result.stdout)

    def test_a_skip_in_a_class_or_module_setup_is_a_skip_and_not_a_missing_test(self) -> None:
        skipping = """
            import unittest

            class Skipping(unittest.TestCase):
                @classmethod
                def setUpClass(cls):
                    raise unittest.SkipTest("not on this machine")

                def test_a(self):
                    pass

                def test_b(self):
                    pass
        """
        module = GOOD + """
    def setUpModule():
        raise unittest.SkipTest("not on this machine")
"""
        result = self.run_suite(test_skipping=skipping, test_module=module)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Ran 6 of 6", result.stdout)

    def test_the_parts_cover_every_test_once(self) -> None:
        counts = []
        for part in (1, 2):
            result = self.run_suite("--shard", f"{part}/2", test_good=GOOD)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            counts.append(int(result.stdout.split("Ran ")[1].split()[0]))
        self.assertEqual(4, sum(counts))
        for wrong in ("0/2", "3/2", "x"):
            self.assertEqual(2, self.run_suite("--shard", wrong).returncode)

    def test_chosen_names_run_alone(self) -> None:
        result = self.run_suite("tests.test_good.Plain", test_good=GOOD)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Ran 2 of 2", result.stdout)


if __name__ == "__main__":
    unittest.main()
