"""Merge when the DoD is met: the policy switches, the readiness check and the hook gate."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))

import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_dod  # noqa: E402
import flow_gates  # noqa: E402
import flow_merge  # noqa: E402

HEAD = "a" * 40
URL = "https://github.com/owner/repo/pull/5"
READ_CRITERIA = flow_merge.criteria_text  # the real reader, before the tests replace it
CRITERIA = "## DoD\n- [ ] the feature works: `true`\n"


def facts(**changes) -> dict:
    return {"number": 5, "url": URL, "state": "OPEN", "isDraft": False, "baseRefName": "main",
            "headRefOid": HEAD, "mergeStateStatus": "CLEAN", "reviewDecision": "", "reviewRequests": [],
            "target": "owner/repo", **changes}


class MergeCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "remote", "add", "origin", "https://github.com/owner/repo.git"],
                       check=True)
        env = mock.patch.dict(os.environ, {"NOBRAINER_CONSENT_DIR": str(Path(self.tmp.name) / "consents")})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(consent_store.USER_SWITCH, None)
        self.project = consent_store.project_identity(self.repo)
        threads = mock.patch.object(flow_merge, "unresolved_threads", return_value=0)
        self.threads = threads.start()
        self.addCleanup(threads.stop)
        criteria = mock.patch.object(flow_merge, "criteria_text", return_value=CRITERIA)
        self.criteria = criteria.start()
        self.addCleanup(criteria.stop)

    def dod(self, verdict: str, head: str = HEAD, key: str = "issue-5") -> None:
        folder = flow_config.state_dir(self.repo) / "dod"
        folder.mkdir(parents=True, exist_ok=True)
        record = {"key": key, "verdict": verdict, "tree_clean": True,
                  "dod_fingerprint": flow_dod.fingerprint(flow_dod.parse(CRITERIA))}
        (folder / f"{key}-{head}.json").write_text(json.dumps(record), encoding="utf-8")

    def deny(self, base: str | None = None) -> None:
        consent_store.grant(self.project, "auto_merge", "deny", "owner/repo", base, "user-message",
                            "no, I merge myself", "user")


class PolicyTests(MergeCase):
    def test_on_by_default_and_switched_off_per_project_user_or_base(self) -> None:
        self.assertEqual("DEFAULT", consent_store.merge_policy(self.project, "owner/repo", "main", True)[0])
        self.assertEqual("OFF", consent_store.merge_policy(self.project, "owner/repo", "main", False)[0])
        with mock.patch.dict(os.environ, {consent_store.USER_SWITCH: "off"}):
            self.assertEqual("OFF", consent_store.merge_policy(self.project, "owner/repo", "main", True)[0])
        self.deny("release")
        self.assertEqual("OFF", consent_store.merge_policy(self.project, "owner/repo", "release", True)[0])
        self.assertEqual("DEFAULT", consent_store.merge_policy(self.project, "owner/repo", "main", True)[0])
        self.deny()
        self.assertEqual("CONSENT_DENIED: auto_merge",
                         consent_store.merge_policy(self.project, "owner/repo", "main", True)[1])

    def test_a_recorded_allow_is_the_users_word_even_when_off(self) -> None:
        consent_store.grant(self.project, "auto_merge", "allow", "owner/repo", "main", "user-message",
                            "yes, merge it", "user")
        self.assertEqual("EXPLICIT", consent_store.merge_policy(self.project, "owner/repo", "main", False)[0])
        self.assertEqual("OFF", consent_store.merge_policy(self.project, "owner/repo", "release", False)[0])


class ReadinessTests(MergeCase):
    def test_ready_only_with_a_dod_pass_on_the_head(self) -> None:
        self.assertIn("no DoD verdict recorded", " ".join(flow_merge.readiness(self.repo, facts())))
        self.dod("PASS", head="b" * 40)  # an older commit counts for nothing
        self.assertTrue(flow_merge.readiness(self.repo, facts()))
        self.dod("PASS")
        self.assertEqual([], flow_merge.readiness(self.repo, facts()))
        self.dod("FAIL", key="task-7")
        self.assertIn("DoD FAIL", " ".join(flow_merge.readiness(self.repo, facts())))

    def test_an_edited_dod_voids_the_recorded_pass(self) -> None:
        self.dod("PASS")
        self.criteria.return_value = CRITERIA + "- [ ] a new criterion: `true`\n"
        self.assertIn("changed after the check", " ".join(flow_merge.readiness(self.repo, facts())))
        self.criteria.return_value = None
        self.assertIn("could not be read again", " ".join(flow_merge.readiness(self.repo, facts())))

    def test_a_pass_on_a_dirty_tree_does_not_count(self) -> None:
        self.dod("PASS")
        record = flow_config.state_dir(self.repo) / "dod" / f"issue-5-{HEAD}.json"
        record.write_text(json.dumps({**json.loads(record.read_text(encoding="utf-8")), "tree_clean": False}),
                          encoding="utf-8")
        self.assertIn("not recorded on a clean tree", " ".join(flow_merge.readiness(self.repo, facts())))
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        (self.repo / "fix.txt").write_text("only in the working tree", encoding="utf-8")
        dirty = flow_dod.check(self.repo, "issue-9", CRITERIA, True, 30, allow_dirty=True)
        self.assertIs(False, dirty["tree_clean"])
        (self.repo / "fix.txt").unlink()  # a clean start whose command edits the tree
        edits = "## DoD\n- [ ] repaired and tested: `$ echo fixed > fix.txt`\n"
        changed = flow_dod.check(self.repo, "issue-9", edits, True, 30, allow_dirty=True)
        self.assertEqual("PASS", changed["verdict"])
        self.assertIs(False, changed["tree_clean"])

    def test_a_bundled_pr_needs_a_pass_for_every_item(self) -> None:
        self.dod("PASS")
        bundle = facts(closingIssuesReferences=[{"number": 5}, {"number": 6}],
                       body="Fixes #5\nFixes #6\nTask file `.nobrainer/tasks/7.md`")
        self.assertEqual({"issue-5", "issue-6", "file-7"}, flow_merge.covered_keys(bundle))
        spaced = facts(body="Task file `.nobrainer/tasks/5.md`\nTask file `.nobrainer/tasks/5 extra.md`")
        self.assertEqual({"file-5", "file-5 extra"}, flow_merge.covered_keys(spaced))
        self.assertIn("no DoD verdict recorded for file-7, issue-6", " ".join(flow_merge.readiness(self.repo, bundle)))
        self.dod("PASS", key="issue-6")
        self.dod("PASS", key="file-7")
        self.assertEqual([], flow_merge.readiness(self.repo, bundle))

    def test_an_issue_closed_by_keyword_off_the_default_branch_needs_its_own_pass(self) -> None:
        # GitHub links no closing references into a non-default base (#240).
        pr = facts(baseRefName="release", closingIssuesReferences=[], body="Fixes #5\nfixes: #6\nCloses other/repo#9")
        self.dod("PASS")
        self.assertIn("no DoD verdict recorded for issue-6", " ".join(flow_merge.readiness(self.repo, pr)))
        self.dod("PASS", key="issue-6")
        self.assertEqual([], flow_merge.readiness(self.repo, pr))
        self.assertEqual(set(), flow_merge.covered_keys(pr))  # what GitHub closes after the merge: none
        quoting = facts(baseRefName="release", closingIssuesReferences=[],
                        body="Fixes #5\nWith `Fixes #7`, ``Fixes #10`` and\n```\nCloses #8\n```\n"
                        "~~~text\nFixes #11\n~~~\n<!-- resolves #9 -->\n````\nFixes #12")
        self.assertEqual([], flow_merge.readiness(self.repo, quoting))  # a quoted keyword claims nothing
        stray = facts(baseRefName="release", closingIssuesReferences=[],
                      body="Fixes #5\n\nUse `` for empty code.\n\nFixes #6\n\nTests: `pytest`.")
        self.assertEqual({"issue-5", "issue-6"}, flow_merge.required_keys(stray))  # no span across paragraphs
        inline = facts(baseRefName="release", closingIssuesReferences=[], body="Fixes #5\n\n```example```\n\nFixes #6")
        self.assertEqual({"issue-5", "issue-6"}, flow_merge.required_keys(inline))  # ``` with ` after it: no fence
        indented = facts(baseRefName="release", closingIssuesReferences=[], body="Fixes #5\n\n    Fixes #6")
        self.assertEqual({"issue-5", "issue-6"}, flow_merge.required_keys(indented))  # indented: kept, fails safe
        crlf = facts(baseRefName="release", closingIssuesReferences=[],
                     body="Fixes #5\r\n\r\n```text\r\nFixes #7\r\n```\r\n\r\nFixes #6")
        self.assertEqual({"issue-5", "issue-6"}, flow_merge.required_keys(crlf))  # CRLF fence still closes
        escaped = facts(baseRefName="release", closingIssuesReferences=[],
                        body="Fixes #5\n\nUse \\` as a delimiter.\nFixes #6\nTests: `pytest`.")
        self.assertEqual({"issue-5", "issue-6"}, flow_merge.required_keys(escaped))  # \\` opens nothing

    def test_a_bare_task_path_with_an_apostrophe_is_reported_not_skipped(self) -> None:
        self.dod("PASS")
        self.dod("PASS", key="file-don't-break")
        bare = facts(closingIssuesReferences=[{"number": 5}], body="Fixes #5\nTask .nobrainer/tasks/don't-break.md")
        self.assertIn(".nobrainer/tasks/don't-break.md outside backticks", " ".join(flow_merge.readiness(self.repo, bare)))
        quoted = facts(closingIssuesReferences=[{"number": 5}], body="Fixes #5\nTask `.nobrainer/tasks/don't-break.md`")
        self.assertEqual([], flow_merge.readiness(self.repo, quoted))

    def test_a_covered_task_must_be_the_file_that_was_checked(self) -> None:
        pr = facts(body="Task file `.nobrainer/tasks/7.md`")
        self.dod("PASS", key="file-7")
        self.assertEqual([], flow_merge.readiness(self.repo, pr))
        record = flow_config.state_dir(self.repo) / "dod" / f"file-7-{HEAD}.json"
        other = Path(self.tmp.name) / "7.md"
        record.write_text(json.dumps({**json.loads(record.read_text(encoding="utf-8")), "source": str(other)}),
                          encoding="utf-8")
        self.assertIn("not the PR's task file", " ".join(flow_merge.readiness(self.repo, pr)))
        own = flow_merge.task_path(self.repo, "7")
        record.write_text(json.dumps({**json.loads(record.read_text(encoding="utf-8")), "source": str(own)}),
                          encoding="utf-8")
        self.assertEqual([], flow_merge.readiness(self.repo, pr))

    def test_issues_are_read_in_the_prs_repository_and_foreign_ones_block(self) -> None:
        self.dod("PASS")
        mine = {"number": 5, "repository": {"name": "repo", "owner": {"login": "owner"}}}
        theirs = {"number": 5, "repository": {"name": "other", "owner": {"login": "someone"}}}
        self.assertEqual([], flow_merge.readiness(self.repo, facts(closingIssuesReferences=[mine])))
        self.assertEqual("github.com/owner/repo", self.criteria.call_args.args[2])  # the PR's own repository
        self.assertIn("someone/other#5, outside its own repository",
                      " ".join(flow_merge.readiness(self.repo, facts(closingIssuesReferences=[theirs]))))
        with mock.patch.object(flow_merge, "_gh", return_value=json.dumps({"body": CRITERIA})) as gh:
            self.assertEqual(CRITERIA, READ_CRITERIA(self.repo, {"key": "issue-5"}, "ghe.example/owner/repo"))
        self.assertEqual(("api", "repos/owner/repo/issues/5", "--hostname", "ghe.example"), gh.call_args.args[1:])
        self.assertEqual("ghe.example/owner/repo", flow_merge.pr_repo({"url": "https://ghe.example/owner/repo/pull/5"}))

    def test_the_task_file_a_pass_was_checked_against_is_read_again(self) -> None:
        tasks = self.repo / ".nobrainer" / "tasks"
        tasks.mkdir(parents=True)
        (tasks / "7.md").write_text(CRITERIA, encoding="utf-8")
        self.assertEqual(CRITERIA, READ_CRITERIA(self.repo, {"key": "file-7"}))
        moved = Path(self.tmp.name) / "elsewhere.md"
        moved.write_text("other", encoding="utf-8")
        self.assertEqual("other", READ_CRITERIA(self.repo, {"key": "file-7", "source": str(moved)}))
        self.assertIsNone(READ_CRITERIA(self.repo, {"key": "file-missing"}))

    def test_github_holds_the_merge_until_checks_reviews_and_threads_are_done(self) -> None:
        self.dod("PASS")
        for changed, reason in ((dict(mergeStateStatus="BLOCKED"), "merge state is BLOCKED"),
                                (dict(isDraft=True), "draft"),
                                (dict(reviewRequests=[{"login": "review-bot"}]), "requested review"),
                                (dict(reviewDecision="CHANGES_REQUESTED"), "requested changes"),
                                (dict(state="CLOSED"), "closed")):
            self.assertIn(reason, " ".join(flow_merge.readiness(self.repo, facts(**changed))))
        self.threads.return_value = 2
        self.assertIn("2 review thread(s) unresolved", " ".join(flow_merge.readiness(self.repo, facts())))
        self.threads.return_value = None
        self.assertIn("could not be read", " ".join(flow_merge.readiness(self.repo, facts())))


class GateTests(MergeCase):
    def setUp(self) -> None:
        super().setUp()
        flow_config.set_values(flow_config.config_path(self.repo), ["init.state=ready"])

    def gate(self, pr: dict | None, command: str = f"gh pr merge 5 --merge --match-head-commit {HEAD}") -> str | None:
        with mock.patch.object(flow_gates.flow_targets, "pr_view", return_value=pr):
            return flow_gates.consent_gate(command, str(self.repo))

    def test_the_hook_lets_a_merge_through_once_the_dod_is_met(self) -> None:
        self.assertIn("MERGE_NOT_READY", self.gate(facts()))
        self.dod("PASS")
        self.assertIsNone(self.gate(facts()))
        self.assertIsNone(self.gate(facts(), f"gh pr merge 5 --squash --match-head-commit={HEAD}"))

    def test_a_default_merge_must_be_pinned_to_the_checked_head(self) -> None:
        self.dod("PASS")
        for command in ("gh pr merge 5 --merge", f"gh pr merge 5 --merge --match-head-commit {'b' * 40}"):
            self.assertIn(f"--match-head-commit {HEAD}", self.gate(facts(), command), command)
        self.assertIn("MERGE_NOT_READY", self.gate(facts(mergeStateStatus="DIRTY")))
        self.assertIn("could not be read", self.gate(None))

    def test_a_merge_under_the_users_consent_is_pinned_too(self) -> None:
        consent_store.grant(self.project, "auto_merge", "allow", "owner/repo", "main", "user-message",
                            "yes, merge it", "user")
        self.assertIsNone(self.gate(facts()))  # no DoD needed under the user's word, but the head is pinned
        self.assertIn(f"--match-head-commit {HEAD}", self.gate(facts(), "gh pr merge 5 --merge"))

    def test_switched_off_the_hook_asks_for_the_users_word(self) -> None:
        self.dod("PASS")
        self.deny()
        denied = self.gate(facts())
        self.assertIn("CONSENT_DENIED: auto_merge", denied)
        self.assertIn("--target owner/repo --base-branch main", denied)
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=false"])
        consent_store.revoke(self.project, "auto_merge")
        self.assertIn("AUTO_MERGE_OFF_FOR_PROJECT", self.gate(facts()))


if __name__ == "__main__":
    unittest.main()
