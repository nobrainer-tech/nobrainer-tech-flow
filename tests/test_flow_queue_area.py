"""Priority and area on every item, and bundling ready items of one area into one PR."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))

import flow_config  # noqa: E402
import flow_queue  # noqa: E402

DOD = "## DoD\n- [ ] works `$ true`\n"


def issue(number: int, labels: list[str], created: str, body: str = DOD) -> dict:
    return {"number": number, "title": f"Item {number}", "labels": [{"name": n} for n in labels],
            "createdAt": created, "body": body}


class AreaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        self.issues = Path(self.tmp.name) / "issues.json"

    def next(self, items: list[dict], *extra: str) -> tuple[int, dict | None, str]:
        self.issues.write_text(json.dumps(items), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = flow_queue.main(["--cwd", str(self.repo), "next", "--source", "issues",
                                    "--issues-json", str(self.issues), *extra])
        line = out.getvalue().strip().splitlines()[-1] if out.getvalue().strip() else ""
        return code, (json.loads(line) if line.startswith("{") else None), err.getvalue()

    def test_area_comes_from_labels_and_task_files(self) -> None:
        self.assertEqual("billing", flow_queue.area(["P1", "Area: Billing"]))
        self.assertEqual("docs", flow_queue.area(["area/docs"]))
        self.assertIsNone(flow_queue.area(["P1", "bug"]))
        self.assertEqual([0, 2, 1, 9], [flow_queue.priority([x]) for x in ("prio:P0", "Priority: P2", "priority: high", "bug")])
        tasks = self.repo / "tasks"
        tasks.mkdir()
        (tasks / "7.md").write_text("# Seven\nPRIORITY: P2\nAREA: wiki\n\n" + DOD, encoding="utf-8")
        self.assertIn("area:wiki", flow_queue.from_files(tasks)[0]["labels"])

    def test_a_bundle_holds_ready_items_of_the_same_area_only(self) -> None:
        items = [issue(1, ["P1", "area:billing"], "2026-12-01"), issue(2, ["P2", "area:billing"], "2026-12-02"),
                 issue(3, ["P0", "area:docs"], "2026-12-03"), issue(4, ["P3", "area:billing", "blocked"], "2026-12-01"),
                 issue(5, ["P1", "area:billing"], "2026-12-04", body="no dod"),
                 issue(6, ["P3", "area:billing"], "2026-12-05")]
        code, result, _ = self.next(items, "--no-claim", "--bundle", "5")
        self.assertEqual((0, "3", "docs"), (code, result["next"], result["area"]))
        self.assertNotIn("bundle", result)  # nothing else in docs
        items[2]["labels"].append({"name": "in-progress"})
        _, result, _ = self.next(items, "--no-claim", "--bundle", "1")
        self.assertEqual(("1", ["2"]), (result["next"], result["bundle"]))
        _, result, _ = self.next(items, "--no-claim")
        self.assertEqual(["2", "6"], result["bundle"])  # one area at a time by default
        self.assertEqual({"2": "Item 2", "6": "Item 6"}, result["bundle_titles"])
        _, result, _ = self.next(items, "--no-claim", "--bundle", "0")
        self.assertNotIn("bundle", result)

    def test_items_without_an_area_are_named_and_never_bundled(self) -> None:
        items = [issue(1, ["P1"], "2026-12-01"), issue(2, [], "2026-12-02")]
        _, result, err = self.next(items, "--no-claim", "--bundle", "3")
        self.assertEqual(("1", None), (result["next"], result["area"]))
        self.assertNotIn("bundle", result)
        self.assertIn("ADD_AREA: 1", err)
        _, _, err = self.next([issue(2, ["area:docs"], "2026-12-02")], "--no-claim")
        self.assertIn("ADD_PRIORITY: 2", err)

    def test_the_bundle_is_claimed_with_the_item(self) -> None:
        items = [issue(1, ["P1", "area:billing"], "2026-12-01"), issue(2, ["P2", "area:billing"], "2026-12-02"),
                 issue(3, ["P2", "area:billing"], "2026-12-03")]
        _, result, _ = self.next(items, "--bundle", "1")
        self.assertEqual(["2"], result["bundle"])
        claims = flow_queue.read_claims(flow_config.state_dir(self.repo) / "queue")
        self.assertEqual({"1", "2"}, set(claims))
        _, result, _ = self.next(items)
        self.assertEqual("3", result["next"])

    def test_a_failed_bundle_label_takes_back_the_labels_it_added(self) -> None:
        items = [issue(1, ["P1", "area:billing"], "2026-12-01"), issue(2, ["P2", "area:billing"], "2026-12-02")]
        calls = []

        def gh(command, **kwargs):
            calls.append(command)
            failed = command[:3] == ["gh", "issue", "edit"] and command[3] == "2" and "--add-label" in command
            return subprocess.CompletedProcess(command, 1 if failed else 0, "", "boom" if failed else "")

        with mock.patch.object(flow_queue, "label_consent", return_value=(True, "")), \
                mock.patch.object(flow_queue.subprocess, "run", side_effect=gh):
            code, result, err = self.next(items, "--bundle", "1", "--claim-label", "in-progress")
        self.assertEqual((2, None), (code, result))
        self.assertIn("CLAIM_LABEL_FAILED", err)
        self.assertIn(["gh", "issue", "edit", "1", "--remove-label", "in-progress"], calls)
        self.assertEqual({}, flow_queue.read_claims(flow_config.state_dir(self.repo) / "queue"))


if __name__ == "__main__":
    unittest.main()
