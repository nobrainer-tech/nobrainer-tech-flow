"""The standard issue labels (source, type, priority, area) and one PR per area bundle."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import autopilot_bundle  # noqa: E402
import flow_labels  # noqa: E402
import flow_merge  # noqa: E402
import flow_queue  # noqa: E402
from test_flow_autopilot import DOD, AutopilotCase  # noqa: E402


def run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = flow_labels.main(list(args))
    return code, out.getvalue(), err.getvalue()


class LabelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_the_queue_names_items_without_a_source_or_type(self) -> None:
        self.assertEqual("fix", flow_queue.dimension(["type:Fix", "area:web"], "type"))
        self.assertEqual("owner", flow_queue.dimension(["Source/owner"], "source"))
        self.assertIsNone(flow_queue.dimension(["area:web"], "source"))
        issues = self.root / "issues.json"
        issues.write_text(json.dumps([{"number": 1, "title": "One", "labels": [{"name": "prio:P1"}, {"name": "area:web"}],
                                       "createdAt": "2026-12-01", "body": DOD}]), encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            flow_queue.main(["--cwd", str(self.root), "next", "--source", "issues", "--issues-json", str(issues),
                             "--no-claim"])
        self.assertIn("ADD_TYPE: 1", err.getvalue())
        self.assertIn("ADD_SOURCE: 1", err.getvalue())
        self.assertNotIn("ADD_AREA", err.getvalue())

    def test_task_files_carry_type_and_source_lines(self) -> None:
        tasks = self.root / "tasks"
        tasks.mkdir()
        (tasks / "3.md").write_text("# Three\nPRIORITY: P2\nAREA: wiki\nTYPE: docs\nSOURCE: owner\n\n" + DOD,
                                    encoding="utf-8")
        labels = flow_queue.from_files(tasks)[0]["labels"]
        self.assertEqual([], flow_labels.missing(labels))

    def test_areas_follow_the_folder_layout(self) -> None:
        for folder in ("app", "docs", "node_modules/x", ".github", "skills/Billing Flow", "skills/wiki", "_scratch"):
            (self.root / folder).mkdir(parents=True)
        self.assertEqual(["app", "billing-flow", "docs", "wiki"], flow_labels.areas(self.root))

    def test_audit_lists_issues_missing_a_dimension(self) -> None:
        issues = self.root / "issues.json"
        issues.write_text(json.dumps([
            {"number": 1, "title": "Full", "labels": ["source:owner", "type:fix", "prio:P1", "area:web"]},
            {"number": 2, "title": "Bare", "labels": ["P2 - normalny", "bug"]}]), encoding="utf-8")
        code, out, _ = run("--cwd", str(self.root), "audit", "--issues-json", str(issues))
        self.assertEqual(1, code)
        self.assertIn("MISSING source,type,prio,area: #2 Bare", out)
        self.assertNotIn("#1", out)

    def test_audit_asks_for_one_canonical_label_per_dimension(self) -> None:
        self.assertEqual(["source", "type", "prio", "area"],
                         flow_labels.missing(["source:boss", "type:fix", "type:core", "P2", "area:web", "area:app"]))
        self.assertEqual(["area"], flow_labels.missing(["source:owner", "type:fix", "prio:P1", "area:Web App"]))

    def test_sync_writes_only_to_the_origin_repository(self) -> None:
        with mock.patch.object(flow_labels, "origin", return_value="github.com/example/demo"), \
                mock.patch.object(flow_labels, "label_consent", return_value=(True, "")) as consent, \
                mock.patch.object(flow_labels, "gh", return_value=mock.Mock(returncode=0)) as gh:
            code, _, _ = run("--cwd", str(self.root), "sync", "--apply")
        self.assertEqual(0, code)
        self.assertEqual("github.com/example/demo", consent.call_args.args[1])
        self.assertTrue(all(c.args[4:6] == ("--repo", "github.com/example/demo") for c in gh.call_args_list))

    def test_a_blank_field_line_does_not_take_the_next_line(self) -> None:
        tasks = self.root / "tasks"
        tasks.mkdir()
        (tasks / "4.md").write_text("# Four\nSOURCE:\nTYPE: docs\n\n" + DOD, encoding="utf-8")
        labels = flow_queue.from_files(tasks)[0]["labels"]
        self.assertIn("type:docs", labels)
        self.assertFalse(any(label.startswith("source:") for label in labels))

    def test_unbundle_names_task_ids_with_spaces(self) -> None:
        picked = {"next": "1", "bundle": ["fix login", "b"], "source": "files"}
        self.assertEqual(["fix login"], autopilot_bundle.dropped("UNBUNDLE: fix login\nUNBUNDLE: x\n", picked))

    def test_a_dropped_item_record_does_not_block_the_pr(self) -> None:
        import flow_dod  # noqa: PLC0415
        head = "a" * 40
        fingerprint = flow_dod.fingerprint(flow_dod.parse(DOD))
        records = [{"key": "issue-5", "verdict": "PASS", "tree_clean": True, "dod_fingerprint": fingerprint},
                   {"key": "issue-6", "verdict": "FAIL", "tree_clean": True, "dod_fingerprint": fingerprint}]
        facts = {"headRefOid": head, "url": "https://github.com/example/demo/pull/1",
                 "closingIssuesReferences": [{"number": 5}], "body": ""}
        with mock.patch.object(flow_merge, "dod_records", return_value=records), \
                mock.patch.object(flow_merge, "criteria_text", return_value=DOD):
            self.assertIsNone(flow_merge.dod_blocker(self.root, facts))
            facts["closingIssuesReferences"].append({"number": 6})
            self.assertIn("FAIL", flow_merge.dod_blocker(self.root, facts))

    def test_sync_is_a_dry_run_and_needs_the_issues_consent(self) -> None:
        code, out, _ = run("--cwd", str(self.root), "sync", "--areas", "Web App,docs")
        self.assertEqual(0, code)
        for name in ("source:owner", "type:core", "prio:P0", "area:web-app", "area:docs"):
            self.assertIn(f"WOULD_SYNC: {name}", out)
        with mock.patch.object(flow_labels, "origin", return_value="github.com/example/demo"), \
                mock.patch.object(flow_labels, "label_consent", return_value=(False, "no issues consent")), \
                mock.patch.object(flow_labels, "gh") as gh:
            code, _, err = run("--cwd", str(self.root), "sync", "--apply")
        self.assertEqual((2, False), (code, gh.called))
        self.assertIn("LABELS_NOT_SYNCED", err)


def item(number: int, labels: list[str], created: str) -> dict:
    return {"number": number, "title": f"Item {number}", "labels": [{"name": n} for n in labels],
            "createdAt": created, "body": DOD}


class BundleRunnerTests(AutopilotCase):
    ISSUES = [item(5, ["prio:P1", "area:web"], "2026-12-01"), item(6, ["prio:P2", "area:web"], "2026-12-02"),
              item(7, ["prio:P2", "area:docs"], "2026-12-03")]

    def setUp(self) -> None:
        super().setUp()
        import flow_config  # noqa: PLC0415
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=false"])
        self.grant("open_pr")

    def test_one_area_goes_into_one_pr(self) -> None:
        done = self.autopilot("--execute", "--max-items", "1", plan={"5": "commit"}, issues=self.ISSUES)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ITEM 5: READY_TO_MERGE (rounds 1, DoD PASS)", done.stdout)
        agent = next(call for call in self.calls() if "args" in call)
        prompt = agent["args"][agent["args"].index("-p") + 1]
        self.assertIn("issue #6: Item 6", prompt)
        self.assertNotIn("#7", prompt)  # another area stays out
        create = next(c["gh"] for c in self.calls() if c.get("gh", [])[:2] == ["pr", "create"])
        body = create[create.index("--body") + 1]
        self.assertIn("Fixes #5\nFixes #6", body)
        items = self.state()["items"]
        self.assertEqual(("READY_TO_MERGE", "5"), (items["6"]["state"], items["6"]["lead"]))
        self.assertEqual(["6"], items["5"]["bundle"])

    def test_an_item_the_agent_leaves_out_is_released(self) -> None:
        env = dict(self.env, FAKE_UNBUNDLE="6")
        self.env = env
        done = self.autopilot("--execute", "--max-items", "1", plan={"5": "commit"}, issues=self.ISSUES)
        self.assertEqual(0, done.returncode, done.stderr)
        create = next(c["gh"] for c in self.calls() if c.get("gh", [])[:2] == ["pr", "create"])
        self.assertNotIn("Fixes #6", create[create.index("--body") + 1])
        items = self.state()["items"]
        self.assertEqual("RELEASED", items["6"]["state"])
        self.assertNotIn("lead", items["6"])
        self.assertEqual([], items["5"]["bundle"])

    def test_bundle_zero_keeps_one_item_per_pr(self) -> None:
        done = self.autopilot("--execute", "--max-items", "1", "--bundle", "0", plan={"5": "commit"},
                              issues=self.ISSUES)
        self.assertEqual(0, done.returncode, done.stderr)
        create = next(c["gh"] for c in self.calls() if c.get("gh", [])[:2] == ["pr", "create"])
        self.assertNotIn("Fixes #6", create[create.index("--body") + 1])
        self.assertNotIn("6", self.state()["items"])


if __name__ == "__main__":
    unittest.main()
