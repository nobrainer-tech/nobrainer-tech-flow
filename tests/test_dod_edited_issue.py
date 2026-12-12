"""The DoD of an issue a workflow or bot opened: trusted only when someone with write
access saved its body last (GraphQL `editor`), so a routine-filed issue can reach a PASS."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "nobrainer-tech-flow" / "scripts"))

import flow_dod  # noqa: E402


class EditedBotIssueTests(unittest.TestCase):
    def gh(self, editor: str | None, writers: tuple[str, ...] = ("maintainer",)):
        def fake(argv, **kwargs):
            if argv[-1].endswith("/permission"):
                login = argv[-1].split("/")[-2]
                return subprocess.CompletedProcess(argv, 0, json.dumps(
                    {"permission": "write" if login in writers else "none"}), "")
            if argv[:3] == ["gh", "api", "graphql"]:
                issue = {"body": "## DoD\n- [ ] ok `$ true`", "editor": {"login": editor} if editor else None}
                return subprocess.CompletedProcess(argv, 0, json.dumps({"data": {"repository": {"issue": issue}}}), "")
            body = {"body": "## DoD\n- [ ] ok `$ true`", "author_association": "NONE",
                    "user": {"login": "github-actions[bot]"}}
            return subprocess.CompletedProcess(argv, 0, json.dumps(body), "")
        return mock.patch.object(flow_dod.subprocess, "run", side_effect=fake)

    def test_a_writer_saving_the_body_last_makes_it_trusted(self) -> None:
        with self.gh("maintainer"):
            self.assertEqual(flow_dod.issue_source(Path(tempfile.gettempdir()), 7), ("## DoD\n- [ ] ok `$ true`", True))

    def test_the_bot_editing_last_or_no_edit_keeps_it_untrusted(self) -> None:
        for editor in ("github-actions", None, "outsider"):
            with self.subTest(editor=editor), self.gh(editor):
                self.assertFalse(flow_dod.issue_source(Path(tempfile.gettempdir()), 7)[1])

    def test_a_failed_graphql_read_keeps_it_untrusted(self) -> None:
        failed = subprocess.CompletedProcess([], 1, "", "HTTP 502")
        with mock.patch.object(flow_dod.subprocess, "run", side_effect=lambda argv, **kw: failed if "graphql" in argv
                               else subprocess.CompletedProcess(argv, 0, json.dumps(
                                   {"body": "b", "author_association": "NONE", "user": {"login": "bot"}}), "")):
            self.assertEqual(flow_dod.issue_source(Path(tempfile.gettempdir()), 7), ("b", False))


if __name__ == "__main__":
    unittest.main()
