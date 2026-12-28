"""A Definition of Done item with several commands: every one of them counts."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "nobrainer-tech-flow" / "scripts"))

import flow_dod  # noqa: E402


class SeveralCommandsTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "commit", "-q", "--allow-empty", "-m", "start"], check=True)

    def verdict(self, line: str) -> str:
        return flow_dod.check(self.repo, "issue-1", f"## DoD\n- [ ] {line}\n", True, 60)["verdict"]

    def test_a_failure_in_any_command_fails_the_item(self) -> None:
        self.assertEqual("PASS", self.verdict("both `$ exit 0` and `$ exit 0`"))
        self.assertEqual("FAIL", self.verdict("the second fails `$ exit 0` `$ exit 1`"))
        self.assertEqual("FAIL", self.verdict("the first fails `$ exit 1` `$ exit 0`"))

    def test_an_inline_dod_line_runs_every_command_too(self) -> None:
        result = flow_dod.check(self.repo, "issue-2", "DoD: green `$ exit 0` `$ exit 3`\n", True, 60)
        self.assertEqual(("FAIL", 3), (result["verdict"], result["items"][0]["exit"]))


if __name__ == "__main__":
    unittest.main()
