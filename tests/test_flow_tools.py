"""Deterministic Flow tools, each on a good and a deliberately broken sample."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
OKF = ROOT / "skills" / "nobrainer-wiki" / "scripts" / "check_okf.py"
sys.path.insert(0, str(SCRIPTS))

import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_dod  # noqa: E402
import flow_evidence  # noqa: E402
import flow_gates  # noqa: E402
import flow_guard  # noqa: E402
import flow_queue  # noqa: E402

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *IDENTITY, *args], check=True, capture_output=True,
                          text=True).stdout


def run(script: Path, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, text=True)


class RepoCase(unittest.TestCase):
    """A scratch repository with an origin, a main branch and a consent store of its own."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.origin = base / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "README.md").write_text("hello\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "remote", "add", "origin", str(self.origin))
        git(self.repo, "push", "-q", "-u", "origin", "main")
        self.env = mock.patch.dict(os.environ, {"NOBRAINER_CONSENT_DIR": str(base / "consents")})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def configure_v2(self, *assignments: str) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), list(assignments) or ["init.state=ready"])
        flow_config.exclude_state(self.repo)


class EvidenceTests(RepoCase):
    def test_records_exit_codes_against_the_commit(self) -> None:
        code, entry = flow_evidence.record(self.repo, "ok", [sys.executable, "-c", "pass"])
        self.assertEqual(0, code)
        bad, _ = flow_evidence.record(self.repo, "broken", [sys.executable, "-c", "raise SystemExit(3)"])
        self.assertEqual(3, bad)
        head = git(self.repo, "rev-parse", "HEAD").strip()
        self.assertEqual(head, entry["head"])
        self.assertEqual({"ok": 0, "broken": 3}, {e["name"]: e["exit"] for e in flow_evidence.entries(self.repo, head)})
        report = flow_evidence.report(self.repo)
        self.assertIn("exit 3", report)
        self.assertNotIn("STATUS: done", report)  # a failed check never pre-fills done

    def test_secret_arguments_are_stored_redacted(self) -> None:
        secret = "example-secret-value"
        command = [sys.executable, "-c", "pass", "--token", secret, f"--api-key={secret}",
                   f"Authorization: Bearer {secret}", f"https://user:{secret}@example.invalid/x?token={secret}"]
        code, entry = flow_evidence.record(self.repo, "secret", command)
        self.assertEqual(0, code)
        stored = (flow_config.state_dir(self.repo) / "evidence" / "log.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret, stored)
        self.assertNotIn(secret, flow_evidence.report(self.repo))
        self.assertIn("<redacted>", " ".join(entry["command"]))

    def test_report_is_not_done_when_the_tree_changed_after_the_evidence(self) -> None:
        flow_evidence.record(self.repo, "ok", [sys.executable, "-c", "pass"])
        self.assertIn("STATUS: done", flow_evidence.report(self.repo))
        (self.repo / "README.md").write_text("changed\n", encoding="utf-8")
        report = flow_evidence.report(self.repo)
        self.assertNotIn("STATUS: done", report)
        self.assertIn("does not cover", report)


class DodTests(RepoCase):
    GOOD = textwrap.dedent("""\
        Fix the checkout.

        ## DoD
        - [ ] unit tests pass `$ python3 -c "pass"`
        - [ ] readme exists `$ test -f README.md`
        """)
    BROKEN = GOOD.replace("test -f README.md", "test -f MISSING.md")

    def test_pass_fail_blocked_untrusted_and_stale(self) -> None:
        self.assertEqual("PASS", flow_dod.check(self.repo, "issue-1", self.GOOD, True, 60)["verdict"])
        self.assertEqual("PASS", flow_dod.status(self.repo, "issue-1"))
        self.assertEqual("FAIL", flow_dod.check(self.repo, "issue-2", self.BROKEN, True, 60)["verdict"])
        self.assertEqual("BLOCKED", flow_dod.check(self.repo, "issue-3", "no definition here", True, 60)["verdict"])
        self.assertEqual("UNTRUSTED", flow_dod.check(self.repo, "issue-4", self.GOOD, False, 60)["verdict"])
        manual = "## DoD\n- [ ] the owner likes the copy\n"
        self.assertEqual("NEEDS_MANUAL", flow_dod.check(self.repo, "issue-5", manual, True, 60)["verdict"])
        # A pass on an older commit is stale once HEAD moves.
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "next")
        self.assertEqual("STALE", flow_dod.status(self.repo, "issue-1"))

    def test_a_dirty_tree_cannot_pass(self) -> None:
        (self.repo / "README.md").write_text("changed\n", encoding="utf-8")
        self.assertEqual("DIRTY_TREE", flow_dod.check(self.repo, "issue-6", self.GOOD, True, 60)["verdict"])

    def test_an_untracked_input_cannot_pass(self) -> None:
        (self.repo / "uncommitted.py").write_text("x = 1\n", encoding="utf-8")
        dod = "## DoD\n- [ ] the file exists `$ test -f uncommitted.py`\n"
        self.assertEqual("DIRTY_TREE", flow_dod.check(self.repo, "issue-7", dod, True, 60)["verdict"])

    def test_a_command_that_changes_the_files_cannot_pass(self) -> None:
        dod = ("## DoD\n- [ ] rewrite `$ echo changed > README.md`\n"
               "- [ ] check `$ grep -q changed README.md`\n")
        self.assertEqual("CHANGED_BY_DOD", flow_dod.check(self.repo, "issue-8", dod, True, 60)["verdict"])

    def test_dod_output_is_stored_redacted(self) -> None:
        secret = "ghp_" + "A" * 36
        dod = f"## DoD\n- [ ] prints `$ echo token={secret} and {secret}`\n"
        result = flow_dod.check(self.repo, "issue-9", dod, True, 60)
        self.assertEqual("PASS", result["verdict"])
        stored = flow_dod.result_path(self.repo, "issue-9", result["head"]).read_text(encoding="utf-8")
        self.assertNotIn(secret, stored)

    def test_subheadings_stay_inside_the_dod(self) -> None:
        dod = "## DoD\n- [ ] fast `$ true`\n### Required safety checks\n- [ ] safety `$ false`\n## Notes\n- not a check\n"
        items = flow_dod.parse(dod)
        self.assertEqual(["true", "false"], [item["command"] for item in items])
        self.assertEqual("FAIL", flow_dod.check(self.repo, "issue-10", dod, True, 60)["verdict"])

    def test_inline_dod_line_is_parsed(self) -> None:
        items = flow_dod.parse("DoD: build is green `$ make build`\n")
        self.assertEqual([{"text": "build is green `$ make build`", "command": "make build",
                           "commands": ["make build"]}], items)


