from __future__ import annotations

import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install_guards.py"
INSTALL = ROOT / "scripts" / "install.py"
SKILL = ROOT / "skills" / "nobrainer-tech-flow"
OTHER_HOOKS = {
    "permissions": {"allow": ["Bash(ls:*)"]},
    "hooks": {
        "PreToolUse": [{"matcher": "Write", "hooks": [{"type": "command", "command": "my-lint"}]}],
        "PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "my-format"}]}],
    },
}


@unittest.skipIf(os.name == "nt", "the Flow guards are POSIX-only")
class InstallGuardsTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name) / "home"
        self.config = self.home / ".claude"
        self.settings = self.config / "settings.json"
        (self.config / "skills").mkdir(parents=True)
        (self.config / "skills" / "nobrainer-tech-flow").symlink_to(SKILL, target_is_directory=True)
        self.guard = self.config / "skills" / "nobrainer-tech-flow" / "scripts" / "flow_guard.py"

    def run_script(self, *args: str, script: Path = SCRIPT, home: bool = True, env: dict | None = None):
        environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
        environment["HOME"] = str(self.home)
        environment.update(env or {})
        extra = ("--home", str(self.home)) if home else ()
        return subprocess.run(
            [sys.executable, str(script), *args, *extra],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
            stdin=subprocess.DEVNULL,
            env=environment,
        )

    def write_settings(self, value: object) -> bytes:
        self.settings.write_text(json.dumps(value, indent=4), encoding="utf-8")
        return self.settings.read_bytes()

    def backups(self) -> list[Path]:
        return sorted(self.config.glob("settings.json.flow-guards-*.bak"))

    def ours(self, settings: dict) -> dict[str, list[str]]:
        return {
            event: [hook["command"] for group in groups for hook in group["hooks"] if str(self.guard) in hook["command"]]
            for event, groups in settings.get("hooks", {}).items()
        }

    def test_preview_lists_the_hooks_and_disclaimer_and_writes_nothing(self) -> None:
        for existing in (None, OTHER_HOOKS):
            with self.subTest(existing=bool(existing)):
                before = self.write_settings(existing) if existing else None
                preview = self.run_script()
                self.assertEqual(0, preview.returncode, preview.stderr)
                self.assertIn(str(self.settings), preview.stdout)
                self.assertIn("PreToolUse", preview.stdout)
                self.assertIn(f"{self.guard} pre-tool", preview.stdout)
                self.assertIn("add 6 hooks", preview.stdout)
                self.assertIn(f"PreToolUse (matcher Edit|MultiEdit|Write|NotebookEdit): if [ -f {self.guard} ]", preview.stdout)
                self.assertIn(f"{self.guard} pre-edit", preview.stdout)
                self.assertIn(f"SessionStart (matcher compact|resume|clear): if [ -f {self.guard} ]", preview.stdout)
                self.assertIn(f"{self.guard} session", preview.stdout)
                self.assertNotIn("my-lint", preview.stdout)
                self.assertNotIn("Bash(ls:*)", preview.stdout)
                self.assertIn("not a security boundary", preview.stdout)
                self.assertIn("sh -c or variables bypass it", preview.stdout)
                self.assertIn("NO_CHANGES", preview.stdout)
                if before is None:
                    self.assertFalse(self.settings.exists())
                else:
                    self.assertEqual(before, self.settings.read_bytes())
                self.assertEqual([], self.backups())

    def test_apply_merges_keeps_other_hooks_and_backs_up(self) -> None:
        before = self.write_settings(OTHER_HOOKS)
        applied = self.run_script("--apply")
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertIn("INSTALLED", applied.stdout)
        settings = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(OTHER_HOOKS["permissions"], settings["permissions"])
        self.assertEqual(OTHER_HOOKS["hooks"]["PostToolUse"], settings["hooks"]["PostToolUse"])
        self.assertEqual(OTHER_HOOKS["hooks"]["PreToolUse"][0], settings["hooks"]["PreToolUse"][0])
        self.assertEqual("Bash", settings["hooks"]["PreToolUse"][1]["matcher"])
        self.assertEqual("Edit|MultiEdit|Write|NotebookEdit", settings["hooks"]["PreToolUse"][2]["matcher"])
        mine = self.ours(settings)
        self.assertEqual(2, len(mine["PreToolUse"]))
        self.assertTrue(mine["PreToolUse"][0].endswith("pre-tool || true; fi"))
        self.assertTrue(mine["PreToolUse"][1].endswith("pre-edit || true; fi"))
        self.assertEqual(1, len(mine["Stop"]))
        self.assertEqual(1, len(mine["SubagentStop"]))
        self.assertEqual(2, len(mine["SessionStart"]))
        self.assertTrue(mine["SessionStart"][0].endswith("session || true; fi"))
        self.assertTrue(mine["SessionStart"][1].endswith("wiki-tidy || true; fi"))
        self.assertEqual("startup", settings["hooks"]["SessionStart"][1]["matcher"])
        self.assertEqual("compact|resume|clear", settings["hooks"]["SessionStart"][0]["matcher"])
        [backup] = self.backups()
        self.assertEqual(before, backup.read_bytes())
        self.assertIn(f"BACKUP: {backup}", applied.stdout)

    def test_a_second_apply_changes_nothing(self) -> None:
        self.write_settings(OTHER_HOOKS)
        self.run_script("--apply")
        first = self.settings.read_bytes()
        again = self.run_script("--apply")
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertIn("UP TO DATE", again.stdout)
        self.assertEqual(first, self.settings.read_bytes())
        self.assertEqual(1, len(self.backups()))

    def test_undo_removes_exactly_our_entries(self) -> None:
        self.write_settings(OTHER_HOOKS)
        self.run_script("--apply")
        preview = self.run_script("--undo")
        self.assertIn("NO_CHANGES", preview.stdout)
        self.assertIn(f"if [ -f {self.guard} ]; then python3 {self.guard} stop || true; fi", preview.stdout)
        self.assertIn("remove 6 hooks", preview.stdout)
        self.assertIn(f"{self.guard} pre-edit", preview.stdout)
        self.assertIn(f"{self.guard} session", preview.stdout)
        self.assertNotIn("my-format", preview.stdout)
        undone = self.run_script("--undo", "--apply")
        self.assertEqual(0, undone.returncode, undone.stderr)
        self.assertIn("REMOVED", undone.stdout)
        self.assertEqual(OTHER_HOOKS, json.loads(self.settings.read_text(encoding="utf-8")))
        again = self.run_script("--undo", "--apply")
        self.assertIn("NOTHING TO UNDO", again.stdout)

    def test_no_mode_prints_other_settings_values(self) -> None:
        token = "flow-guards-fixture-token-4f2a"
        settings = {**OTHER_HOOKS, "env": {"ANTHROPIC_AUTH_TOKEN": token}, "apiKeyHelper": "fixture-helper-9c1d"}
        self.write_settings(settings)
        for flags in ((), ("--apply",), ("--apply",), ("--undo",), ("--undo", "--apply"), ("--undo", "--apply")):
            with self.subTest(flags=flags):
                result = self.run_script(*flags)
                self.assertEqual(0, result.returncode, result.stderr)
                for secret in (token, "fixture-helper-9c1d", "my-lint", "my-format"):
                    self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertEqual(settings, json.loads(self.settings.read_text(encoding="utf-8")))

    def test_a_quoted_guard_path_is_still_recognised_as_ours(self) -> None:
        home = self.home.parent / "dev's home"
        config = home / ".claude"
        (config / "skills").mkdir(parents=True)
        (config / "skills" / "nobrainer-tech-flow").symlink_to(SKILL, target_is_directory=True)
        self.home, self.config, self.settings = home, config, config / "settings.json"
        self.write_settings(OTHER_HOOKS)
        self.assertEqual(0, self.run_script("--apply").returncode)
        again = self.run_script("--apply")
        self.assertIn("UP TO DATE", again.stdout)
        settings = json.loads(self.settings.read_text(encoding="utf-8"))
        mine = {
            event: sum("flow_guard.py" in hook["command"] for group in groups for hook in group["hooks"])
            for event, groups in settings["hooks"].items()
        }
        self.assertEqual({"PreToolUse": 2, "PostToolUse": 0, "Stop": 1, "SubagentStop": 1, "SessionStart": 2}, mine)
        undone = self.run_script("--undo", "--apply")
        self.assertIn("REMOVED", undone.stdout)
        self.assertEqual(OTHER_HOOKS, json.loads(self.settings.read_text(encoding="utf-8")))

    def test_an_install_from_the_three_hook_version_is_an_update(self) -> None:
        def hook(mode: str) -> dict:
            guard = shlex.quote(str(self.guard))
            return {"type": "command", "command": f"if [ -f {guard} ]; then python3 {guard} {mode} || true; fi", "timeout": 10}

        settings = json.loads(json.dumps(OTHER_HOOKS))
        settings["hooks"]["PreToolUse"].append({"matcher": "Bash", "hooks": [hook("pre-tool")]})
        settings["hooks"]["Stop"] = [{"hooks": [hook("stop")]}]
        settings["hooks"]["SubagentStop"] = [{"hooks": [hook("stop")]}]
        before = self.write_settings(settings)
        preview = self.run_script()
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertNotIn("UP TO DATE", preview.stdout)
        self.assertIn("update the Flow guards", preview.stdout)
        self.assertIn("3 hooks now, 6 after", preview.stdout)
        self.assertIn(f"{self.guard} session", preview.stdout)
        self.assertIn("NO_CHANGES: preview only; update them with", preview.stdout)
        self.assertEqual(before, self.settings.read_bytes())
        applied = self.run_script("--apply")
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertIn("UPDATED", applied.stdout)
        updated = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual({"PreToolUse": 2, "Stop": 1, "SubagentStop": 1, "SessionStart": 2},
                         {event: len(commands) for event, commands in self.ours(updated).items() if commands})
        self.assertEqual(OTHER_HOOKS["hooks"]["PostToolUse"], updated["hooks"]["PostToolUse"])
        [backup] = self.backups()
        self.assertEqual(before, backup.read_bytes())
        self.assertIn("UP TO DATE", self.run_script("--apply").stdout)
        self.run_script("--undo", "--apply")
        self.assertEqual(OTHER_HOOKS, json.loads(self.settings.read_text(encoding="utf-8")))

    def test_an_install_from_the_four_hook_version_gains_the_edit_guard(self) -> None:
        guard = shlex.quote(str(self.guard))

        def group(mode: str, matcher: str | None = None) -> dict:
            hook = {"type": "command", "command": f"if [ -f {guard} ]; then python3 {guard} {mode} || true; fi", "timeout": 10}
            return {**({"matcher": matcher} if matcher else {}), "hooks": [hook]}

        settings = json.loads(json.dumps(OTHER_HOOKS))
        settings["hooks"]["PreToolUse"].append(group("pre-tool", "Bash"))
        settings["hooks"]["Stop"] = [group("stop")]
        settings["hooks"]["SubagentStop"] = [group("stop")]
        settings["hooks"]["SessionStart"] = [group("session", "compact|resume|clear")]
        before = self.write_settings(settings)
        preview = self.run_script()
        self.assertIn("4 hooks now, 6 after", preview.stdout)
        self.assertEqual(before, self.settings.read_bytes())
        applied = self.run_script("--apply")
        self.assertIn("UPDATED", applied.stdout)
        updated = json.loads(self.settings.read_text(encoding="utf-8"))
        matchers = [entry.get("matcher") for entry in updated["hooks"]["PreToolUse"]]
        self.assertEqual(["Write", "Bash", "Edit|MultiEdit|Write|NotebookEdit"], matchers)
        self.assertIn("UP TO DATE", self.run_script("--apply").stdout)
        self.run_script("--undo", "--apply")
        self.assertEqual(OTHER_HOOKS, json.loads(self.settings.read_text(encoding="utf-8")))

    def test_undo_keeps_other_hooks_that_mention_the_guard_path(self) -> None:
        mention = {"type": "command", "command": f"echo checking {self.guard}"}
        settings = json.loads(json.dumps(OTHER_HOOKS))
        settings["hooks"]["Stop"] = [{"hooks": [mention]}]
        self.write_settings(settings)
        self.run_script("--apply")
        self.assertIn("UP TO DATE", self.run_script("--apply").stdout)
        self.run_script("--undo", "--apply")
        self.assertEqual(settings, json.loads(self.settings.read_text(encoding="utf-8")))

    def test_backups_never_overwrite_an_existing_file(self) -> None:
        spec = importlib.util.spec_from_file_location("_guards_backup", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        stamp = "20261019-120000"
        taken = self.config / f"settings.json.flow-guards-{stamp}.bak"
        taken.write_text("unrelated", encoding="utf-8")
        with mock.patch.object(module.time, "strftime", return_value=stamp):
            for content in ("first", "second"):
                self.settings.write_text(content, encoding="utf-8")
                module.write(self.settings, content, content + " after")
        self.assertEqual("unrelated", taken.read_text(encoding="utf-8"))
        self.assertEqual(["first", "second", "unrelated"], sorted(path.read_text(encoding="utf-8") for path in self.backups()))

    def test_a_backup_is_private_from_its_first_byte_and_never_left_half_written(self) -> None:
        spec = importlib.util.spec_from_file_location("install_guards_backup", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.write_settings({"env": {"ANTHROPIC_AUTH_TOKEN": "not-a-real-token"}})
        # Even a settings file others can read gets a backup only its owner can read.
        self.settings.chmod(0o644)
        previous = os.umask(0o022)
        try:
            backup = module.backup_copy(self.settings)
            self.assertEqual(0o600, backup.stat().st_mode & 0o777)
            self.assertEqual(self.settings.stat().st_mtime_ns, backup.stat().st_mtime_ns)
            backup.unlink()
            folder = self.config / "not-a-file"
            folder.mkdir()
            with self.assertRaises(OSError):
                module.backup_copy(folder)
            self.assertEqual([], sorted(self.config.glob("not-a-file.flow-guards-*.bak")))
        finally:
            os.umask(previous)

    def test_undo_of_a_fresh_install_leaves_no_hooks_key(self) -> None:
        self.run_script("--apply")
        self.assertEqual([], self.backups())
        self.run_script("--undo", "--apply")
        self.assertEqual({}, json.loads(self.settings.read_text(encoding="utf-8")))

    def test_malformed_settings_are_refused_untouched(self) -> None:
        for content in ("{not json", "[]", json.dumps({"hooks": []}), json.dumps({"hooks": {"Stop": {}}})):
            with self.subTest(content=content):
                self.settings.write_text(content, encoding="utf-8")
                for flags in (("--apply",), ("--undo", "--apply"), ()):
                    refused = self.run_script(*flags)
                    self.assertEqual(3, refused.returncode, refused.stdout)
                    self.assertIn("REFUSED", refused.stderr)
                    self.assertEqual(content, self.settings.read_text(encoding="utf-8"))
                self.assertEqual([], self.backups())

    def test_without_the_skill_link_it_is_unsupported(self) -> None:
        (self.config / "skills" / "nobrainer-tech-flow").unlink()
        result = self.run_script("--apply")
        self.assertEqual(3, result.returncode)
        self.assertIn("UNSUPPORTED", result.stdout)
        self.assertIn("plugin-only", result.stdout)
        self.assertFalse(self.settings.exists())

    def test_claude_config_dir_selects_the_settings_file(self) -> None:
        config = self.home / "profile"
        (config / "skills").mkdir(parents=True)
        (config / "skills" / "nobrainer-tech-flow").symlink_to(SKILL, target_is_directory=True)
        applied = self.run_script("--apply", home=False, env={"CLAUDE_CONFIG_DIR": str(config)})
        self.assertEqual(0, applied.returncode, applied.stderr)
        settings = json.loads((config / "settings.json").read_text(encoding="utf-8"))
        self.assertIn(str(config / "skills" / "nobrainer-tech-flow" / "scripts" / "flow_guard.py"), json.dumps(settings))
        self.assertFalse(self.settings.exists())

    def test_installed_hook_commands_run_and_fail_open(self) -> None:
        self.run_script("--apply")
        settings = json.loads(self.settings.read_text(encoding="utf-8"))
        by_matcher = {group.get("matcher"): group["hooks"][0]["command"] for group in settings["hooks"]["PreToolUse"]}
        command = by_matcher["Bash"]
        edit = by_matcher["Edit|MultiEdit|Write|NotebookEdit"]
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push --force"}, "cwd": "/"})
        asked = subprocess.run(["sh", "-c", command], input=payload, text=True, capture_output=True, check=False)
        self.assertEqual(0, asked.returncode)
        self.assertEqual("ask", json.loads(asked.stdout)["hookSpecificOutput"]["permissionDecision"])
        project = self.home / "project"
        (project / ".nobrainer").mkdir(parents=True)
        (project / ".nobrainer" / "protected-paths").write_text("migrations/\n", encoding="utf-8")
        write = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "migrations/1.sql", "content": "x"},
                            "cwd": str(project)})
        guarded = subprocess.run(["sh", "-c", edit], input=write, text=True, capture_output=True, check=False)
        self.assertEqual(0, guarded.returncode)
        self.assertEqual("ask", json.loads(guarded.stdout)["hookSpecificOutput"]["permissionDecision"])
        (project / ".git").mkdir(parents=True)
        (project / "tasks").mkdir()
        (project / "tasks" / "GOAL.md").write_text("GOAL_ID: g-1\nSTATUS: ACTIVE\n", encoding="utf-8")
        session = next(group["hooks"][0]["command"] for group in settings["hooks"]["SessionStart"]
                       if group.get("matcher") == "compact|resume|clear")
        start = json.dumps({"hook_event_name": "SessionStart", "source": "compact", "cwd": str(project)})
        named = subprocess.run(["sh", "-c", session], input=start, text=True, capture_output=True, check=False, cwd=project)
        self.assertEqual(0, named.returncode)
        context = json.loads(named.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("- tasks/GOAL.md (STATUS: ACTIVE)", context)
        (self.config / "skills" / "nobrainer-tech-flow").unlink()
        silent = subprocess.run(["sh", "-c", command], input=payload, text=True, capture_output=True, check=False)
        self.assertEqual((0, ""), (silent.returncode, silent.stdout))
        unguarded = subprocess.run(["sh", "-c", edit], input=write, text=True, capture_output=True, check=False)
        self.assertEqual((0, ""), (unguarded.returncode, unguarded.stdout))
        quiet = subprocess.run(["sh", "-c", session], input=start, text=True, capture_output=True, check=False, cwd=project)
        self.assertEqual((0, "", ""), (quiet.returncode, quiet.stdout, quiet.stderr))

    def test_install_py_delegates_for_claude_only(self) -> None:
        preview = self.run_script("--client", "claude", "--guards", script=INSTALL)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn("scripts/install.py --client claude --guards --apply --home", preview.stdout)
        applied = self.run_script("--client", "claude", "--guards", "--apply", script=INSTALL)
        self.assertEqual(0, applied.returncode, applied.stderr)
        self.assertIn("INSTALLED", applied.stdout)
        for client in ("codex", "opencode", "copilot"):
            with self.subTest(client=client):
                other = self.run_script("--client", client, "--guards", "--apply", script=INSTALL)
                self.assertEqual(3, other.returncode)
                self.assertIn("UNSUPPORTED", other.stdout)

    def test_install_py_undo_mentions_guards_left_behind(self) -> None:
        spec = importlib.util.spec_from_file_location("_guards_install_py", INSTALL)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(module)
        ctx = module.Context("claude", True, self.home, ("--home", str(self.home)), self.config / "skills", None)
        self.assertIsNone(module.guards_note(ctx))
        self.run_script("--apply")
        note = module.guards_note(ctx)
        self.assertIn(f"stay in {self.settings}", note)
        self.assertIn("--client claude --guards --undo --apply --home", note)
        codex = module.Context("codex", True, self.home, ("--home", str(self.home)), self.home / ".agents" / "skills", None)
        self.assertIsNone(module.guards_note(codex))


if __name__ == "__main__":
    unittest.main()
