"""The launch window: Flow's context defaults, per-tool settings and the launcher."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
LAUNCH = SCRIPTS / "flow_launch.py"
sys.path.insert(0, str(SCRIPTS))

import flow_config  # noqa: E402
import flow_launch  # noqa: E402

FAKE_CLI = """#!/bin/sh
printf 'ARGS:%s\\n' "$*"
printf 'WINDOW:%s\\n' "${CLAUDE_CODE_AUTO_COMPACT_WINDOW:-unset}"
printf 'CWD:%s\\n' "$(pwd -P)"
"""


def run(*args: str, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(LAUNCH), "--cwd", str(cwd), *args], capture_output=True, text=True,
                          env=env, check=False)


class LaunchWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / ".nobrainer" / "flow.json"
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDECODE")}

    def fake_cli(self, name: str) -> Path:
        folder = self.root / "bin"
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_text(FAKE_CLI, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def test_defaults_give_400k_600k_and_a_200k_boundary_without_a_config(self) -> None:
        policy = flow_launch.context_policy(self.root, self.config)
        small, large = flow_launch.plan(policy, "small"), flow_launch.plan(policy, "large")
        self.assertEqual((400_000, 600_000), (small["window_tokens"], large["window_tokens"]))
        self.assertEqual(200_000, small["compact_at_boundary_above"])
        self.assertEqual({"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "600000"}, large["tools"]["claude-code"]["env"])
        self.assertEqual(["-c", "model_auto_compact_token_limit=600000"], large["tools"]["codex"]["args"])
        self.assertEqual("UNKNOWN", large["tools"]["opencode"]["state"])
        self.assertEqual("UNKNOWN", large["tools"]["pi"]["state"])

    def test_project_values_override_and_null_follows_the_host(self) -> None:
        flow_config.set_values(self.config, ["context.large_task_window_tokens=500000"])
        self.assertEqual(500_000, flow_launch.plan(flow_launch.context_policy(self.root, self.config),
                                                   "large")["window_tokens"])
        flow_config.set_values(self.config, ["context.safety_window_tokens=null",
                                             "context.compact_after_task_tokens=null"])
        small = flow_launch.plan(flow_launch.context_policy(self.root, self.config), "small")
        self.assertIsNone(small["window_tokens"])
        self.assertEqual({"state": "HOST_DEFAULT"}, small["tools"]["claude-code"])
        done = run("--config", str(self.config), "window", "--tool", "claude-code", "--apply", cwd=self.root,
                   env=self.env)
        self.assertEqual(("", 0), (done.stdout, done.returncode))

    def test_an_early_v2_file_without_the_large_key_reads_as_host_policy(self) -> None:
        document = json.loads(json.dumps(flow_config.DEFAULT))
        document["context"] = {"compact_after_task_tokens": None, "safety_window_tokens": None}
        self.config.parent.mkdir(parents=True)
        self.config.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual("V2", flow_config.load(self.config)[0])
        self.assertIsNone(flow_launch.plan(flow_launch.context_policy(self.root, self.config), "large")["window_tokens"])

    def test_an_invalid_config_is_refused_not_replaced_by_defaults(self) -> None:
        self.config.parent.mkdir(parents=True)
        self.config.write_text("{not json", encoding="utf-8")
        done = run("--config", str(self.config), "window", cwd=self.root, env=self.env)
        self.assertEqual(2, done.returncode)
        self.assertIn("LAUNCH_NOT_SET", done.stderr)

    def test_apply_prints_an_export_for_env_tools_and_nothing_for_argument_tools(self) -> None:
        done = run("--config", str(self.config), "window", "--task-size", "large", "--tool", "claude", "--apply",
                   cwd=self.root, env=self.env)
        self.assertEqual("export CLAUDE_CODE_AUTO_COMPACT_WINDOW=600000\n", done.stdout)
        codex = run("--config", str(self.config), "window", "--tool", "codex", "--apply", cwd=self.root, env=self.env)
        self.assertEqual(("", 0), (codex.stdout, codex.returncode))
        self.assertIn("flow_launch.py run", codex.stderr)
        inside = run("--config", str(self.config), "window", "--tool", "claude-code", "--apply", cwd=self.root,
                     env={**self.env, "CLAUDECODE": "1"})
        self.assertIn("next launch", inside.stderr)
        self.assertEqual(2, run("window", "--apply", cwd=self.root, env=self.env).returncode)

    def test_run_sets_the_environment_for_claude_and_keeps_the_users_value(self) -> None:
        fake = self.fake_cli("claude")
        done = run("--config", str(self.config), "run", "--task-size", "large", "--", str(fake), "-p", "hi",
                   cwd=self.root, env=self.env)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ARGS:-p hi", done.stdout)
        self.assertIn("WINDOW:600000", done.stdout)
        kept = run("--config", str(self.config), "run", "--task-size", "large", "--", str(fake), cwd=self.root,
                   env={**self.env, "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "300000"})
        self.assertIn("WINDOW:300000", kept.stdout)
        self.assertIn("kept CLAUDE_CODE_AUTO_COMPACT_WINDOW", kept.stderr)

    def test_run_starts_the_tool_in_the_project_it_read_the_config_from(self) -> None:
        fake = self.fake_cli("claude")
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        done = subprocess.run([sys.executable, str(LAUNCH), "--cwd", str(self.root), "run", "--", str(fake)],
                              capture_output=True, text=True, env=self.env, cwd=elsewhere, check=False)
        self.assertIn(f"CWD:{os.path.realpath(self.root)}", done.stdout)

    def test_run_inserts_the_codex_override_after_the_program(self) -> None:
        fake = self.fake_cli("codex")
        done = run("--config", str(self.config), "run", "--", str(fake), "exec", "task", cwd=self.root, env=self.env)
        self.assertIn("ARGS:-c model_auto_compact_token_limit=400000 exec task", done.stdout)
        other = self.fake_cli("opencode")
        unchanged = run("--config", str(self.config), "run", "--", str(other), "run", cwd=self.root, env=self.env)
        self.assertIn("ARGS:run", unchanged.stdout)
        self.assertIn("compact at a task boundary", unchanged.stderr)

    def test_launcher_and_adapter_manifests_agree(self) -> None:
        for tool, entry in flow_launch.TOOLS.items():
            manifest = json.loads((ROOT / "adapters" / tool / "manifest.json").read_text(encoding="utf-8"))
            with self.subTest(tool=tool):
                if entry is None:
                    self.assertTrue(manifest["compaction"] is None or manifest["compaction"].startswith("UNKNOWN"),
                                    manifest["compaction"])
                else:
                    setting = entry["env"] or entry["args"][-1].split("=")[0]
                    self.assertIn(setting, manifest["compaction"])

    def test_schema_defaults_match_the_reference_validator(self) -> None:
        schema = json.loads((ROOT / "schemas" / "flow.schema.json").read_text(encoding="utf-8"))
        context = schema["properties"]["context"]["properties"]
        self.assertEqual(flow_config.DEFAULT["context"], {key: value["default"] for key, value in context.items()})


if __name__ == "__main__":
    unittest.main()
