"""`decision_config.py show --strict` lets a doctor or CI notice a broken file (#223)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/nobrainer-tech-flow/scripts/decision_config.py"
MARKER = "do-not-echo-this-value"
VALID_CORE = {"schema_version": 1, "provider": "core", "mode": "off", "model": None,
              "timeout_seconds": 10, "max_calls_per_run": 0}


class StrictShowTests(unittest.TestCase):
    def show(self, path, *extra):
        return subprocess.run([sys.executable, str(SCRIPT), "--config", str(path), "show", *extra],
                              capture_output=True, text=True, timeout=60)

    def check(self, write, code, status):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "flow.json"
            write(path)
            before = path.read_bytes() if path.is_file() else None
            strict, plain = self.show(path, "--strict"), self.show(path)
            self.assertEqual(strict.returncode, code, strict.stdout + strict.stderr)
            self.assertEqual(json.loads(strict.stdout)["status"], status)
            self.assertNotIn(MARKER, strict.stdout + strict.stderr)
            self.assertEqual(plain.returncode, 0)  # default show keeps its exit code
            self.assertEqual(plain.stdout, strict.stdout)
            if before is not None:
                self.assertEqual(path.read_bytes(), before)

    def test_a_missing_file_is_the_default_and_passes(self):
        self.check(lambda path: None, 0, "DEFAULT_CORE")

    def test_a_valid_core_file_passes(self):
        self.check(lambda path: path.write_text(json.dumps(VALID_CORE)), 0, "CONFIGURED")

    def test_broken_json_fails_without_echoing_or_changing_the_file(self):
        self.check(lambda path: path.write_text('{"provider": "' + MARKER), 2,
                   "INVALID_CONFIG_CORE_FALLBACK")

    def test_a_schema_error_fails(self):
        self.check(lambda path: path.write_text(json.dumps({**VALID_CORE, "provider": MARKER})), 2,
                   "INVALID_CONFIG_CORE_FALLBACK")

    def test_an_unreadable_file_fails(self):
        self.check(lambda path: path.mkdir(), 2, "INVALID_CONFIG_CORE_FALLBACK")


if __name__ == "__main__":
    unittest.main()
