"""The team process document of nobrainer-context: sourced rules, questions, approval, Flow DoD."""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "nobrainer-context" / "scripts" / "process_doc.py"
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))
import flow_dod  # noqa: E402

WORKFLOW = """name: CI
on:
  pull_request:
  push:
    branches: [main]
jobs:
  python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Install
        run: pip install -r requirements.txt
      - name: Lint and test
        run: |
          ruff check .
          python3 -m pytest \\
            -q tests
      - name: Coverage gate
        run: python3 tools/gate.py --base "${{ github.base_ref }}"
  web:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: web
    steps:
      - name: Web tests
        run: npm test
"""
CONTRIBUTING = """# Contributing

Run the tests before you open a pull request:

```bash
python3 -m unittest discover -s tests
```
"""
PASSING_CI = """on: [pull_request]
jobs:
  test:
    steps:
      - name: Unit tests
        run: python3 -m unittest discover -s tests
"""


def run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), "--date", "2026-12-07", *args],
                          capture_output=True, text=True, check=False)


def files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


class ProcessDocTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()

    def repo(self, name: str, layout: dict[str, str]) -> Path:
        root = self.base / name
        for rel, text in layout.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        root.mkdir(exist_ok=True)
        return root

    def full_repo(self) -> Path:
        return self.repo("full", {
            ".github/workflows/ci.yml": WORKFLOW,
            ".github/PULL_REQUEST_TEMPLATE.md": "## What changed\n",
            "CODEOWNERS": "* @team/core\n",
            "CONTRIBUTING.md": CONTRIBUTING,
            "tests/test_app.py": "",
            "web/package.json": "{}\n",
        })

    def test_every_rule_cites_the_line_it_came_from(self) -> None:
        root = self.full_repo()
        result = run(root)
        self.assertEqual(result.returncode, 0, result.stderr)
        text = result.stdout
        dod = text.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
        for command, source in re.findall(r"`\$ ([^`]+)` \(found: `([^`]+)`\)", dod):
            path, line = source.rsplit(":", 1)
            cited = (root / path).read_text(encoding="utf-8").splitlines()[int(line) - 1]
            self.assertIn(command.split(" && ")[-1].split()[0], cited)
        self.assertIn("`$ ruff check .`", dod)
        self.assertIn("`$ python3 -m pytest -q tests` (found: `.github/workflows/ci.yml:16`)", dod)
        self.assertIn("`$ cd web && npm test` (found: `.github/workflows/ci.yml:27`)", dod)
        self.assertNotIn("pip install", dod)  # setup is not a check
        self.assertNotIn("${{", dod)  # a CI-only value cannot run locally
        self.assertIn('Runs only in CI: `python3 tools/gate.py --base "${{ github.base_ref }}"`', text)
        self.assertIn("(found: `.github/PULL_REQUEST_TEMPLATE.md`)", dod)
        self.assertIn("Code owners are named in `CODEOWNERS` (found)", text)
        self.assertNotIn("## Proposal", text)
        self.assertRegex(result.stderr, r"PREVIEW_SHA256: [0-9a-f]{64}")

    def test_disagreeing_sources_are_reported_not_chosen(self) -> None:
        text = run(self.full_repo()).stdout
        contradictions = text.split("## Contradictions", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`CONTRIBUTING.md:6` names `python3 -m unittest discover -s tests`", contradictions)
        self.assertIn("`.github/workflows/ci.yml:16`", contradictions)
        self.assertIn("Which one is the team's rule?", contradictions)

    def test_empty_repository_gets_questions_and_a_marked_proposal(self) -> None:
        text = run(self.repo("empty", {"README.md": "# App\n"})).stdout
        dod = text.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("`$ ", dod)
        self.assertNotIn("(found", text)
        questions = text.split("## Questions for the team", 1)[1].split("\n## ", 1)[0]
        self.assertGreaterEqual(len(re.findall(r"^\d+\. ", questions, re.M)), 4)
        self.assertIn("## Proposal (not found in this repository)", text)
        self.assertIn("It is not a rule\nuntil the team says so.", text)
        self.assertEqual([i["command"] for i in flow_dod.parse(text) if i["command"]], [])

    def test_nothing_is_written_before_approval_and_the_write_is_read_back(self) -> None:
        root = self.full_repo()
        before = files(root)
        preview = run(root)
        self.assertEqual(files(root), before)
        approved = re.search(r"PREVIEW_SHA256: (\w+)", preview.stderr).group(1)
        self.assertEqual(approved, hashlib.sha256(preview.stdout.encode()).hexdigest())
        stale = run(root, "--write", "docs/PROCESS.md", "--expect-sha", "0" * 64)
        self.assertEqual(stale.returncode, 2)
        self.assertIn("the preview changed", stale.stderr)
        outside = run(root, "--write", "../PROCESS.md", "--expect-sha", approved)
        self.assertEqual(outside.returncode, 2)
        self.assertEqual(files(root), before)
        written = run(root, "--write", "docs/PROCESS.md", "--expect-sha", approved)
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertIn(f"READBACK: MATCH {approved}", written.stdout)
        self.assertEqual((root / "docs" / "PROCESS.md").read_text(encoding="utf-8"), preview.stdout)
        again = run(root, "--write", "docs/PROCESS.md", "--expect-sha", approved)
        self.assertEqual(again.returncode, 2)
        self.assertIn("pass --replace", again.stderr)

    def test_flow_dod_runs_the_documented_commands(self) -> None:
        root = self.repo("passing", {
            ".github/workflows/ci.yml": PASSING_CI,
            "tests/test_ok.py": "import unittest\n\nclass Ok(unittest.TestCase):\n"
                                "    def test_ok(self):\n        self.assertTrue(True)\n",
        })
        text = run(root).stdout
        items = flow_dod.parse(text)
        self.assertEqual([i["command"] for i in items], ["python3 -m unittest discover -s tests"])
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        result = flow_dod.check(root, "process", text, True, 120, allow_dirty=True)
        self.assertEqual(result["verdict"], "PASS", result["items"])


    def dod_of(self, name: str, layout: dict[str, str]) -> tuple[str, str]:
        text = run(self.repo(name, layout)).stdout
        return text.split("## Definition of done", 1)[1].split("\n## ", 1)[0], text

    def test_triggers_come_from_the_top_level_on_declaration(self) -> None:
        inputs = "".join(f"      input{n}:\n        type: string\n" for n in range(25))
        dod, _ = self.dod_of("triggers", {
            ".github/workflows/push.yml": "# not a pull_request workflow\non:\n  push:\njobs:\n  a:\n"
                                          "    steps:\n      - run: make release-check\n",
            ".github/workflows/pr.yml": f"on:\n  workflow_dispatch:\n    inputs:\n{inputs}  pull_request:\n"
                                        "jobs:\n  a:\n    steps:\n      - run: ruff check .\n",
        })
        self.assertIn("`$ ruff check .`", dod)
        self.assertNotIn("release-check", dod)

    def test_directories_chains_and_blocks_keep_what_ci_runs(self) -> None:
        dod, text = self.dod_of("shapes", {".github/workflows/ci.yml": """on: pull_request
defaults:
  run:
    working-directory: web
jobs:
  a:
    steps:
      - name: Root default
        run: npm test
      - name: Quoted
        working-directory: 'web app'
        run: npm run lint
      - name: Chain
        run: cd api && CI=1 npm test
      - name: Folded
        run: >
          python3 -m unittest discover
          -s tests
      - name: Stateful
        run: |
          cd pkg
          npm test
      - name: Script
        run: |
          if [ -f x ]; then
            npm test
          fi
"""})
        self.assertIn("`$ cd web && npm test`", dod)
        self.assertIn("`$ cd 'web app' && npm run lint`", dod)
        self.assertIn("`$ cd web && cd api && CI=1 npm test`", dod)
        self.assertIn("`$ cd web && python3 -m unittest discover -s tests`", dod)
        self.assertIn("`$ cd web && cd pkg && npm test`", dod)
        self.assertNotIn("-s tests` (found: `.github/workflows/ci.yml:19`)", dod)
        self.assertNotIn("if [", dod)
        self.assertIn("Runs only in CI: `if [ -f x ]; then ... (3-line script)`", text)

    def test_agent_instructions_supply_the_dod_when_there_is_no_ci(self) -> None:
        dod, _ = self.dod_of("instructions", {
            "AGENTS.md": "# Rules\n\nRun `python3 -m unittest discover -s tests` before you finish.\n",
        })
        self.assertIn("`$ python3 -m unittest discover -s tests` (inferred: `AGENTS.md:3`)", dod)

    def test_ci_without_tests_still_reports_a_documented_test_rule(self) -> None:
        _, text = self.dod_of("lint-only", {
            ".github/workflows/ci.yml": "on: pull_request\njobs:\n  a:\n    steps:\n      - run: ruff check .\n",
            "CONTRIBUTING.md": "Run `pytest` before a pull request.\n",
        })
        self.assertIn("`CONTRIBUTING.md:1` names `pytest`, but CI on pull requests runs no test command "
                      "(`.github/workflows/ci.yml:5`)", text)

    def test_a_branch_name_alone_is_not_a_pull_request_rule(self) -> None:
        _, text = self.dod_of("branch", {"README.md": "# App\n"})
        self.assertNotIn("through pull requests", text)
        self.assertIn("How does a change reach the main branch", text)


if __name__ == "__main__":
    unittest.main()
