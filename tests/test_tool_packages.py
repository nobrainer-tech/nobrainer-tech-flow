"""Release checks: tool package versions match the release, and every claimed tool package ships."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_tool_packages  # noqa: E402

HAS_GIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", "HEAD"],
                         capture_output=True, check=False).returncode == 0


class VersionGateTests(unittest.TestCase):
    def test_every_source_matches_this_checkouts_version(self) -> None:
        version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
        status, detail = check_tool_packages.check_versions(version)
        self.assertEqual("PASS", status, detail)

    def test_a_different_release_version_fails_and_names_the_files(self) -> None:
        status, detail = check_tool_packages.check_versions("99.0.0")
        self.assertEqual("FAIL", status)
        self.assertIn(".codex-plugin/plugin.json has", detail)
        self.assertIn("skills/nobrainer-tech-flow/VERSION has", detail)

    def test_one_stale_manifest_fails(self) -> None:
        versions, errors = check_tool_packages.collect_versions()
        stale = dict(versions, **{".kimi-plugin/plugin.json": "0.0.1"})
        with mock.patch.object(check_tool_packages, "collect_versions", return_value=(stale, errors)):
            status, detail = check_tool_packages.check_versions(next(iter(versions.values())))
        self.assertEqual("FAIL", status)
        self.assertIn(".kimi-plugin/plugin.json has 0.0.1", detail)


@unittest.skipUnless(HAS_GIT, "needs Git metadata to list the tracked tree")
class PackageGateTests(unittest.TestCase):
    def test_every_claimed_tool_package_ships(self) -> None:
        status, detail = check_tool_packages.check_packages()
        self.assertEqual("PASS", status, detail)

    def test_the_files_list_fallback_agrees_without_npm(self) -> None:
        with mock.patch.object(check_tool_packages.shutil, "which", return_value=None):
            files, how = check_tool_packages.npm_files()
            status, detail = check_tool_packages.check_packages()
        self.assertEqual("package.json files", how)
        self.assertIn(".pi/extensions/nobrainer-tech-skills.js", files)
        self.assertEqual("PASS", status, detail)

    def test_a_missing_tool_file_fails_and_names_the_tool(self) -> None:
        files, how = check_tool_packages.npm_files()
        without = files - {".opencode/plugins/nobrainer-tech-skills.js"}
        with mock.patch.object(check_tool_packages, "npm_files", return_value=(without, how)):
            status, detail = check_tool_packages.check_packages()
        self.assertEqual("FAIL", status)
        self.assertIn("opencode: .opencode/plugins/nobrainer-tech-skills.js not in the npm build", detail)

    def test_every_skill_of_the_portfolio_ships_in_npm_and_the_zip(self) -> None:
        self.assertIn("nobrainer-build", check_tool_packages.portfolio())
        files, how = check_tool_packages.npm_files()
        without = files - {"skills/nobrainer-build/SKILL.md"}
        with mock.patch.object(check_tool_packages, "npm_files", return_value=(without, how)):
            status, detail = check_tool_packages.check_packages()
        self.assertEqual("FAIL", status)
        self.assertIn("skills/nobrainer-build/SKILL.md not in the npm build", detail)

    def test_the_npm_cli_and_every_script_it_starts_ship(self) -> None:
        self.assertIn("scripts/npm_install.py", check_tool_packages.npm_entry_files())
        files, how = check_tool_packages.npm_files()
        with mock.patch.object(check_tool_packages, "npm_files", return_value=(files - {"scripts/npm_install.py"}, how)):
            status, detail = check_tool_packages.check_packages()
        self.assertEqual("FAIL", status)
        self.assertIn("npm: scripts/npm_install.py not in the npm build", detail)

    def test_an_npm_that_fails_fails_the_gate(self) -> None:
        broken = subprocess.CompletedProcess(["npm"], 1, "", "npm error code E500\n")
        with mock.patch.object(check_tool_packages.shutil, "which", return_value="/usr/bin/npm"), \
                mock.patch.object(check_tool_packages.subprocess, "run", return_value=broken):
            status, detail = check_tool_packages.check_packages()
        self.assertEqual("FAIL", status)
        self.assertIn("npm pack --dry-run failed (exit 1): npm error code E500", detail)

    def test_every_adapter_has_a_package_entry(self) -> None:
        tools = {path.parent.name for path in (ROOT / "adapters").glob("*/manifest.json")}
        self.assertEqual(tools, set(check_tool_packages.TOOL_PACKAGES))


if __name__ == "__main__":
    unittest.main()
