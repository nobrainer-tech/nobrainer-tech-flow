"""Bounded runner: rejected invocations and abnormal exits.

Split from tests/test_bounded_runner.py to keep each file short; the helpers live in its
BoundedRunnerCase.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.test_bounded_runner import ROOT, RUNNER, RUNNER_MODULE, BoundedRunnerCase


@unittest.skipUnless(os.name == "posix", "process-group behavior is POSIX-only")
class BoundedRunnerEdgeTests(BoundedRunnerCase):
    def test_invalid_limit_is_rejected_without_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result, receipt_path = self.invoke(
                Path(temporary),
                [sys.executable, "-c", "print('must not run')"],
                wall="0",
            )
            self.assertEqual(2, result.returncode)
            self.assertIn(b"greater than zero", result.stderr)
            self.assertFalse(receipt_path.exists())

    def test_existing_receipt_is_not_overwritten_and_command_does_not_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            receipt = directory / "receipt.json"
            marker = directory / "ran"
            receipt.write_text("keep\n", encoding="utf-8")
            result, returned_receipt = self.invoke(
                directory,
                [sys.executable, "-c", f"open({str(marker)!r},'w').write('bad')"],
            )
            self.assertEqual(receipt, returned_receipt)
            self.assertEqual(2, result.returncode)
            self.assertEqual("keep\n", receipt.read_text(encoding="utf-8"))
            self.assertFalse(marker.exists())

    def test_dangling_receipt_symlink_is_rejected_without_running_command(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            receipt = directory / "receipt.json"
            missing = directory / "missing-target.json"
            marker = directory / "ran"
            receipt.symlink_to(missing)
            result, returned_receipt = self.invoke(
                directory,
                [sys.executable, "-c", f"open({str(marker)!r},'w').write('bad')"],
            )
            self.assertEqual(receipt, returned_receipt)
            self.assertEqual(2, result.returncode)
            self.assertTrue(receipt.is_symlink())
            self.assertFalse(missing.exists())
            self.assertFalse(marker.exists())

    def test_broken_stdout_is_reported_after_child_cleanup_and_receipt_write(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            receipt = directory / "receipt.json"
            process = subprocess.Popen(
                [
                    sys.executable,
                    str(RUNNER),
                    "--wall-seconds",
                    "2",
                    "--max-output-bytes",
                    "4096",
                    "--cwd",
                    str(directory),
                    "--receipt",
                    str(receipt),
                    "--",
                    sys.executable,
                    "-c",
                    "print('captured')",
                ],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            assert process.stdout is not None
            process.stdout.close()
            _, stderr = process.communicate(timeout=3)
            saved = self.read_receipt(receipt)
            self.assertEqual(70, process.returncode, stderr)
            self.assertEqual("completed", saved["status"])
            self.assertTrue(
                str(saved["output_forwarding"]["stdout"]).startswith("failed_")
            )

    def test_keyboard_interrupt_during_capture_cleans_owned_process_group(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            child_pid_path = directory / "child.pid"
            receipt = directory / "receipt.json"
            child_code = "import time; time.sleep(30)"
            code = (
                "import pathlib,subprocess,sys,time; "
                f"p=subprocess.Popen([sys.executable,'-c',{child_code!r}]); "
                f"pathlib.Path({str(child_pid_path)!r}).write_text(str(p.pid)); "
                "time.sleep(30)"
            )
            runner = subprocess.Popen(
                [
                    sys.executable,
                    str(RUNNER),
                    "--wall-seconds",
                    "10",
                    "--max-output-bytes",
                    "4096",
                    "--cwd",
                    str(directory),
                    "--receipt",
                    str(receipt),
                    "--",
                    sys.executable,
                    "-c",
                    code,
                ],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                # A suite started as a background job inherits SIGINT as ignored, and
                # Python then never raises KeyboardInterrupt; restore the default (#238).
                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
            )
            child_pid = self.wait_for_published_pid(child_pid_path)
            runner.send_signal(signal.SIGINT)
            runner.communicate(timeout=3)
            self.assertNotEqual(0, runner.returncode)
            self.assertFalse(receipt.exists())
            self.assert_process_gone(child_pid)

    def test_selector_setup_exception_cleans_process_started_by_popen(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            args = argparse.Namespace(
                command=[sys.executable, "-c", "import time; time.sleep(30)"],
                cwd=directory,
                receipt=directory / "receipt.json",
                wall_seconds=10.0,
                max_output_bytes=4096,
                record_argv=False,
            )
            started: list[subprocess.Popen[bytes]] = []
            original_popen = RUNNER_MODULE.subprocess.Popen

            def record_popen(*popen_args: object, **popen_kwargs: object) -> object:
                process = original_popen(*popen_args, **popen_kwargs)
                started.append(process)
                return process

            with (
                mock.patch.object(
                    RUNNER_MODULE.subprocess, "Popen", side_effect=record_popen
                ),
                mock.patch.object(
                    RUNNER_MODULE.selectors,
                    "DefaultSelector",
                    side_effect=RuntimeError("selector setup failed"),
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "selector setup failed"):
                    RUNNER_MODULE.run_bounded(args)

            self.assertEqual(1, len(started))
            self.assertIsNotNone(started[0].poll())

if __name__ == "__main__":
    unittest.main()
