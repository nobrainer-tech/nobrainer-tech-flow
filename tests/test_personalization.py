from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install_personalization.py"
START = "<!-- NOBRAINER-TECH-FLOW:START -->"
END = "<!-- NOBRAINER-TECH-FLOW:END -->"


CONFIG_VARIABLES = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME")

SPEC = importlib.util.spec_from_file_location("personalization_under_test", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class PersonalizationInstallerTests(unittest.TestCase):
    def run_installer(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )

    def run_installer_in(
        self, home: Path, variables: dict[str, str], *args: str
    ) -> subprocess.CompletedProcess[str]:
        """Run with a private home and only the config variables the test names."""

        environment = {
            key: value for key, value in os.environ.items() if key not in CONFIG_VARIABLES
        }
        environment.update({"HOME": str(home), "USERPROFILE": str(home), **variables})
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
            env=environment,
        )

    def test_known_client_paths_are_global_and_client_specific(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            expectations = {
                "codex": home / ".codex" / "AGENTS.md",
                "claude": home / ".claude" / "CLAUDE.md",
                "opencode": home / ".config" / "opencode" / "AGENTS.md",
                "copilot": home / ".copilot" / "copilot-instructions.md",
            }
            for client, target in expectations.items():
                with self.subTest(client=client):
                    result = self.run_installer("--client", client, "--home", raw)
                    self.assertEqual(0, result.returncode, result.stderr)
                    self.assertIn(f"TARGET: {target}", result.stdout)
                    self.assertIn("DRY_RUN", result.stdout)
                    self.assertFalse(target.exists())

    def test_dry_run_is_default_and_apply_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            target = home / ".codex" / "AGENTS.md"
            preview = self.run_installer("--client", "codex", "--home", raw)
            self.assertEqual(0, preview.returncode, preview.stderr)
            self.assertIn("DRY_RUN", preview.stdout)
            self.assertFalse(target.exists())

            first = self.run_installer("--client", "codex", "--home", raw, "--apply")
            second = self.run_installer("--client", "codex", "--home", raw, "--apply")
            self.assertEqual(0, first.returncode, first.stderr)
            self.assertEqual(0, second.returncode, second.stderr)
            content = target.read_text(encoding="utf-8")
            self.assertEqual(1, content.count(START))
            self.assertEqual(1, content.count(END))
            self.assertIn("$nobrainer-tech-flow", content)
            self.assertIn("MAIN model and effort", content)
            self.assertNotIn("gpt-6-luna", content.lower())
            self.assertIn("Once a day on first use, update nobrainer-tech-flow", content)
            self.assertIn("Assess context and checkpoint", content)
            self.assertIn("do not restart or archive automatically", content)
            self.assertIn("locate relevant `index.md` entries", content)
            self.assertIn("`nobrainer-writing`", content)
            # nobrainer-ak is a private skill, not one of the public modules.
            self.assertNotIn("nobrainer-ak", content)
            self.assertNotIn("Use NBAK", content)
            self.assertIn("UNCHANGED", second.stdout)

    def test_the_entrypoint_line_names_both_forms_codex_may_list_the_module_under(self) -> None:
        # Codex resolves a typed name only as it lists it: with the plugin name in front when a
        # plugin manifest sits above the linked folder (a git checkout, the npm package), plainly
        # otherwise. The block and the docs give both, so a user can type the one that works.
        plugin = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))["name"]
        skill_text = (ROOT / "skills" / "nobrainer-tech-flow" / "SKILL.md").read_text(encoding="utf-8")
        skill = re.search(r"^name:\s*(\S+)\s*$", skill_text, re.MULTILINE).group(1)
        qualified, plain = f"${plugin}:{skill}", f"${skill}"
        block = MODULE.build_block(None, False, False, None)
        entry = next(line for line in block.splitlines() if "entrypoint" in line)
        self.assertIn(qualified, entry)
        self.assertIn(plain, entry.replace(qualified, ""))
        for name in ("INSTALL.md", "COMPATIBILITY.md", "NAMING.md", "TESTING.md"):
            with self.subTest(document=name):
                self.assertIn(qualified, (ROOT / "docs" / name).read_text(encoding="utf-8"))

    def test_wiki_root_is_validated_and_recorded_in_managed_block(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            target = root / "profile.md"
            wiki = root / "project wiki"
            wiki.mkdir()
            (wiki / "WIKI.md").write_text("wiki instructions\n", encoding="utf-8")
            result = self.run_installer(
                "--client", "agents", "--path", str(target), "--wiki-root", str(wiki), "--apply"
            )
            self.assertEqual(0, result.returncode, result.stderr)
            content = target.read_text(encoding="utf-8")
            wiki_absolute = Path(os.path.abspath(wiki))
            self.assertIn(f"`{wiki_absolute / 'WIKI.md'}`", content)
            self.assertIn("targeted search", content)
            self.assertIn("read only the relevant pages", content)
            self.assertNotIn("Ask before creating a wiki", content)
            self.assertIn(f"WIKI_ROOT: {wiki_absolute}", result.stdout)

    def test_wiki_root_keeps_absolute_symlink_alias_in_saved_instructions(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            canonical = root / "archive" / "wiki"
            canonical.mkdir(parents=True)
            (canonical / "WIKI.md").write_text("wiki instructions\n", encoding="utf-8")
            alias = root / "canonical-wiki"
            alias.symlink_to(canonical, target_is_directory=True)
            target = root / "profile.md"

            result = self.run_installer(
                "--client", "agents", "--path", str(target), "--wiki-root", str(alias), "--apply"
            )

            self.assertEqual(0, result.returncode, result.stderr)
            content = target.read_text(encoding="utf-8")
            self.assertIn(f"`{Path(os.path.abspath(alias)) / 'WIKI.md'}`", content)
            self.assertNotIn(str(canonical), content)
            self.assertIn(f"WIKI_ROOT: {Path(os.path.abspath(alias))}", result.stdout)

    def test_missing_wiki_manifest_fails_before_any_write(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            target = root / "profile.md"
            wiki = root / "empty-wiki"
            wiki.mkdir()
            result = self.run_installer(
                "--client", "agents", "--path", str(target), "--wiki-root", str(wiki), "--apply"
            )
            self.assertEqual(3, result.returncode)
            self.assertIn("must contain WIKI.md", result.stderr)
            self.assertFalse(target.exists())

    def test_updates_are_on_by_default_and_the_opt_out_is_one_line(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            default = self.run_installer("--client", "agents", "--path", str(target), "--apply")
            self.assertEqual(0, default.returncode, default.stderr)
            self.assertIn("AUTO_UPDATE: AUTHORIZED_SAFE_VERIFIED_ONLY", default.stdout)
            content = target.read_text(encoding="utf-8")
            self.assertTrue(MODULE.has_rule_line(content, MODULE.AUTO_UPDATE_RULE))
            self.assertEqual(1, content.count("Once a day on first use"))
            for word in ("verified stable release", "canonical source", "backup", "change nothing else", "ask if unsure"):
                self.assertIn(word, MODULE.AUTO_UPDATE_RULE)
            self.assertNotIn("\n", MODULE.AUTO_UPDATE_RULE)

            opted_out = self.run_installer(
                "--client", "agents", "--path", str(target), "--no-auto-update", "--apply"
            )
            self.assertEqual(0, opted_out.returncode, opted_out.stderr)
            self.assertIn("AUTO_UPDATE: CHECK_AND_NOTIFY", opted_out.stdout)
            content = target.read_text(encoding="utf-8")
            self.assertTrue(MODULE.has_rule_line(content, MODULE.NOTIFY_UPDATE_RULE))
            self.assertFalse(MODULE.has_rule_line(content, MODULE.AUTO_UPDATE_RULE))

            # --auto-update stays accepted for older commands and means the default.
            compatible = self.run_installer(
                "--client", "agents", "--path", str(target), "--auto-update", "--apply"
            )
            self.assertEqual(0, compatible.returncode, compatible.stderr)
            self.assertTrue(MODULE.has_rule_line(target.read_text(encoding="utf-8"), MODULE.AUTO_UPDATE_RULE))

            both = self.run_installer(
                "--client", "agents", "--path", str(target), "--auto-update", "--no-auto-update"
            )
            self.assertEqual(2, both.returncode)

    def test_keep_options_migrates_pre_2_6_update_lines_and_keeps_the_choice(self) -> None:
        cases = (
            (MODULE.LEGACY_AUTO_UPDATE_RULE, MODULE.AUTO_UPDATE_RULE, "AUTHORIZED_SAFE_VERIFIED_ONLY", None),
            (MODULE.LEGACY_NOTIFY_UPDATE_RULE, MODULE.NOTIFY_UPDATE_RULE, "CHECK_AND_NOTIFY", "notify-only updates"),
            (MODULE.AUTO_UPDATE_RULE + "  ", MODULE.AUTO_UPDATE_RULE, "AUTHORIZED_SAFE_VERIFIED_ONLY", None),
            # An edited or unknown update line keeps notifying: a grant is never inferred.
            (MODULE.LEGACY_NOTIFY_UPDATE_RULE + "  ", MODULE.NOTIFY_UPDATE_RULE, "CHECK_AND_NOTIFY", "notify-only updates"),
            (MODULE.LEGACY_NOTIFY_UPDATE_RULE.replace("supported check", "supported\n  check"),
             MODULE.NOTIFY_UPDATE_RULE, "CHECK_AND_NOTIFY", "notify-only updates"),
        )
        for legacy, current, status, kept in cases:
            with self.subTest(legacy=legacy[:60]), tempfile.TemporaryDirectory() as raw:
                target = Path(raw) / "profile.md"
                old_block = MODULE.build_block(None, True, False).replace(MODULE.AUTO_UPDATE_RULE, legacy)
                target.write_text("# Mine\n\n" + old_block + "\n", encoding="utf-8")
                migrated = self.run_installer(
                    "--client", "agents", "--path", str(target), "--keep-options", "--apply"
                )
                self.assertEqual(0, migrated.returncode, migrated.stderr)
                self.assertIn("AUTO_UPDATE: " + status, migrated.stdout)
                content = target.read_text(encoding="utf-8")
                self.assertTrue(MODULE.has_rule_line(content, current))
                self.assertNotIn(legacy, content)
                self.assertTrue(content.startswith("# Mine\n"))
                if kept:
                    self.assertIn("KEPT_OPTIONS: " + kept, migrated.stdout)
                else:
                    self.assertNotIn("KEPT_OPTIONS", migrated.stdout)
                again = self.run_installer(
                    "--client", "agents", "--path", str(target), "--keep-options", "--apply"
                )
                self.assertEqual(0, again.returncode, again.stderr)
                self.assertIn("UNCHANGED", again.stdout)
                self.assertEqual(content, target.read_text(encoding="utf-8"))

    def test_an_edited_update_grant_is_not_kept_and_the_run_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            edited = MODULE.AUTO_UPDATE_RULE.replace("ask if unsure", "ask when unsure")
            block = MODULE.build_block(None, True, False).replace(MODULE.AUTO_UPDATE_RULE, edited)
            target.write_text(block + "\n", encoding="utf-8")
            result = self.run_installer("--client", "agents", "--path", str(target), "--keep-options", "--apply")
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("AUTO_UPDATE: CHECK_AND_NOTIFY", result.stdout)
            self.assertIn("pass --auto-update to grant it again", result.stdout)
            self.assertTrue(MODULE.has_rule_line(target.read_text(encoding="utf-8"), MODULE.NOTIFY_UPDATE_RULE))

    def test_a_preference_quoting_the_notify_wording_does_not_change_the_update_choice(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            preference = "tell the owner when a newer stable nobrainer-tech-flow release exists"
            first = self.run_installer(
                "--client", "agents", "--path", str(target), "--preferences", preference, "--apply"
            )
            self.assertEqual(0, first.returncode, first.stderr)
            kept = self.run_installer("--client", "agents", "--path", str(target), "--keep-options", "--apply")
            self.assertEqual(0, kept.returncode, kept.stderr)
            content = target.read_text(encoding="utf-8")
            self.assertTrue(MODULE.has_rule_line(content, MODULE.AUTO_UPDATE_RULE))
            self.assertIn(preference, content)

    def test_an_explicit_flag_overrides_the_saved_update_choice(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            self.run_installer("--client", "agents", "--path", str(target), "--no-auto-update", "--apply")
            switched = self.run_installer(
                "--client", "agents", "--path", str(target), "--keep-options", "--auto-update", "--apply"
            )
            self.assertEqual(0, switched.returncode, switched.stderr)
            self.assertTrue(MODULE.has_rule_line(target.read_text(encoding="utf-8"), MODULE.AUTO_UPDATE_RULE))
            back = self.run_installer(
                "--client", "agents", "--path", str(target), "--keep-options", "--no-auto-update", "--apply"
            )
            self.assertEqual(0, back.returncode, back.stderr)
            self.assertTrue(MODULE.has_rule_line(target.read_text(encoding="utf-8"), MODULE.NOTIFY_UPDATE_RULE))

    def test_session_restart_authority_is_opt_in_and_evidence_gated(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            default = self.run_installer(
                "--client", "agents", "--path", str(target), "--apply"
            )
            self.assertEqual(0, default.returncode, default.stderr)
            self.assertIn("AUTO_SESSION_RESTART: ASSESS_CHECKPOINT_RECOMMEND", default.stdout)
            default_content = target.read_text(encoding="utf-8")
            self.assertIn("do not restart or archive automatically", default_content)
            self.assertNotIn("grants standing authorization for session rotation", default_content)

            authorized = self.run_installer(
                "--client", "agents", "--path", str(target), "--auto-session-restart", "--apply"
            )
            self.assertEqual(0, authorized.returncode, authorized.stderr)
            content = target.read_text(encoding="utf-8")
            self.assertIn("grants standing authorization for session rotation", content)
            self.assertIn("host supports creating a fresh successor", content)
            self.assertIn("context or checkpoint evidence warrants rotation", content)
            self.assertIn("no write is in flight", content)
            self.assertIn("verify exact takeover by ID/readback", content)
            self.assertIn("archive the old session only after that readback", content)
            self.assertIn("Do not create recursive visible workers", content)
            self.assertIn("claim a restart when unsupported", content)
            self.assertIn("AUTO_SESSION_RESTART: AUTHORIZED_EVIDENCE_GATED", authorized.stdout)

    def test_explicit_path_preserves_foreign_content_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "nested" / "instructions.md"
            target.parent.mkdir()
            original = "# My existing rules\nkeep this exactly\n"
            target.write_text(original, encoding="utf-8")
            target.chmod(0o640)
            result = self.run_installer(
                "--client", "agents", "--path", str(target), "--apply"
            )
            self.assertEqual(0, result.returncode, result.stderr)
            content = target.read_text(encoding="utf-8")
            self.assertTrue(content.startswith(original))
            self.assertEqual(1, content.count(START))
            self.assertEqual(0o640, target.stat().st_mode & 0o777)
            backups = list(target.parent.glob("instructions.md.bak.*"))
            self.assertEqual(1, len(backups))
            self.assertEqual(original, backups[0].read_text(encoding="utf-8"))

    def test_every_line_this_version_writes_is_listed_as_released(self) -> None:
        released = (ROOT / "scripts" / "released_block_lines.txt").read_text(encoding="utf-8").splitlines()
        for auto_update in (True, False):
            for session in (True, False):
                block = MODULE.build_block(None, auto_update, session)
                missing = [line for line in block.splitlines() if line and line not in released]
                self.assertEqual([], missing, "append new block wording to scripts/released_block_lines.txt")

    def test_update_changes_only_managed_block(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "rules.md"
            old_block = f"{START}\n## Old Flow block\n{END}"
            before = f"before\n{old_block}\nafter\n"
            target.write_text(before, encoding="utf-8")
            result = self.run_installer(
                "--client", "codex", "--path", str(target), "--apply"
            )
            self.assertEqual(0, result.returncode, result.stderr)
            content = target.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("before\n"))
            self.assertTrue(content.endswith("\nafter\n"))
            self.assertIn("## nobrainer-tech-flow", content)
            self.assertNotIn("Old Flow block", content)
            self.assertEqual(1, content.count(START))
            self.assertEqual(1, content.count(END))

    def test_malformed_or_duplicate_markers_fail_without_mutation(self) -> None:
        bad_contents = (
            f"{START}\nno end\n",
            f"{END}\nno start\n",
            f"{START}\n{END}\n{START}\n{END}\n",
            f"{START}\n{START}\n{END}\n",
            f"{END}\n{START}\n",
        )
        with tempfile.TemporaryDirectory() as raw:
            for index, original in enumerate(bad_contents):
                with self.subTest(index=index):
                    target = Path(raw) / f"rules-{index}.md"
                    target.write_text(original, encoding="utf-8")
                    result = self.run_installer(
                        "--client", "codex", "--path", str(target), "--apply"
                    )
                    self.assertEqual(3, result.returncode)
                    self.assertIn("malformed", result.stderr)
                    self.assertEqual(original, target.read_text(encoding="utf-8"))
                    self.assertEqual([], list(target.parent.glob(target.name + ".bak.*")))

    def test_unmarked_legacy_flow_instructions_fail_closed(self) -> None:
        legacy_texts = (
            "# Global preferences\nUse NoBrainer.Tech Flow through nobrainer-ultra.\n",
            "## NoBrainer Tech Flow\n- Keep MAIN in charge.\n- Delegate work.\n",
        )
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            for index, original in enumerate(legacy_texts):
                with self.subTest(index=index):
                    target = root / f"legacy-{index}.md"
                    target.write_text(original, encoding="utf-8")
                    result = self.run_installer(
                        "--client", "codex", "--path", str(target), "--apply"
                    )
                    self.assertEqual(3, result.returncode)
                    self.assertIn("unmarked existing nobrainer-tech-flow", result.stderr)
                    self.assertIn("explicit migration is required", result.stderr)
                    self.assertEqual(original, target.read_text(encoding="utf-8"))
                    self.assertEqual([], list(target.parent.glob(target.name + ".bak.*")))

    def test_agents_without_exact_target_is_reported_as_unsupported(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            result = self.run_installer("--client", "agents", "--home", raw)
        self.assertEqual(2, result.returncode)
        self.assertIn("UNSUPPORTED", result.stderr)
        self.assertIn("no single documented global instruction path", result.stderr)

    def test_claude_inheriting_codex_does_not_get_duplicate_block(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            codex = self.run_installer("--client", "codex", "--home", raw, "--apply")
            self.assertEqual(0, codex.returncode, codex.stderr)
            claude_file = home / ".claude" / "CLAUDE.md"
            claude_file.parent.mkdir()
            original = "@~/.codex/AGENTS.md\n"
            claude_file.write_text(original, encoding="utf-8")
            result = self.run_installer(
                "--client", "claude", "--home", raw, "--apply"
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("INHERITS_CODEX", result.stdout)
            self.assertEqual(original, claude_file.read_text(encoding="utf-8"))
            self.assertEqual([], list(claude_file.parent.glob("CLAUDE.md.bak.*")))

            # Anything else in the file, and it gets its own copy of the block.
            claude_file.write_text(original + "Claude-only preferences\n", encoding="utf-8")
            own = self.run_installer("--client", "claude", "--home", raw, "--apply")
            self.assertEqual(0, own.returncode, own.stderr)
            self.assertNotIn("INHERITS_CODEX", own.stdout)
            self.assertEqual(1, claude_file.read_text(encoding="utf-8").count(START))

    def test_claude_import_of_a_codex_file_without_the_block_still_gets_the_block(self) -> None:
        # Claiming "inherited" while the imported file carries no block would leave
        # the Claude profile without any Flow instructions.
        for codex_file in (None, "Only owner rules here.\n"):
            with self.subTest(codex_file=codex_file), tempfile.TemporaryDirectory() as raw:
                home = Path(raw)
                if codex_file is not None:
                    (home / ".codex").mkdir()
                    (home / ".codex" / "AGENTS.md").write_text(codex_file, encoding="utf-8")
                claude_file = home / ".claude" / "CLAUDE.md"
                claude_file.parent.mkdir()
                original = "@~/.codex/AGENTS.md\n"
                claude_file.write_text(original, encoding="utf-8")
                result = self.run_installer("--client", "claude", "--home", raw, "--apply")
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertNotIn("INHERITS_CODEX", result.stdout)
                self.assertIn("has no nobrainer-tech-flow block", result.stdout)
                content = claude_file.read_text(encoding="utf-8")
                self.assertTrue(content.startswith(original))
                self.assertEqual(1, content.count(START))

    def test_only_a_real_claude_import_counts_as_inheriting_codex(self) -> None:
        cases = (
            ("@~/.codex/AGENTS.md\n", True),
            ("@{codex}\n", True),
            # Only a file that is nothing but the import counts: a wrong "not an import"
            # only duplicates the block, a wrong "import" leaves Claude without it.
            ("Shared rules live in @~/.codex/AGENTS.md today.\n", False),
            ("Do not write `@~/.codex/AGENTS.md` here.\n", False),
            ("```\n@~/.codex/AGENTS.md\n```\n", False),
            ("Read ~/.codex/AGENTS.md first.\n", False),
            ("mail me at someone@~/.codex/AGENTS.md.example\n", False),
            ("```\n@~/.codex/AGENTS.md\n", False),
            ("<!-- @~/.codex/AGENTS.md -->\n", False),
            ("    @~/.codex/AGENTS.md\n", False),
            ("(@~/.codex/AGENTS.md)\n", False),
            ("see @~/.codex/AGENTS.md.\n", False),
        )
        for text, inherits in cases:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as raw:
                home = Path(raw)
                codex = self.run_installer("--client", "codex", "--home", raw, "--apply")
                self.assertEqual(0, codex.returncode, codex.stderr)
                claude_file = home / ".claude" / "CLAUDE.md"
                claude_file.parent.mkdir()
                claude_file.write_text(
                    text.format(codex=home / ".codex" / "AGENTS.md"), encoding="utf-8"
                )
                result = self.run_installer("--client", "claude", "--home", raw)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(inherits, "INHERITS_CODEX" in result.stdout)

    def test_config_dir_variables_apply_only_when_home_is_not_given(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            home = root / "home"
            variables = {
                "CLAUDE_CONFIG_DIR": str(root / "claude-profile"),
                "CODEX_HOME": str(root / "codex-profile"),
                "XDG_CONFIG_HOME": str(root / "xdg"),
            }
            expectations = {
                "claude": root / "claude-profile" / "CLAUDE.md",
                "codex": root / "codex-profile" / "AGENTS.md",
                "opencode": root / "xdg" / "opencode" / "AGENTS.md",
                "copilot": home / ".copilot" / "copilot-instructions.md",
            }
            for client, target in expectations.items():
                with self.subTest(client=client):
                    result = self.run_installer_in(home, variables, "--client", client)
                    self.assertEqual(0, result.returncode, result.stderr)
                    self.assertIn(f"TARGET: {target}", result.stdout)
                    self.assertFalse(target.exists())

            # An explicit --home is a request for the documented default locations.
            explicit = self.run_installer_in(
                home, variables, "--client", "claude", "--home", str(root / "other")
            )
            self.assertIn(f"TARGET: {root / 'other' / '.claude' / 'CLAUDE.md'}", explicit.stdout)

            # An empty CODEX_HOME or XDG_CONFIG_HOME counts as unset, as Codex and the XDG
            # specification treat it; Claude Code uses an empty CLAUDE_CONFIG_DIR as written.
            for client, name, default in (
                ("codex", "CODEX_HOME", home / ".codex" / "AGENTS.md"),
                ("opencode", "XDG_CONFIG_HOME", home / ".config" / "opencode" / "AGENTS.md"),
            ):
                with self.subTest(empty=name):
                    empty = self.run_installer_in(home, {name: ""}, "--client", client)
                    self.assertEqual(0, empty.returncode, empty.stderr)
                    self.assertIn(f"TARGET: {default}", empty.stdout)
            empty_claude = self.run_installer_in(home, {"CLAUDE_CONFIG_DIR": ""}, "--client", "claude")
            self.assertEqual(3, empty_claude.returncode)
            self.assertIn("CLAUDE_CONFIG_DIR must be an absolute path", empty_claude.stderr)

    def test_codex_override_file_blocks_the_default_target_only(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            codex_dir = home / ".codex"
            codex_dir.mkdir()
            override = codex_dir / "AGENTS.override.md"
            override.write_text("temporary rules\n", encoding="utf-8")

            blocked = self.run_installer("--client", "codex", "--home", raw, "--apply")
            self.assertEqual(3, blocked.returncode)
            self.assertIn("takes precedence", blocked.stderr)
            self.assertFalse((codex_dir / "AGENTS.md").exists())

            explicit = self.run_installer(
                "--client", "codex", "--path", str(codex_dir / "AGENTS.md")
            )
            self.assertEqual(0, explicit.returncode, explicit.stderr)

            override.write_text(" \n", encoding="utf-8")
            empty = self.run_installer("--client", "codex", "--home", raw)
            self.assertEqual(0, empty.returncode, empty.stderr)

    def test_keep_options_preserves_earlier_grants_and_only_adds_to_them(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            target = root / "profile.md"
            wiki = root / "wiki"
            wiki.mkdir()
            (wiki / "WIKI.md").write_text("wiki instructions\n", encoding="utf-8")
            first = self.run_installer(
                "--client", "agents", "--path", str(target), "--auto-update",
                "--auto-session-restart", "--wiki-root", str(wiki),
                "--preferences", "Answer in Polish.", "--apply",
            )
            self.assertEqual(0, first.returncode, first.stderr)
            granted = target.read_text(encoding="utf-8")

            kept = self.run_installer(
                "--client", "agents", "--path", str(target), "--keep-options", "--apply"
            )
            self.assertEqual(0, kept.returncode, kept.stderr)
            self.assertIn("KEPT_OPTIONS: session-restart, wiki-root", kept.stdout)
            self.assertIn("UNCHANGED", kept.stdout)
            self.assertEqual(granted, target.read_text(encoding="utf-8"))

            # Without the flag a re-run still resets the grants, as documented.
            reset = self.run_installer(
                "--client", "agents", "--path", str(target), "--apply"
            )
            self.assertIn("AUTO_UPDATE: AUTHORIZED_SAFE_VERIFIED_ONLY", reset.stdout)
            self.assertNotIn("standing authorization", target.read_text(encoding="utf-8"))

    def test_keep_options_drops_a_wiki_that_no_longer_exists_and_accepts_new_grants(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            target = root / "profile.md"
            wiki = root / "wiki"
            wiki.mkdir()
            (wiki / "WIKI.md").write_text("wiki instructions\n", encoding="utf-8")
            first = self.run_installer(
                "--client", "agents", "--path", str(target), "--auto-update",
                "--wiki-root", str(wiki), "--apply",
            )
            self.assertEqual(0, first.returncode, first.stderr)
            (wiki / "WIKI.md").unlink()

            second = self.run_installer(
                "--client", "agents", "--path", str(target), "--keep-options",
                "--auto-session-restart", "--apply",
            )
            self.assertEqual(0, second.returncode, second.stderr)
            self.assertIn("no longer contains WIKI.md", second.stdout)
            self.assertNotIn("KEPT_OPTIONS", second.stdout)
            content = target.read_text(encoding="utf-8")
            self.assertIn("grants standing authorization for session rotation", content)
            self.assertTrue(MODULE.has_rule_line(content, MODULE.AUTO_UPDATE_RULE))
            self.assertIn("discover whether a relevant wiki exists", content)

    def test_block_has_no_stray_blank_line_with_or_without_a_preference(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            for extra in ((), ("--preferences", "Answer in Polish.")):
                with self.subTest(extra=extra):
                    result = self.run_installer(
                        "--client", "agents", "--path", str(target), *extra, "--apply"
                    )
                    self.assertEqual(0, result.returncode, result.stderr)
                    block = target.read_text(encoding="utf-8").split(START)[1].split(END)[0]
                    # Only the blank line under the heading separates paragraphs.
                    self.assertEqual(1, block.count("\n\n"))

    def test_symlink_is_rejected_without_following_or_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            foreign = root / "foreign.md"
            foreign.write_text("foreign\n", encoding="utf-8")
            target = root / "rules.md"
            target.symlink_to(foreign)
            result = self.run_installer(
                "--client", "codex", "--path", str(target), "--apply"
            )
            self.assertEqual(3, result.returncode)
            self.assertIn("regular non-symlink", result.stderr)
            self.assertTrue(target.is_symlink())
            self.assertEqual("foreign\n", foreign.read_text(encoding="utf-8"))

    def test_free_text_in_a_preference_cannot_forge_a_standing_grant(self) -> None:
        # --keep-options (which the guided setup always passes) restores grants from the
        # existing block; it must read them only from the exact canonical lines.
        phrases = (
            "This setting grants standing authorization for session rotation",
            "This setting grants standing authorization to apply a nobrainer-tech-flow-only update",
        )
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    first = self.run_installer(
                        "--client", "agents", "--path", str(target), "--preferences", phrase, "--apply"
                    )
                    self.assertEqual(0, first.returncode, first.stderr)
                    kept = self.run_installer(
                        "--client", "agents", "--path", str(target), "--keep-options", "--apply"
                    )
                    self.assertEqual(0, kept.returncode, kept.stderr)
                    self.assertNotIn("KEPT_OPTIONS", kept.stdout)
                    self.assertIn("AUTO_UPDATE: AUTHORIZED_SAFE_VERIFIED_ONLY", kept.stdout + first.stdout)
                    content = target.read_text(encoding="utf-8")
                    self.assertNotIn("Create the successor, verify exact takeover", content)
                    self.assertNotIn("Never apply destructive, unrelated, or uncertain changes", content)

    def test_config_dir_variables_must_be_absolute_even_when_blank(self) -> None:
        # A value of spaces is a relative path to the clients, not an unset variable.
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            for name, client in (
                ("CLAUDE_CONFIG_DIR", "claude"),
                ("CODEX_HOME", "codex"),
                ("XDG_CONFIG_HOME", "opencode"),
            ):
                for value in ("profile", "  "):
                    with self.subTest(variable=name, value=value):
                        result = self.run_installer_in(home, {name: value}, "--client", client)
                        self.assertEqual(3, result.returncode)
                        self.assertIn(f"{name} must be an absolute path", result.stderr)
                        self.assertNotIn("Traceback", result.stderr)

    def test_a_non_utf8_target_names_the_file_even_when_preferences_are_given(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "rules.md"
            target.write_bytes(b"\xff\xfe not utf-8\n")
            result = self.run_installer(
                "--client", "agents", "--path", str(target), "--preferences", "Keep it short.", "--apply"
            )
            self.assertEqual(3, result.returncode)
            self.assertIn(f"target is not UTF-8 text: {target}", result.stderr)

    def test_the_preview_survives_a_console_code_page_that_cannot_print_the_file(self) -> None:
        # Piped output on Windows uses the ANSI code page; the preview echoes lines of the
        # user's own instruction file, which may hold characters that page lacks.
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "rules.md"
            target.write_text("# My rules\nprefer small steps \u2192 always\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--client", "agents", "--path", str(target)],
                cwd=ROOT,
                encoding="utf-8",
                capture_output=True,
                check=False,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("\u2192", result.stdout)

    def test_crlf_foreign_content_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "rules.md"
            original = "# Personal\r\ncustom\r\n"
            target.write_bytes(original.encode("utf-8"))
            result = self.run_installer(
                "--client", "codex", "--path", str(target), "--apply"
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertTrue(target.read_bytes().startswith(original.encode("utf-8")))

    def test_only_a_file_that_is_nothing_but_the_import_counts(self) -> None:
        # Whether an import inside a longer Markdown file is live depends on Claude Code's
        # own parser. An independent review found ordinary files that looked like imports
        # and were not (checked against the real client), which left Claude without the
        # block, so only the unambiguous form counts; everything else gets a second copy.
        home = Path("/home/u")
        codex = home / ".codex" / "AGENTS.md"
        imports = (
            "@~/.codex/AGENTS.md",
            "@~/.codex/AGENTS.md\n",
            "\n\n@/home/u/.codex/AGENTS.md  \r\n\r\n",
            "@~/.codex/AGENTS.md\t\r",
        )
        not_imports = (
            # Real imports that sit among other text still get their own block.
            "- @~/.codex/AGENTS.md\n",
            "See @~/.codex/AGENTS.md for the shared rules.\n",
            "@~/.codex/AGENTS.md\nClaude-only rules.\n",
            "```\ncode\n```\n@~/.codex/AGENTS.md\n",
            # Files the review showed were not imports at all.
            "# Shared rules\n\n1.  Install:\n    ```sh\n    npm i\n```\n\n@~/.codex/AGENTS.md\n",
            "> Import them with:\n>\n>     @~/.codex/AGENTS.md\n",
            " \t@~/.codex/AGENTS.md\n",
            "```\n    ```\n@~/.codex/AGENTS.md\n",
            "[codex]:\n@~/.codex/AGENTS.md\n",
            "<div>\n\u00a0\n@~/.codex/AGENTS.md\n",
            "\x1c@~/.codex/AGENTS.md\n",
            "@~/.codex/AGENTS.md\x85\n",
            "> <details>\n> @~/.codex/AGENTS.md\n",
            "1. \t@~/.codex/AGENTS.md\n",
            "- use `x\n- `@~/.codex/AGENTS.md\n",
            # Single lines that are not the bare import.
            "    @~/.codex/AGENTS.md\n",
            " @~/.codex/AGENTS.md\n",
            "\ufeff@~/.codex/AGENTS.md\n",
            "`@~/.codex/AGENTS.md`\n",
            "@~/.codex/AGENTS.md.\n",
            "(@~/.codex/AGENTS.md)\n",
            "\\@~/.codex/AGENTS.md\n",
            "@~/.codex/AGENTS.md#part\n",
            "Read ~/.codex/AGENTS.md first.\n",
            "",
        )
        for text in imports:
            with self.subTest(import_text=text):
                self.assertTrue(MODULE.imports_codex_global(text, codex, home))
        for text in not_imports:
            with self.subTest(not_an_import=text):
                self.assertFalse(MODULE.imports_codex_global(text, codex, home))

    def test_a_backslash_spelling_is_never_an_import(self) -> None:
        # Claude Code ends an import path at a backslash, so this captures only "C:".
        home = PureWindowsPath("C:/Profiles/me")
        codex = home / ".codex" / "AGENTS.md"

        self.assertFalse(MODULE.imports_codex_global("@C:\\Profiles\\me\\.codex\\AGENTS.md\n", codex, home))
        self.assertTrue(MODULE.imports_codex_global("@~/.codex/AGENTS.md\n", codex, home))

    def test_a_claude_file_that_only_mentions_the_import_still_gets_its_own_block(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            codex = self.run_installer("--client", "codex", "--home", raw, "--apply")
            self.assertEqual(0, codex.returncode, codex.stderr)
            claude_file = home / ".claude" / "CLAUDE.md"
            claude_file.parent.mkdir()
            claude_file.write_text(
                "Keep Claude separate: do not add ``@~/.codex/AGENTS.md`` to this file.\n",
                encoding="utf-8",
            )

            result = self.run_installer("--client", "claude", "--home", raw, "--apply")

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertNotIn("INHERITS_CODEX", result.stdout)
            self.assertIn(START, claude_file.read_text(encoding="utf-8"))

    def test_a_variable_the_client_never_reads_is_not_checked(self) -> None:
        home = Path("/home/u")
        broken = {"CODEX_HOME": "relative", "CLAUDE_CONFIG_DIR": "relative", "XDG_CONFIG_HOME": "~/.config"}
        for client in ("copilot", "agents"):
            with self.subTest(client=client):
                MODULE.known_client_path(client, home, broken)
        self.assertEqual(
            home / ".claude" / "CLAUDE.md",
            MODULE.known_client_path("claude", home, {"XDG_CONFIG_HOME": "~/.config"}).path,
        )
        for client, variable in (("claude", "CLAUDE_CONFIG_DIR"), ("codex", "CODEX_HOME"), ("opencode", "XDG_CONFIG_HOME")):
            with self.subTest(client=client), self.assertRaises(ValueError):
                MODULE.known_client_path(client, home, {variable: "relative"})

    def test_a_broken_codex_variable_does_not_stop_the_claude_block(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            home = Path(raw)
            result = self.run_installer_in(home, {"CODEX_HOME": "relative"}, "--client", "claude", "--apply")

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn(START, (home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_a_variable_is_used_exactly_as_written(self) -> None:
        home = Path("/home/u")
        self.assertEqual(
            Path("/profile ") / "CLAUDE.md",
            MODULE.known_client_path("claude", home, {"CLAUDE_CONFIG_DIR": "/profile "}).path,
        )
        self.assertEqual(
            home / ".codex" / "AGENTS.md",
            MODULE.known_client_path("codex", home, {"CODEX_HOME": ""}).path,
        )
        for name, client in (("CLAUDE_CONFIG_DIR", "claude"), ("CODEX_HOME", "codex")):
            with self.subTest(variable=name), self.assertRaises(ValueError):
                MODULE.known_client_path(client, home, {name: " \t"})
        with self.assertRaises(ValueError):
            MODULE.known_client_path("claude", home, {"CLAUDE_CONFIG_DIR": ""})

    def test_a_grant_is_a_whole_line_and_only_newlines_end_a_line(self) -> None:
        rule = MODULE.AUTO_SESSION_RULE
        self.assertTrue(MODULE.has_rule_line(f"before\n{rule}\nafter\n", rule))
        self.assertTrue(MODULE.has_rule_line(f"before\r\n{rule}\r\nafter\r\n", rule))
        for separator in ("\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e"):
            with self.subTest(separator=repr(separator)):
                self.assertFalse(MODULE.has_rule_line(f"x{separator}{rule}{separator}y\n", rule))
        self.assertFalse(MODULE.has_rule_line(f"{rule} \n", rule))
        self.assertFalse(MODULE.has_rule_line(f"- {rule}\n", rule))

    def test_a_preference_or_wiki_path_cannot_carry_a_line_separator(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            for separator in ("\u2028", "\u2029", "\x85", "\x1c", "\t"):
                with self.subTest(preference_separator=repr(separator)):
                    result = self.run_installer(
                        "--client", "agents", "--path", str(target),
                        "--preferences", f"a{separator}b", "--apply",
                    )
                    self.assertEqual(3, result.returncode)
                    self.assertIn("single line", result.stderr)
                    self.assertFalse(target.exists())
            wiki = Path(raw) / "wi\u2028ki"
            try:
                wiki.mkdir()
            except OSError:
                self.skipTest("this file system cannot hold a line separator in a name")
            (wiki / "WIKI.md").write_text("# Wiki\n", encoding="utf-8")
            result = self.run_installer(
                "--client", "agents", "--path", str(target), "--wiki-root", str(wiki), "--apply"
            )
            self.assertEqual(3, result.returncode)
            self.assertIn("unsafe for Markdown", result.stderr)
            self.assertFalse(target.exists())

    def test_a_grant_line_that_was_edited_is_reported_instead_of_dropped_silently(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw) / "profile.md"
            granted = self.run_installer(
                "--client", "agents", "--path", str(target), "--auto-session-restart", "--apply"
            )
            self.assertEqual(0, granted.returncode, granted.stderr)
            content = target.read_text(encoding="utf-8")
            crlf = content.replace("\n", "\r\n")
            target.write_bytes(crlf.encode("utf-8"))

            kept = self.run_installer("--client", "agents", "--path", str(target), "--keep-options")
            self.assertEqual(0, kept.returncode, kept.stderr)
            self.assertIn("KEPT_OPTIONS: session-restart", kept.stdout)

            edited = content.replace("in flight. Create", "in flight.  Create")
            self.assertNotEqual(content, edited)
            target.write_text(edited, encoding="utf-8")
            dropped = self.run_installer("--client", "agents", "--path", str(target), "--keep-options")
            self.assertEqual(0, dropped.returncode, dropped.stderr)
            self.assertNotIn("KEPT_OPTIONS", dropped.stdout)
            self.assertIn("AUTO_SESSION_RESTART: ASSESS_CHECKPOINT_RECOMMEND", dropped.stdout)
            self.assertIn(
                "NOTE: an earlier session-restart authorization was not kept", dropped.stdout
            )
            self.assertIn("--auto-session-restart", dropped.stdout)


if __name__ == "__main__":
    unittest.main()
