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

    def test_companion_bytes_survive_a_crlf_checkout(self) -> None:
        # Windows CI checks out with core.autocrlf; the lock pins upstream bytes, so Git
        # must not convert line endings in companion files.
        lock = json.loads((ROOT / "scripts" / "companions.json").read_text(encoding="utf-8"))
        paths = [f"skills/{name}/{relative}" for name, entry in lock["companions"].items() for relative in entry["files"]]
        # Check in a scratch repo: the acceptance suite also runs from a copy without .git.
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / ".gitattributes").write_bytes((ROOT / ".gitattributes").read_bytes())
            subprocess.run(["git", "init", "-q"], cwd=directory, check=True)
            checked = subprocess.run(["git", "check-attr", "text", "--", *paths], cwd=directory,
                                     capture_output=True, text=True, check=True).stdout
        for path in paths:
            self.assertIn(f"{path}: text: unset", checked)

    def test_lock_paths_use_forward_slashes(self) -> None:
        # check() compares on-disk paths with lock keys; on Windows str(Path) used "\".
        self.assertEqual([], sync_companions.check(sync_companions.load_lock()))
        for entry in sync_companions.load_lock().values():
            self.assertTrue(all("\\" not in relative for relative in entry["files"]))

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

    def command(self, installer: str, home: Path) -> list[str]:
        if installer == "sh":
            return [SHELL, str(ROOT / "scripts" / "install.sh"), "--client", "claude"]
        if installer == "py":
            return [sys.executable, str(ROOT / "scripts" / "install.py"), "--client", "claude"]
        return [sys.executable, str(ROOT / "scripts" / "install_skills.py"), "--client", "claude",
                "--dest", str(home / ".claude" / "skills")]

    def call(self, command: list[str], home: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([*command, *extra], cwd=ROOT, env=env_for(home), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def test_a_users_own_can_do_is_skipped_kept_and_the_modules_install(self) -> None:
        for installer in ("sh", "py", "skills"):
            for kind in ("directory", "link to another checkout"):
                with self.subTest(installer=installer, kind=kind):
                    home = self.scratch / f"own-{installer}-{kind.split()[0]}"
                    skills = home / ".claude" / "skills"
                    skills.mkdir(parents=True)
                    mine = self.scratch / f"elsewhere-{installer}-{kind.split()[0]}" / "can-do"
                    mine.mkdir(parents=True)
                    (mine / "SKILL.md").write_text("my own can-do\n", encoding="utf-8")
                    own = skills / "can-do"
                    if kind == "directory":
                        shutil.copytree(mine, own)
                    else:
                        own.symlink_to(mine, target_is_directory=True)
                    before = (own.is_symlink(), os.readlink(own) if own.is_symlink() else None,
                              (own / "SKILL.md").read_bytes(), sorted(p.name for p in own.iterdir()))
                    command = self.command(installer, home)
                    skip = f"COMPANION_SKIPPED: can-do already exists at {own} and is not managed by Flow; kept as is"
                    preview = self.call(command, home)
                    self.assertEqual(0, preview.returncode, preview.stdout + preview.stderr)
                    self.assertIn(skip, preview.stdout)
                    self.assertNotIn("CONFLICT", preview.stdout + preview.stderr)
                    applied = self.call(command, home, "--apply")
                    self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)
                    self.assertIn(skip, applied.stdout)
                    modules = [p for p in skills.iterdir() if p.name.startswith("nobrainer-")]
                    self.assertEqual(18, len(modules))
                    self.assertTrue(all(p.is_symlink() for p in modules))
                    after = (own.is_symlink(), os.readlink(own) if own.is_symlink() else None,
                             (own / "SKILL.md").read_bytes(), sorted(p.name for p in own.iterdir()))
                    self.assertEqual(before, after)
                    if installer != "skills":
                        record = json.loads(next(home.glob(".nobrainer-flow-onboarding*.json")).read_text(encoding="utf-8"))
                        self.assertNotIn("can-do", record["created_skills"])
                        self.assertEqual(18, len(record["created_skills"]))
                        undone = self.call(command, home, "--undo", "--apply")
                        self.assertEqual(0, undone.returncode, undone.stdout + undone.stderr)
                        self.assertFalse(any(p.name.startswith("nobrainer-") for p in skills.iterdir()))
                        self.assertEqual(before[2], (own / "SKILL.md").read_bytes())

    def test_a_module_name_collision_still_stops_the_install(self) -> None:
        for installer in ("sh", "py", "skills"):
            with self.subTest(installer=installer):
                home = self.scratch / f"module-{installer}"
                own = home / ".claude" / "skills" / "nobrainer-build"
                own.mkdir(parents=True)
                (own / "SKILL.md").write_text("my own build\n", encoding="utf-8")
                command = self.command(installer, home)
                preview = self.call(command, home)
                self.assertIn("CONFLICT", preview.stdout + preview.stderr)
                applied = self.call(command, home, "--apply")
                self.assertNotEqual(0, applied.returncode, applied.stdout + applied.stderr)
                self.assertEqual("my own build\n", (own / "SKILL.md").read_text(encoding="utf-8"))
                self.assertFalse((home / ".claude" / "skills" / "can-do").exists())
                self.assertFalse((home / ".claude" / "skills" / "nobrainer-tech-flow").exists())

if __name__ == "__main__":
    unittest.main()
