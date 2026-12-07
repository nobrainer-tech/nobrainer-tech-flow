"""CI context the team process document must keep, or refuse to run locally."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "nobrainer-context" / "scripts" / "process_doc.py"

WORKFLOW = """on: pull_request
env:
  SUITE_STRICT: "1"
jobs:
  a:
    env:
      ARCHIVE_ACCEPTANCE: "1"
    steps:
      - name: Archive suite
        run: python3 -m unittest tests.test_archive
      - name: Secret env
        env:
          TOKEN: ${{ secrets.TOKEN }}
        run: npm run lint
      - name: Push only
        if: github.event_name == 'push'
        run: make release-check
      - name: Commented
        run: |
          cd pkg # enter the package
          npm test
      - name: Single quoted
        run: 'python3 -m pytest -k ''not slow'''
      - name: Double quoted
        run: "python3 -m pytest -k \\"not slow\\""
      - name: Backticks
        run: python3 -m pytest --basetemp `mktemp -d`
      - run: |
          npm run typecheck
        working-directory: web
  b:
    if: github.event_name == 'push'
    steps:
      - run: make deploy-check
"""


ORDER_WORKFLOW = """on: pull_request
jobs:
  late-env:
    steps:
      - run: python3 -m unittest tests.test_one
      - run: python3 -m unittest tests.test_two
    env:
      LATE: "1"
  first-keys:
    runs-on: ${{ matrix.os }}
    steps:
      - if: github.event_name == 'push'
        run: python3 -m unittest tests.only_on_push
      - working-directory: web
        run: npm test
      - env:
          FIRST: "1"
        run: python3 -m unittest tests.test_env_first
      - run: python3 -m unittest tests.test_matrix
      - shell: bash -eo pipefail {0}
        run: python3 -m pytest tests/pipefail_check | tee /dev/null
  windows:
    runs-on: windows-latest
    steps:
    - run: python3 -m unittest tests.windows_check
"""

class ProcessCiTests(unittest.TestCase):
    def render(self, layout: dict[str, str]) -> str:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            for rel, text in layout.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)],
                                    capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_only_commands_with_a_known_local_context_enter_the_dod(self) -> None:
        text = self.render({".github/workflows/ci.yml": WORKFLOW})
        dod = text.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
        env = "export SUITE_STRICT=1 ARCHIVE_ACCEPTANCE=1 && "
        self.assertIn(f"`$ {env}python3 -m unittest tests.test_archive`", dod)
        self.assertIn(f"`$ {env}python3 -m pytest -k 'not slow'`", dod)
        self.assertIn(f"`$ {env}cd web && npm run typecheck`", dod)
        for absent in ("npm run lint", "release-check", "deploy-check", "cd pkg", "basetemp", '\\"'):
            self.assertNotIn(absent, dod)
        checks = text.split("## Required checks", 1)[1].split("\n## ", 1)[0]
        for listed in ("npm run lint", "make release-check", "make deploy-check", "cd pkg # enter the package",
                       "--basetemp `mktemp -d`", 'python3 -m pytest -k \\"not slow\\"'):
            self.assertIn(listed, checks)

    def test_yaml_key_order_and_runner_context_are_kept(self) -> None:
        text = self.render({".github/workflows/ci.yml": ORDER_WORKFLOW})
        dod = text.split("## Definition of done", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`$ export LATE=1 && python3 -m unittest tests.test_one`", dod)
        self.assertIn("`$ export LATE=1 && python3 -m unittest tests.test_two`", dod)
        self.assertIn("`$ export FIRST=1 && python3 -m unittest tests.test_env_first`", dod)
        self.assertIn("`$ cd web && npm test`", dod)
        self.assertIn("`$ python3 -m unittest tests.test_matrix`", dod)
        for absent in ("only_on_push", "pipefail_check", "windows_check"):
            self.assertNotIn(absent, dod)
        checks = text.split("## Required checks", 1)[1].split("\n## ", 1)[0]
        for listed in ("only_on_push", "pipefail_check", "windows_check"):
            self.assertIn(listed, checks)

    def test_a_backtick_in_a_step_name_cannot_replace_the_command(self) -> None:
        sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))
        import flow_dod  # noqa: E402
        workflow = "on: pull_request\njobs:\n  a:\n    steps:\n      - name: Run `$ true` first\n" \
                   "        run: python3 -m unittest tests.test_real\n"
        items = flow_dod.parse(self.render({".github/workflows/ci.yml": workflow}))
        self.assertIn("python3 -m unittest tests.test_real", [item["command"] for item in items])
        self.assertNotIn("true", [item["command"] for item in items])

    def test_a_conditional_ci_test_does_not_confirm_a_document_rule(self) -> None:
        text = self.render({
            ".github/workflows/ci.yml": "on: [push, pull_request]\njobs:\n  a:\n    steps:\n"
                                        "      - run: ruff check .\n"
                                        "      - if: github.event_name == 'push'\n        run: pytest\n",
            "CONTRIBUTING.md": "Run `pytest` before you open a pull request.\n",
        })
        self.assertIn("`CONTRIBUTING.md:1` names `pytest`, but CI runs it only when "
                      "`github.event_name == 'push'`", text)

    def test_a_document_command_must_match_ci_in_the_same_directory(self) -> None:
        text = self.render({
            ".github/workflows/ci.yml": "on: pull_request\njobs:\n  a:\n    steps:\n      - run: npm test\n"
                                        "        working-directory: web\n",
            "CONTRIBUTING.md": "Run `npm test` from the repository root.\n",
        })
        self.assertIn("`CONTRIBUTING.md:1` names `npm test`, but CI on pull requests runs other test commands",
                      text)

    def test_continued_document_commands_are_read_whole(self) -> None:
        text = self.render({
            ".github/workflows/ci.yml": "on: pull_request\njobs:\n  a:\n    steps:\n"
                                        "      - run: python3 -m pytest -q tests\n",
            "CONTRIBUTING.md": "```bash\npython3 -m pytest \\\n  -q tests\n```\n",
        })
        self.assertIn("## Contradictions\n\n- None found.", text)

    def test_a_generic_test_folder_is_not_a_unit_level(self) -> None:
        text = self.render({"tests/integration/test_api.py": ""})
        levels = text.split("## Test levels", 1)[1].split("\n## ", 1)[0]
        self.assertIn("integration: `tests/integration/` (found)", levels)
        self.assertIn("tests, level not stated: `tests/` (found)", levels)
        self.assertNotIn("unit:", levels)


if __name__ == "__main__":
    unittest.main()