class QueueTests(RepoCase):
    ISSUES = [
        {"number": 7, "title": "old low", "labels": [{"name": "P3"}], "createdAt": "2026-01-01", "body": "## DoD\n- a"},
        {"number": 9, "title": "urgent", "labels": [{"name": "P0"}], "createdAt": "2026-03-01", "body": "## DoD\n- a"},
        {"number": 8, "title": "blocked", "labels": [{"name": "P0"}, {"name": "blocked"}], "createdAt": "2026-01-01",
         "body": "## DoD\n- a"},
        {"number": 5, "title": "no dod", "labels": [{"name": "P0"}], "createdAt": "2025-01-01", "body": "please fix"},
    ]

    def issues_file(self, issues) -> Path:
        path = Path(self.tmp.name) / "issues.json"
        path.write_text(json.dumps(issues), encoding="utf-8")
        return path

    def test_priority_then_age_skips_blocked_and_claims(self) -> None:
        path = self.issues_file(self.ISSUES)
        first = run(SCRIPTS / "flow_queue.py", "--cwd", str(self.repo), "next", "--source", "issues",
                    "--issues-json", str(path))
        self.assertEqual(0, first.returncode, first.stderr)
        self.assertEqual("9", json.loads(first.stdout.splitlines()[-1])["next"])
        self.assertIn("WRITE_DOD_FIRST: 5", first.stdout)
        second = run(SCRIPTS / "flow_queue.py", "--cwd", str(self.repo), "next", "--source", "issues",
                     "--issues-json", str(path))
        self.assertEqual("7", json.loads(second.stdout.splitlines()[-1])["next"])  # 9 is claimed

    def test_claimed_and_waiting_issues_are_skipped_by_label(self) -> None:
        issues = [dict(self.ISSUES[1], labels=[{"name": "P0"}, {"name": "in-progress"}]),
                  dict(self.ISSUES[0], labels=[{"name": "P3"}, {"name": "ready-to-merge"}])]
        done = run(SCRIPTS / "flow_queue.py", "--cwd", str(self.repo), "next", "--source", "issues",
                   "--issues-json", str(self.issues_file(issues)))
        self.assertEqual(4, done.returncode)

    def allow_labels(self) -> None:
        allowed = mock.patch.object(flow_queue, "label_consent", return_value=(True, "CONSENT_ALLOWED: issues"))
        allowed.start()
        self.addCleanup(allowed.stop)

    def test_a_failed_shared_claim_leaves_no_local_claim_and_custom_labels_are_skipped(self) -> None:
        self.allow_labels()
        path = self.issues_file([self.ISSUES[1]])
        failing = subprocess.CompletedProcess([], 1, "", "boom")
        with mock.patch.object(flow_queue.subprocess, "run", return_value=failing):
            code = flow_queue.main(["--cwd", str(self.repo), "next", "--source", "issues", "--issues-json", str(path),
                                    "--claim-label", "claimed"])
        self.assertEqual(2, code)
        self.assertEqual({}, flow_queue.read_claims(flow_config.state_dir(self.repo) / "queue"))
        claimed = self.issues_file([dict(self.ISSUES[1], labels=[{"name": "P0"}, {"name": "claimed"}])])
        done = run(SCRIPTS / "flow_queue.py", "--cwd", str(self.repo), "next", "--source", "issues",
                   "--issues-json", str(claimed), "--claim-label", "claimed", "--no-claim")
        self.assertEqual(4, done.returncode)

    def test_release_removes_the_shared_label(self) -> None:
        self.allow_labels()
        calls = []

        def fake_run(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch.object(flow_queue.subprocess, "run", side_effect=fake_run):
            self.assertEqual(0, flow_queue.main(["--cwd", str(self.repo), "release", "9", "--claim-label", "in-progress"]))
        self.assertIn(["gh", "issue", "edit", "9", "--remove-label", "in-progress"], calls)

    def test_broken_queue_reports_nothing_ready(self) -> None:
        path = self.issues_file([self.ISSUES[2], self.ISSUES[3]])
        done = run(SCRIPTS / "flow_queue.py", "--cwd", str(self.repo), "next", "--source", "issues",
                   "--issues-json", str(path))
        self.assertEqual(4, done.returncode)
        self.assertIn("QUEUE_EMPTY", done.stdout)

    def test_task_files_in_the_main_checkout(self) -> None:
        tasks = flow_config.state_dir(self.repo) / "tasks"
        tasks.mkdir(parents=True)
        (tasks / "a.md").write_text("# A\nPRIORITY: P2\nCREATED: 2026-01-02\n## DoD\n- x\n", encoding="utf-8")
        (tasks / "b.md").write_text("# B\nPRIORITY: P1\nSTATUS: BLOCKED\n## DoD\n- x\n", encoding="utf-8")
        (tasks / "c.md").write_text("# C\nPRIORITY: P1\nSTATUS: COMPLETE\n## DoD\n- x\n", encoding="utf-8")
        items = flow_queue.from_files(tasks)
        chosen, _ = flow_queue.pick(items, {}, 12)
        self.assertEqual("a", chosen["id"])


class WorktreeTests(RepoCase):
    def add(self, name: str) -> Path:
        path = self.repo / ".claude" / "worktrees" / name
        git(self.repo, "worktree", "add", "-q", "-b", name, str(path))
        return path

    def test_only_merged_clean_task_worktrees_are_removed(self) -> None:
        merged = self.add("merged")
        (merged / "m.txt").write_text("m\n", encoding="utf-8")
        git(merged, "add", "m.txt")
        git(merged, "commit", "-q", "-m", "m")
        git(self.repo, "merge", "-q", "--no-ff", "merged", "-m", "merge")
        git(self.repo, "push", "-q", "origin", "main")
        dirty = self.add("dirty")
        (dirty / "wip.txt").write_text("wip\n", encoding="utf-8")
        unpushed = self.add("unpushed")
        git(unpushed, "commit", "-q", "--allow-empty", "-m", "local only")
        fresh = self.add("fresh")
        import flow_worktrees  # noqa: PLC0415

        idle = mock.patch.object(flow_worktrees, "active_writer", return_value=None)
        idle.start()
        self.addCleanup(idle.stop)
        preview = {Path(e["path"]).name: e["action"] for e in flow_worktrees.prune(self.repo, "main", False, False)}
        self.assertEqual("REMOVE", preview["merged"])
        self.assertEqual("REPORT", preview["dirty"])
        self.assertEqual("REPORT", preview["unpushed"])
        self.assertEqual("REPORT", preview["fresh"])
        self.assertTrue(merged.exists())  # preview removes nothing
        flow_worktrees.prune(self.repo, "main", True, False)
        self.assertFalse(merged.exists())
        for kept in (dirty, unpushed, fresh):
            self.assertTrue(kept.exists())
        self.assertNotIn("merged", git(self.repo, "branch", "--list", "merged"))


    @unittest.skipUnless(shutil.which("lsof"), "lsof is not installed")
    def test_a_worktree_in_use_is_kept(self) -> None:
        merged = self.add("busy")
        git(merged, "commit", "-q", "--allow-empty", "-m", "b")
        git(self.repo, "merge", "-q", "--no-ff", "busy", "-m", "merge")
        git(self.repo, "push", "-q", "origin", "main")
        import flow_worktrees  # noqa: PLC0415

        holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], cwd=merged)
        try:
            [entry] = [e for e in flow_worktrees.prune(self.repo, "main", True, False) if Path(e["path"]).name == "busy"]
        finally:
            holder.kill()
            holder.wait()
        self.assertEqual("REPORT", entry["action"])
        self.assertIn("in use by process", entry["reason"])
        self.assertTrue(merged.exists())

    def test_a_missing_process_check_keeps_the_worktree(self) -> None:
        import flow_worktrees  # noqa: PLC0415

        with mock.patch.object(flow_worktrees.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIn("cannot check", flow_worktrees.active_writer(self.repo))


class GateTests(RepoCase):
    def test_commit_guard_blocks_state_logs_and_credentials(self) -> None:
        state = self.repo / ".nobrainer"
        state.mkdir()
        (state / "goal.md").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "-f", ".nobrainer/goal.md")
        self.assertIn(".nobrainer/goal.md", flow_gates.commit_guard("git commit -m x", str(self.repo)))
        git(self.repo, "reset", "-q")
        key = "AKIA" + "ABCDEFGHIJKLMNOP"
        (self.repo / "config.py").write_text(f"KEY = '{key}'\n", encoding="utf-8")
        git(self.repo, "add", "config.py")
        self.assertIn("credential", flow_gates.commit_guard("git add . && git commit -m x", str(self.repo)))
        git(self.repo, "reset", "-q")
        (self.repo / "config.py").write_text("KEY = os.environ['KEY']\n", encoding="utf-8")
        git(self.repo, "add", "config.py")
        self.assertIsNone(flow_gates.commit_guard("git commit -m ok", str(self.repo)))
        self.assertIsNone(flow_gates.commit_guard("git status", str(self.repo)))

    def test_consent_gate_only_in_v2_projects_and_only_without_consent(self) -> None:
        self.assertIsNone(flow_gates.consent_gate("gh pr merge 5 --squash", str(self.repo)))  # no v2 config
        self.configure_v2()
        denied = flow_gates.consent_gate("gh pr merge 5 --squash", str(self.repo))
        self.assertIn("Flow merge gate", denied)  # no GitHub here: the PR cannot be read
        self.assertIn("CONSENT_MISSING: issues", flow_gates.consent_gate("gh issue create -t x -b y", str(self.repo)))
        self.assertIn("push_base", flow_gates.consent_gate("git push origin main", str(self.repo)))
        self.assertIn("push_base", flow_gates.consent_gate("git push", str(self.repo)))  # on main
        self.assertIn("delete", flow_gates.consent_gate("git push origin --delete old", str(self.repo)))
        self.assertIsNone(flow_gates.consent_gate("git push -u origin feature", str(self.repo)))
        project = consent_store.project_identity(self.repo)
        consent_store.grant(project, "auto_merge", "allow", "owner/repo", "main", "user-message",
                            "yes, merge it yourself after CI", "user")
        with mock.patch.object(flow_gates.flow_targets, "pr_view", return_value=None):
            self.assertIn("could not be read", flow_gates.consent_gate("gh pr merge 5", str(self.repo)))
        with mock.patch.object(flow_gates.flow_targets, "pr_view",
                               return_value={"baseRefName": "main", "target": "owner/repo"}):
            self.assertIn("--match-head-commit", flow_gates.consent_gate("gh pr merge 5 --squash", str(self.repo)))
            self.assertIsNone(flow_gates.consent_gate("gh pr merge 5 --squash --match-head-commit abc", str(self.repo)))

    def test_push_consent_follows_the_push_destination(self) -> None:
        self.configure_v2()
        other = Path(self.tmp.name) / "owner" / "other.git"
        other.parent.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(other)], check=True)
        git(self.repo, "remote", "add", "other", str(other))
        project = consent_store.project_identity(self.repo)
        here = flow_gates.push_destination("git push origin main", str(self.repo))
        consent_store.grant(project, "push_base", "allow", here, "main", "user-message",
                            "yes, push main to origin", "user")
        self.assertIsNone(flow_gates.consent_gate("git push origin main", str(self.repo)))
        self.assertIn("CONSENT_SCOPE_CHANGED", flow_gates.consent_gate("git push other main", str(self.repo)))

    def test_positional_delete_targets_and_head_refspecs_are_resolved(self) -> None:
        self.configure_v2()
        project = consent_store.project_identity(self.repo)
        here = "owner/repo"
        consent_store.grant(project, "delete", "allow", here, None, "user-message", "yes, you may delete here", "user")
        self.assertIsNone(flow_gates.consent_gate(f"gh repo delete {here} --yes", str(self.repo)))
        self.assertIn("CONSENT_SCOPE_CHANGED", flow_gates.consent_gate("gh repo delete owner/other --yes", str(self.repo)))
        # On main, HEAD as the destination is main: needs push_base.
        self.assertIn("push_base", flow_gates.consent_gate("git push origin HEAD", str(self.repo)))
        self.assertIn("push_base", flow_gates.consent_gate("git push origin HEAD:main", str(self.repo)))

    def test_consent_is_checked_against_the_commands_own_repository(self) -> None:
        self.configure_v2()
        project = consent_store.project_identity(self.repo)
        consent_store.grant(project, "issues", "allow", "owner/allowed", None, "user-message",
                            "tak, zakładaj issues w owner/allowed", "user")
        denied = flow_gates.consent_gate("gh issue create --repo owner/other --title t --body b", str(self.repo))
        self.assertIn("CONSENT_SCOPE_CHANGED", denied)
        self.assertIsNone(flow_gates.consent_gate("gh issue create -R owner/allowed -t t -b b", str(self.repo)))
        with mock.patch.object(flow_gates, "_run", return_value="https://github.com/owner/other"):
            self.assertIn("CONSENT_SCOPE_CHANGED", flow_gates.consent_gate("gh issue create -t t", str(self.repo)))

    def test_guard_hook_denies_through_the_installed_entry_point(self) -> None:
        self.configure_v2()
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh issue create -t x"}, "cwd": str(self.repo)}
        done = subprocess.run([sys.executable, str(SCRIPTS / "flow_guard.py"), "pre-tool"], input=json.dumps(payload),
                              capture_output=True, text=True, env={**os.environ})
        result = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", result["permissionDecision"])
        self.assertIn("consent", result["permissionDecisionReason"])

    def test_compaction_reinjects_the_task_state(self) -> None:
        self.assertIsNone(flow_gates.compact_state(str(self.repo)))
        self.configure_v2("tracker.mode=issues")
        flow_dod.check(self.repo, "issue-12", DodTests.GOOD, True, 60)
        line = flow_gates.compact_state(str(self.repo))
        self.assertIn("branch main", line)
        self.assertIn("tracker issues", line)
        self.assertIn("issue-12 PASS", line)
        hook = flow_guard.session({"cwd": str(self.repo), "source": "compact"})
        self.assertIn("Flow state:", hook["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(flow_guard.session({"cwd": str(self.repo), "source": "startup"}))


class OkfTests(unittest.TestCase):
    def write(self, root: Path, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text), encoding="utf-8")

    GOOD = {
        "index.md": """\
            ---
            okf_version: "0.3"
            title: Example
            ---

            # Decisions

            * [Cadence](/pages/cadence.md) - Weekly releases.
            """,
        "log.md": "# Log\n\n## 2026-12-02\n* **Update**: one.\n\n## 2026-11-20\n* **Creation**: two.\n",
        "pages/cadence.md": "---\ntype: Decision\ntitle: Cadence\nstale_after: \"2099-01-01\"\n---\n\nWeekly.\n",
        "notes/plain.md": "No frontmatter here, not an OKF page.\n",
    }

    def test_conformant_wiki_passes_and_quality_is_separate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            self.write(root, {**self.GOOD, "pages/orphan.md": "---\ntype: Note\n---\nlink [x](/pages/missing.md)\n"})
            done = run(OKF, str(root), "--json")
            self.assertEqual(0, done.returncode, done.stdout)
            result = json.loads(done.stdout)
            self.assertTrue(result["okf_conformant"])
            self.assertTrue(any("missing file" in q for q in result["quality"]))
            self.assertTrue(any("no index.md links" in q for q in result["quality"]))
            self.assertEqual(1, run(OKF, str(root), "--strict-quality").returncode)

    def test_broken_wiki_fails_conformance(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            broken = dict(self.GOOD)
            broken["log.md"] = "---\nx: 1\n---\n## 2026-11-20\n* a\n## 2026-12-02\n- b\n"
            broken["pages/index.md"] = "---\ntitle: nested\n---\n- [Bad](/x.md)\n"
            broken["pages/bad.md"] = "---\ntype: [Decision\n---\nbody\n"
            self.write(root, broken)
            done = run(OKF, str(root), "--json")
            self.assertEqual(1, done.returncode)
            findings = " ".join(json.loads(done.stdout)["conformance"])
            for expected in ("log.md has no frontmatter", "newest first", "only the root index.md",
                             "index entry must be", "pages/bad.md"):
                self.assertIn(expected, findings)


if __name__ == "__main__":
    unittest.main()
