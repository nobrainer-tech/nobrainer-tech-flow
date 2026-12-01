"""Companion skills: pinned upstream copies that every install channel ships beside the modules.

Offline only. The network paths of scripts/sync_companions.py (--check-remote, --update)
are run by hand when the pin moves.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import install_skills, sync_companions, validate_skills
from tests.support import find_bash

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "scripts" / "companions.json").read_text(encoding="utf-8"))["companions"]
SHELL = find_bash() if os.name == "nt" else shutil.which("sh")


def load_guided():
    import importlib.util

    spec = importlib.util.spec_from_file_location("guided_for_companion_tests", ROOT / "scripts" / "recommend_flow_setup.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def env_for(home: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME")}
    env.update({"HOME": str(home), "USERPROFILE": str(home), "PYTHONDONTWRITEBYTECODE": "1"})
    return env


SKILL_DIRS = {"claude": ".claude/skills", "codex": ".agents/skills"}


class LockTest(unittest.TestCase):
    def test_lock_pins_can_do_by_commit_and_hash(self) -> None:
        self.assertEqual({"can-do"}, set(LOCK))
        entry = LOCK["can-do"]
        self.assertEqual("https://github.com/nobrainer-tech/can-do", entry["repository"])
        self.assertRegex(entry["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual({"SKILL.md", "references/sources.md"}, set(entry["files"]))
        for relative, digest in entry["files"].items():
            data = (ROOT / "skills" / "can-do" / relative).read_bytes()
            self.assertEqual(digest, hashlib.sha256(data).hexdigest(), relative)
        self.assertEqual([], sync_companions.check(LOCK))

    def test_check_reports_an_edited_companion(self) -> None:
        edited = json.loads(json.dumps(LOCK))
        edited["can-do"]["files"]["SKILL.md"] = "0" * 64
        self.assertEqual(["skills/can-do/SKILL.md: differs from the lock"], sync_companions.check(edited))

    def test_every_list_of_companions_equals_the_lock(self) -> None:
        self.assertEqual(set(LOCK), set(install_skills.COMPANION_SKILLS))
        self.assertEqual(set(LOCK), validate_skills.COMPANIONS)
        guided = load_guided()
        self.assertEqual(set(LOCK), set(guided.COMPANIONS))
        self.assertEqual(set(LOCK), {guided.BY_ID[i].skill for i in guided.REQUIRED_IDS if i not in ("01", "02")})
        script = (ROOT / "scripts" / "install.sh").read_text(encoding="utf-8")
        listed = re.search(r"^COMPANIONS='([^']*)'", script, re.MULTILINE).group(1).split()
        self.assertEqual(sorted(LOCK), sorted(listed))

    def test_modules_stay_eighteen_and_companions_are_not_modules(self) -> None:
        self.assertEqual(18, len(install_skills.CURATED_SKILLS))
        self.assertFalse(set(LOCK) & install_skills.CURATED_SKILLS)
        self.assertFalse(set(LOCK) & set(validate_skills.SUITE))
        self.assertTrue(all(name.startswith("nobrainer-") for name in install_skills.CURATED_SKILLS))


@unittest.skipUnless(SHELL, "needs a POSIX shell")
class FreshInstallTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory(prefix="flow-companion-")
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name).resolve()

    def installed(self, home: Path, client: str) -> Path:
        return home / SKILL_DIRS[client] / "can-do"

    def assert_exact(self, target: Path) -> None:
        for relative in LOCK["can-do"]["files"]:
            self.assertEqual((ROOT / "skills" / "can-do" / relative).read_bytes(), (target / relative).read_bytes())

    def test_git_installers_install_the_companion_and_undo_removes_it(self) -> None:
        for installer in ("sh", "py"):
            for client in ("claude", "codex"):
                with self.subTest(installer=installer, client=client):
                    home = self.scratch / f"{installer}-{client}"
                    home.mkdir()
                    command = ([SHELL, str(ROOT / "scripts" / "install.sh")] if installer == "sh"
                               else [sys.executable, str(ROOT / "scripts" / "install.py")])
                    run = lambda *extra: subprocess.run([*command, "--client", client, *extra], cwd=ROOT, env=env_for(home),
                                                        capture_output=True, text=True, stdin=subprocess.DEVNULL)
                    applied = run("--apply")
                    self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)
                    self.assert_exact(self.installed(home, client))
                    self.assertEqual(19, len(list((home / SKILL_DIRS[client]).glob("*/SKILL.md"))))
                    record = next(home.glob(".nobrainer-flow-onboarding*.json"))
                    self.assertIn("can-do", json.loads(record.read_text(encoding="utf-8"))["created_skills"])
                    undone = run("--undo", "--apply")
                    self.assertEqual(0, undone.returncode, undone.stdout + undone.stderr)
                    self.assertFalse(self.installed(home, client).exists())

    def test_an_existing_foreign_can_do_is_a_conflict_and_is_kept(self) -> None:
        for installer in ("sh", "py", "skills"):
            with self.subTest(installer=installer):
                home = self.scratch / f"foreign-{installer}"
                own = home / ".claude" / "skills" / "can-do"
                own.mkdir(parents=True)
                (own / "SKILL.md").write_text("my own can-do\n", encoding="utf-8")
                if installer == "sh":
                    command = [SHELL, str(ROOT / "scripts" / "install.sh"), "--client", "claude"]
                elif installer == "py":
                    command = [sys.executable, str(ROOT / "scripts" / "install.py"), "--client", "claude"]
                else:
                    command = [sys.executable, str(ROOT / "scripts" / "install_skills.py"), "--client", "claude",
                               "--dest", str(home / ".claude" / "skills")]
                preview = subprocess.run(command, cwd=ROOT, env=env_for(home), capture_output=True, text=True,
                                         stdin=subprocess.DEVNULL)
                self.assertIn("can-do", preview.stdout + preview.stderr)
                self.assertIn("CONFLICT", preview.stdout + preview.stderr)
                applied = subprocess.run([*command, "--apply"], cwd=ROOT, env=env_for(home), capture_output=True,
                                         text=True, stdin=subprocess.DEVNULL)
                self.assertNotEqual(0, applied.returncode, applied.stdout + applied.stderr)
                self.assertEqual("my own can-do\n", (own / "SKILL.md").read_text(encoding="utf-8"))
                self.assertFalse((home / ".claude" / "skills" / "nobrainer-tech-flow").exists())


if __name__ == "__main__":
    unittest.main()
