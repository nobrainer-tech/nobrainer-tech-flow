"""Adapter manifests and the release gates."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = ROOT / "adapters"
sys.path.insert(0, str(ROOT / "scripts"))

import check_release_gates  # noqa: E402

KEYS = {"tool", "evidence", "skills", "bootstrap", "hooks", "scheduler", "compaction", "background", "notes"}
LEVELS = ("SOURCE_VALIDATED", "REPOSITORY_CHECKED", "CLIENT_LOADED", "RUNTIME_VERIFIED_EXPLICIT",
          "RUNTIME_VERIFIED", "DISTRIBUTED")
REQUIRED_TOOLS = {"claude-code", "codex", "opencode", "pi", "generic"}


class AdapterManifestTests(unittest.TestCase):
    def manifests(self) -> dict[str, dict]:
        return {path.parent.name: json.loads(path.read_text(encoding="utf-8"))
                for path in ADAPTERS.glob("*/manifest.json")}

    def test_every_adapter_folder_has_a_complete_manifest(self) -> None:
        manifests = self.manifests()
        self.assertLessEqual(REQUIRED_TOOLS, set(manifests))
        folders = {path.name for path in ADAPTERS.iterdir() if path.is_dir()}
        self.assertEqual(folders, set(manifests))
        readme = (ADAPTERS / "README.md").read_text(encoding="utf-8")
        for tool, manifest in manifests.items():
            with self.subTest(tool=tool):
                self.assertEqual(KEYS, set(manifest))
                self.assertEqual(tool, manifest["tool"])
                self.assertIn(manifest["evidence"], LEVELS)
                self.assertIn(manifest["bootstrap"], ("hook", "plugin", "context-file", "none"))
                self.assertIsInstance(manifest["hooks"], list)
                self.assertIn(f"`{tool}/`", readme)

    def test_evidence_never_claims_more_than_compatibility_records(self) -> None:
        compatibility = (ROOT / "docs" / "COMPATIBILITY.md").read_text(encoding="utf-8")
        rows = {"claude-code": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "pi": "Pi",
                "cursor": "Cursor", "gemini": "Gemini CLI", "kimi": "Kimi Code", "copilot": "GitHub Copilot CLI",
                "dsh": "DeepSeek Harness"}
        for tool, label in rows.items():
            with self.subTest(tool=tool):
                row = next(line for line in compatibility.splitlines() if line.startswith(f"| {label} |"))
                recorded = [level for level in LEVELS if f"`{level}" in row]
                claimed = self.manifests()[tool]["evidence"]
                self.assertLessEqual(LEVELS.index(claimed), max(LEVELS.index(level) for level in recorded))

    def test_adapters_carry_no_private_paths_or_owner_window_values(self) -> None:
        for path in ADAPTERS.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                with self.subTest(path=path.relative_to(ROOT)):
                    private = "/" + "Users/|/" + "Volumes/"
                    self.assertNotRegex(text, private + r"|\b[26]00k\b|\b[26]00[ _,]?000\b")

    def test_claude_code_pages_cover_the_consolidated_topics(self) -> None:
        pages = {path.stem for path in (ADAPTERS / "claude-code").glob("*.md")}
        self.assertLessEqual({"README", "models-and-effort", "context-and-compaction", "workers-and-background",
                              "hooks", "instruction-files", "sources"}, pages)
        readme = (ADAPTERS / "claude-code" / "README.md").read_text(encoding="utf-8")
        for page in pages - {"README"}:
            self.assertIn(f"({page}.md)", readme)
        sources = (ADAPTERS / "claude-code" / "sources.md").read_text(encoding="utf-8")
        self.assertTrue(all(re.match(r"https://", url) for url in re.findall(r"\| (https?://\S+)", sources)))


HAS_GIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", "HEAD"],
                         capture_output=True, check=False).returncode == 0


class ReleaseGateTests(unittest.TestCase):
    def test_additions_only_allows_moves_and_flags_removals(self) -> None:
        old = "# Title\n\nRule one.\nRule two.\n"
        moved = "## Priority\nRule two.\n\n# Title\n\nRule one.\nNew rule.\n"
        self.assertEqual([], check_release_gates.removed_lines(old, moved))
        broken = "# Title\n\nRule one, reworded.\nRule two.\n"
        self.assertEqual(["Rule one."], check_release_gates.removed_lines(old, broken))

    def test_an_unreadable_baseline_fails_instead_of_passing(self) -> None:
        self.assertEqual("FAIL", check_release_gates.companion_additions("this-ref-does-not-exist")[0])
        self.assertEqual("FAIL", check_release_gates.companion_additions(None)[0])
        if HAS_GIT:  # an archive copy without .git has no HEAD to compare with
            self.assertEqual("PASS", check_release_gates.companion_additions("HEAD")[0])

    @unittest.skipUnless(HAS_GIT, "needs Git metadata: the additions gate compares with a commit")
    def test_gate_script_reports_each_gate(self) -> None:
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_release_gates.py"), "--skip-tests",
                               "--base-ref", "HEAD"], capture_output=True, text=True, cwd=ROOT)
        self.assertIn("GATE companion-lock: PASS", done.stdout)
        self.assertIn("GATE companion-additions: PASS", done.stdout)
        self.assertIn("GATE clean-client-behaviour: NOT_RUN", done.stdout)
        self.assertEqual(0, done.returncode, done.stdout)
        release = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_release_gates.py"), "--skip-tests",
                                  "--base-ref", "HEAD", "--release"], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(1, release.returncode)


if __name__ == "__main__":
    unittest.main()
