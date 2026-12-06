"""Review findings on the safety and consent gates: each case failed before its fix."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_dod  # noqa: E402
import flow_evidence  # noqa: E402
import flow_gates  # noqa: E402
import flow_queue  # noqa: E402
import flow_targets  # noqa: E402

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *IDENTITY, *args], check=True, capture_output=True,
                          text=True).stdout


class GateCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.origin = base / "owner" / "repo.git"
        self.origin.parent.mkdir()
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(self.repo, "add", "app.py")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "remote", "add", "origin", str(self.origin))
        git(self.repo, "push", "-q", "-u", "origin", "main")
        env = mock.patch.dict(os.environ, {"NOBRAINER_CONSENT_DIR": str(base / "consents")})
        env.start()
        self.addCleanup(env.stop)
        self.project = consent_store.project_identity(self.repo)

    def v2(self, *assignments: str) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), ["init.state=ready", *assignments])
        flow_config.exclude_state(self.repo)

    def grant(self, scope: str, target: str, base: str | None = None) -> None:
        consent_store.grant(self.project, scope, "allow", target, base, "user-message", "yes, go ahead", "user")


class DodTrustTests(GateCase):  # finding 1
    def gh(self, association: str, permission: str):
        def fake(argv, **kwargs):
            if argv[-1].endswith("/permission"):
                return subprocess.CompletedProcess(argv, 0, json.dumps({"permission": permission}), "")
            body = {"body": "## DoD\n- [ ] ok `$ true`", "author_association": association, "user": {"login": "dev"}}
            return subprocess.CompletedProcess(argv, 0, json.dumps(body), "")
        return mock.patch.object(flow_dod.subprocess, "run", side_effect=fake)

    def test_a_read_only_member_is_not_trusted(self) -> None:
        with self.gh("MEMBER", "read"):
            self.assertFalse(flow_dod.issue_source(self.repo, 4)[1])
        with self.gh("MEMBER", "write"):
            self.assertTrue(flow_dod.issue_source(self.repo, 4)[1])
        with self.gh("NONE", "admin"):
            self.assertFalse(flow_dod.issue_source(self.repo, 4)[1])


class ConsentLockTests(GateCase):  # finding 3
    def test_a_grant_cannot_bring_back_a_concurrent_revoke(self) -> None:
        self.grant("delete", "owner/repo")
        original = consent_store.read_records
        started = threading.Event()

        def slow_read(project):
            records = original(project)
            started.set()
            time.sleep(0.3)  # the revoke below runs now
            return records

        with mock.patch.object(consent_store, "read_records", side_effect=slow_read):
            granting = threading.Thread(target=self.grant, args=("issues", "owner/repo"))
            granting.start()
            started.wait(5)
        consent_store.revoke(self.project, "delete")
        granting.join()
        records = consent_store.read_records(self.project)
        self.assertIn("issues", records)
        self.assertNotIn("delete", records)


class MergeBaseTests(GateCase):  # finding 4
    def test_merge_consent_is_checked_against_the_prs_own_base(self) -> None:
        self.v2("pr.auto_merge=false")  # consent decides only when auto-merge is off
        self.grant("auto_merge", "owner/repo", "main")
        release = json.dumps({"baseRefName": "release", "url": "https://github.com/owner/repo/pull/5"})
        main = json.dumps({"baseRefName": "main", "url": "https://github.com/owner/repo/pull/6"})
        with mock.patch.object(flow_targets, "run", side_effect=lambda cwd, *a, **k: release if a[:3] == (
                "gh", "pr", "view") else flow_gates._run(cwd, *a)):
            self.assertIn("--base-branch release", flow_gates.consent_gate("gh pr merge 5 --squash", str(self.repo)))
        with mock.patch.object(flow_targets, "run", side_effect=lambda cwd, *a, **k: main if a[:3] == (
                "gh", "pr", "view") else flow_gates._run(cwd, *a)):
            self.assertIsNone(flow_gates.consent_gate("gh pr merge 6 --squash --match-head-commit abc", str(self.repo)))

    def test_a_repository_named_before_the_subcommand_is_the_one_checked(self) -> None:
        self.v2("pr.auto_merge=false")  # consent decides only when auto-merge is off
        self.grant("auto_merge", "owner/repo", "main")

        def view(cwd, *args, **kwargs):
            if args[:3] != ("gh", "pr", "view"):
                return flow_gates._run(cwd, *args)
            other = any(arg.endswith("other/repo") for arg in args)
            return json.dumps({"baseRefName": "main",
                               "url": f"https://github.com/{'other/repo' if other else 'owner/repo'}/pull/5"})

        with mock.patch.object(flow_targets, "run", side_effect=view):
            for command in ("gh -R other/repo pr merge 5 --squash", "gh --repo=other/repo pr merge 5",
                            "GH_REPO=other/repo gh pr merge 5 --squash"):
                self.assertIn("other/repo", flow_gates.consent_gate(command, str(self.repo)) or "", command)
            self.assertIsNone(flow_gates.consent_gate("gh -R owner/repo pr merge 5 --squash --match-head-commit abc",
                                                      str(self.repo)))


    def test_github_target_follows_environment_and_checkout_selection(self) -> None:
        cwd = str(self.repo)
        command = "gh issue create"
        with mock.patch.dict(os.environ, {"GH_REPO": "github.com/team/tools", "GH_HOST": "github.com"}):
            self.assertEqual("team/tools", flow_gates.repo_of(command, cwd))
            self.assertEqual("team/other", flow_gates.repo_of(f"{command} -R team/other", cwd))
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
                flow_gates, "_run", return_value="https://github.company.example/team/tools") as resolve:
            self.assertEqual("github.company.example/team/tools", flow_gates.repo_of(command, cwd))
            resolve.assert_called_once_with(cwd, "gh", "repo", "view", "--json", "url", "--jq", ".url")


class PushDestinationTests(GateCase):  # finding 5
    def test_a_branch_whose_upstream_is_main_needs_push_base(self) -> None:
        self.v2()
        git(self.repo, "checkout", "-q", "-b", "feature")
        git(self.repo, "config", "branch.feature.remote", "origin")
        git(self.repo, "config", "branch.feature.merge", "refs/heads/main")
        self.assertIn("push_base", flow_gates.consent_gate("git push", str(self.repo)))
        git(self.repo, "config", "push.default", "current")
        self.assertIsNone(flow_gates.consent_gate("git push", str(self.repo)))
        self.assertIn("push_base", flow_gates.consent_gate("git push --all", str(self.repo)))

    def test_command_level_config_decides_the_destination(self) -> None:
        self.v2("project.base_branch=main")
        git(self.repo, "config", "push.default", "upstream")
        git(self.repo, "config", "branch.main.merge", "refs/heads/topic")
        self.assertIsNone(flow_gates.consent_gate("git push", str(self.repo)))  # to topic
        self.assertIn("push_base", flow_gates.consent_gate("git -c push.default=current push", str(self.repo)))

    def test_automatic_upstream_setup_pushes_the_current_branch(self) -> None:
        self.v2("project.base_branch=main")
        git(self.repo, "config", "--unset-all", "branch.main.merge")
        git(self.repo, "config", "push.default", "upstream")
        self.assertIsNone(flow_gates.consent_gate("git push", str(self.repo)))  # no upstream: Git refuses
        git(self.repo, "config", "push.autoSetupRemote", "TRUE")
        self.assertIn("push_base", flow_gates.consent_gate("git push", str(self.repo)))
        self.assertIsNone(flow_gates.consent_gate("git -c push.autoSetupRemote=no push", str(self.repo)))

    def test_an_unresolved_push_is_denied_only_with_a_configured_base(self) -> None:
        git(self.repo, "checkout", "-q", "-b", "feature")
        git(self.repo, "config", "--add", "remote.origin.push", "refs/heads/*:refs/heads/*")
        self.v2()
        self.assertIsNone(flow_gates.consent_gate("git push", str(self.repo)))
        self.v2("project.base_branch=main")
        self.assertIn("push_base", flow_gates.consent_gate("git push", str(self.repo)))
        self.assertIsNone(flow_gates.consent_gate("git push origin feature", str(self.repo)))


class CommitAllTests(GateCase):  # finding 6
    def test_commit_all_scans_the_unstaged_tracked_changes(self) -> None:
        (self.repo / "app.py").write_text(f"x = '{KEY}'\n", encoding="utf-8")
        self.assertIsNone(flow_gates.commit_guard("git commit -m x", str(self.repo)))  # nothing staged
        self.assertIn("credential", flow_gates.commit_guard("git commit -am x", str(self.repo)))
        self.assertIn("credential", flow_gates.commit_guard("git commit --all -m x", str(self.repo)))
        self.assertIn("credential", flow_gates.commit_guard("git commit -m x app.py", str(self.repo)))
        (self.repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        self.assertIsNone(flow_gates.commit_guard("git commit -am x", str(self.repo)))


class CommitScopeTests(unittest.TestCase):
    def test_a_signing_key_is_a_value_not_more_flags(self) -> None:
        self.assertEqual((False, []), flow_targets.commit_scope("git commit -S12345a -m signed"))
        self.assertEqual((False, []), flow_targets.commit_scope("git commit -S -m signed"))
        self.assertEqual((True, []), flow_targets.commit_scope("git commit -aS12345a -m signed"))
        self.assertEqual((False, []), flow_targets.commit_scope("git commit -uall -m staged"))
        self.assertEqual((True, []), flow_targets.commit_scope("git commit -auno -m staged"))


class CurlRedactionTests(GateCase):  # finding 7
    def test_curl_user_and_password_are_never_stored(self) -> None:
        command = ["curl", "-s", "-u", "alice:s3cret-pass", "--user=bob:pw2", "-ucarol:pw3", "file:///dev/null"]
        _, entry = flow_evidence.record(self.repo, "curl", [sys.executable, "-c", "pass", *command])
        stored = json.dumps(entry)
        for secret in ("s3cret-pass", "pw2", "pw3"):
            self.assertNotIn(secret, stored)
        shown = flow_evidence.redact(command)
        self.assertEqual(["curl", "-s", "-u", "<redacted>", "--user=<redacted>", "-u<redacted>"], shown[:6])
        self.assertEqual(["git", "push", "-u", "origin"], flow_evidence.redact(["git", "push", "-u", "origin"]))


class QueueLabelConsentTests(GateCase):  # finding 9
    ISSUE = [{"number": 9, "title": "t", "labels": [], "createdAt": "2026-01-01", "body": "## DoD\n- a"}]

    def test_labels_are_written_only_with_the_issues_consent(self) -> None:
        path = Path(self.tmp.name) / "issues.json"
        path.write_text(json.dumps(self.ISSUE), encoding="utf-8")
        calls = []
        real = subprocess.run

        def spy(argv, **kwargs):
            if argv[:3] == ["gh", "repo", "view"]:
                return subprocess.CompletedProcess(argv, 0, "https://github.com/owner/repo", "")
            if argv[0] == "gh":
                calls.append(argv)
                return subprocess.CompletedProcess(argv, 0, "", "")
            return real(argv, **kwargs)

        args = ["--cwd", str(self.repo), "next", "--source", "issues", "--issues-json", str(path),
                "--claim-label", "in-progress"]
        with mock.patch.object(flow_queue.subprocess, "run", side_effect=spy):
            self.assertEqual(0, flow_queue.main(args))
            self.assertEqual(0, flow_queue.main(["--cwd", str(self.repo), "release", "9", "--claim-label", "x"]))
        self.assertEqual([], calls)
        self.grant("issues", "owner/repo")
        with mock.patch.object(flow_queue.subprocess, "run", side_effect=spy):
            self.assertEqual(0, flow_queue.main(args))
        self.assertIn(["gh", "issue", "edit", "9", "--add-label", "in-progress"], calls)


class QuotedTextTests(GateCase):  # finding 16
    def test_quoted_examples_are_text_but_substitutions_run(self) -> None:
        self.v2()
        self.assertIsNone(flow_gates.consent_gate("echo 'step: x; gh issue create -t y'", str(self.repo)))
        self.assertIsNone(flow_gates.consent_gate('echo "then; gh issue create"', str(self.repo)))
        self.assertIn("issues", flow_gates.consent_gate('echo "$(gh issue create -t y)"', str(self.repo)))
        self.assertIn("issues", flow_gates.consent_gate("true && gh issue create -t y", str(self.repo)))

    def test_comments_and_literal_apostrophes_hide_no_command(self) -> None:
        self.v2()
        for command in ("# Don't merge without consent\ngh pr merge 5 --squash",
                        'echo "\'$(true; gh pr merge 5 --squash)\'"',
                        "echo hi # it's fine\ngh pr merge 5"):
            self.assertIn("auto_merge", flow_gates.consent_gate(command, str(self.repo)) or "", command)
        self.assertIsNone(flow_gates.consent_gate("echo '# gh pr merge 5'", str(self.repo)))
        self.assertIsNone(flow_gates.consent_gate("echo x#y; # gh pr merge 5", str(self.repo)))

    def test_comments_in_substitutions_and_here_documents_hide_no_command(self) -> None:
        self.v2()
        for command in ('echo "$(true # don\'t\n)"; gh pr merge 5 --squash',
                        "cat <<'EOF'\nDon't merge\nEOF\ngh pr merge 5 --squash",
                        "cat <<EOF\nnote $(gh pr merge 5)\nEOF",
                        "echo 'never closed; gh pr merge 5"):
            self.assertIn("auto_merge", flow_gates.consent_gate(command, str(self.repo)) or "", command)
        self.assertIn("auto_merge", flow_gates.consent_gate("cat <<EOF\n$(true;\ngh pr merge 5)\nEOF", str(self.repo)))
        for command in ('echo "$(case x in x) true;; esac; gh pr merge 5)"', "echo \\ #not-comment; gh pr merge 5",
                        "echo $'don\\'t'; gh pr merge 5 # '",
                        "cat <<'END-EOF'\nDon't merge\nEND-EOF\ngh pr merge 5\n# '",
                        'echo "${x:-"don\'t"}"; gh pr merge 5 # \'', 'echo "$(( 1 ))"; gh pr merge 5'):
            self.assertIn("auto_merge", flow_gates.consent_gate(command, str(self.repo)) or "", command)
        message = "git commit -m \"$(cat <<'EOF'\nDon't run gh pr merge 5 here\nEOF\n)\""
        self.assertIsNone(flow_gates.consent_gate(message, str(self.repo)))

    def test_commands_chained_inside_a_substitution_are_each_checked(self) -> None:
        self.v2()
        for command in ('echo "$(true; gh pr merge 5 --squash)"', "echo `true && gh pr merge 5`",
                        'x="$(echo a | gh pr merge 5)"'):
            self.assertIn("auto_merge", flow_gates.consent_gate(command, str(self.repo)) or "", command)


if __name__ == "__main__":
    unittest.main()
