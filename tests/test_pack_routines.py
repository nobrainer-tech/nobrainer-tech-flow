"""Routine kinds a role pack registers: installed for an agent only, disabled, never doubled."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also as `python3 -m unittest tests.<module>`

from test_flow_routines import PROJECT, ROUTINES, RUN, RoutineCase  # noqa: E402

sys.path.insert(0, str(ROUTINES.parent))
import flow_packs  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "packs"


class PackRoutineTests(RoutineCase):
    def setUp(self) -> None:
        super().setUp()
        self.env["NOBRAINER_FLOW_PACK_PATH"] = str(FIXTURE)

    def test_a_pack_routine_installs_disabled_and_a_second_install_says_exists(self) -> None:
        self.grant()
        done = self.routines("apply", "--target", "claude-code", "--kind", "qa-smoke")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ROUTINE qa-smoke -> claude-code: APPLIED", done.stdout)
        line = self.crontab.read_text(encoding="utf-8").strip()
        self.assertTrue(line.startswith("# 37 7 * * * cd "), line)
        self.assertIn("qa-smoke --agent claude-code", line)
        self.assertTrue(line.endswith(f"# flow-routine: qa-smoke {PROJECT}"))
        self.assertIn(f"NOBRAINER_FLOW_PACK_PATH={FIXTURE}", line)
        fake = self.bin_dir / "claude"
        fake.write_text("#!/bin/sh\nprintf 'ARGS:%s\\n' \"$*\"\n", encoding="utf-8")
        fake.chmod(0o755)
        env = {key: value for key, value in self.env.items() if key != "NOBRAINER_FLOW_PACK_PATH"}
        enabled = line.removeprefix("# ").split(" ", 5)[5]  # what cron runs once the user removes the #
        subprocess.run(["sh", "-c", enabled], env=env, check=True)
        log = (self.repo / ".nobrainer" / "routines" / "qa-smoke.log").read_text(encoding="utf-8")
        self.assertIn("example QA pack's smoke routine", log)
        again = self.routines("apply", "--target", "claude-code", "--kind", "qa-smoke")
        self.assertIn("ROUTINE qa-smoke -> claude-code: EXISTS", again.stdout)
        self.assertEqual(1, len(self.crontab.read_text(encoding="utf-8").splitlines()))

    def test_all_lists_the_pack_kind_and_skips_it_where_no_agent_runs(self) -> None:
        plan = self.routines("plan", "--target", "github")
        self.assertEqual(0, plan.returncode, plan.stderr)
        self.assertIn("ROUTINE qa-smoke -> github: SKIPPED", plan.stdout)
        self.assertIn("ROUTINE pr-review -> github: NEW", plan.stdout)
        cron = self.routines("plan", "--target", "cron", "--kind", "qa-smoke")
        self.assertIn("ROUTINE qa-smoke -> cron: SKIPPED", cron.stdout)

    def test_an_unknown_kind_is_refused_and_without_the_pack_qa_smoke_is_unknown(self) -> None:
        refused = self.routines("plan", "--target", "claude-code", "--kind", "qa-other")
        self.assertEqual(2, refused.returncode)
        self.assertIn("--kind must be one of", refused.stderr)
        self.env["NOBRAINER_FLOW_PACK_PATH"] = str(self.repo)
        self.assertEqual(2, self.routines("plan", "--target", "claude-code", "--kind", "qa-smoke").returncode)

    def test_a_run_of_the_pack_routine_gives_the_agent_the_pack_prompt(self) -> None:
        fake = self.bin_dir / "claude"
        fake.write_text("#!/bin/sh\nprintf 'ARGS:%s\\n' \"$*\"\n", encoding="utf-8")
        fake.chmod(0o755)
        done = subprocess.run([sys.executable, str(RUN), "qa-smoke", "--agent", "claude-code", "--cwd", str(self.repo)],
                              capture_output=True, text=True, env=self.env, check=False)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("example QA pack's smoke routine", done.stdout)
        self.assertIn("--max-turns", done.stdout)
        self.assertNotIn("nothing open", done.stdout)
        no_agent = subprocess.run([sys.executable, str(RUN), "qa-smoke", "--cwd", str(self.repo)],
                                  capture_output=True, text=True, env=self.env, check=False)
        self.assertEqual(2, no_agent.returncode)
        self.assertIn("runs only with --agent", no_agent.stderr)

    def test_flow_kinds_are_reserved_and_a_kind_two_packs_register_loads_neither(self) -> None:
        extra = Path(self.tmp.name) / "more-packs"
        for name, role, kind in (("pr-pack", "pr", "pr-review"), ("qa-smoke-pack", "qa-smoke", "qa-smoke-nightly"),
                                 ("qa-two-pack", "qa", "qa-smoke-nightly")):
            folder = extra / name
            folder.mkdir(parents=True)
            (folder / "p.md").write_text("x", encoding="utf-8")
            (folder / "flow-pack.json").write_text(json.dumps(
                {"flow_pack": 1, "name": name, "role": role, "routines": [{"kind": kind, "prompt": "p.md"}]}),
                encoding="utf-8")
        self.env["NOBRAINER_FLOW_PACK_PATH"] = str(extra)
        listed = subprocess.run([sys.executable, str(ROUTINES.parent / "flow_packs.py"), "list"],
                                capture_output=True, text=True, env=self.env, check=False)
        report = json.loads(listed.stdout)
        self.assertEqual(report["packs"], [])
        self.assertTrue(any("one of Flow's own kinds" in p for p in report["problems"]), report["problems"])
        self.assertEqual(2, len([p for p in report["problems"] if p.startswith("PACK_CONFLICT")]), report["problems"])
        self.grant()
        self.routines("apply", "--target", "claude-code")
        lines = self.crontab.read_text(encoding="utf-8").splitlines()
        self.assertEqual([1, 0], [sum(f"flow-routine: {k} " in line for line in lines) for k in ("pr-review", "qa-smoke")])

    def test_a_routine_kind_outside_the_role_or_a_prompt_outside_the_pack_refuses_the_pack(self) -> None:
        extra = Path(self.tmp.name) / "more-packs"
        for name, routines in {"ops-pack": [{"kind": "qa-smoke", "prompt": "p.md"}],
                               "dev-pack": [{"kind": "dev-nightly", "prompt": "../outside.md"}],
                               "biz-pack": [{"kind": "biz-weekly", "prompt": "missing.md"}],
                               "sec-pack": [{"kind": "sec-empty", "prompt": "empty.md"}],
                               "ops-two-pack": [{"kind": "ops-locked", "prompt": "p.md"}]}.items():
            folder = extra / name
            folder.mkdir(parents=True)
            (folder / "p.md").write_text("x", encoding="utf-8")
            (folder / "empty.md").write_text("  \n", encoding="utf-8")
            role = name.split("-")[0]
            (folder / "flow-pack.json").write_text(json.dumps(
                {"flow_pack": 1, "name": name, "role": role, "routines": routines}), encoding="utf-8")
        (extra / "outside.md").write_text("x", encoding="utf-8")
        self.env["NOBRAINER_FLOW_PACK_PATH"] = str(extra)
        listed = subprocess.run([sys.executable, str(ROUTINES.parent / "flow_packs.py"), "list"],
                                capture_output=True, text=True, env=self.env, check=False)
        report = json.loads(listed.stdout)
        self.assertEqual([p["name"] for p in report["packs"]], ["ops-two-pack"])
        self.assertEqual(4, len([p for p in report["problems"] if "routine" in p]), report["problems"])
        real_read = Path.read_text

        def read(path: Path, *args, **kwargs) -> str:  # a prompt this user may not read
            if path.parent.name == "ops-two-pack" and path.name == "p.md":
                raise PermissionError(13, "Permission denied", str(path))
            return real_read(path, *args, **kwargs)

        with mock.patch.dict(os.environ, {"NOBRAINER_FLOW_PACK_PATH": str(extra)}), \
                mock.patch.object(Path, "read_text", read):
            packs, problems = flow_packs.discover()
        self.assertEqual((packs, len([p for p in problems if "ops-two-pack" in p])), ([], 1))
        shutil.rmtree(extra)


if __name__ == "__main__":
    unittest.main()
