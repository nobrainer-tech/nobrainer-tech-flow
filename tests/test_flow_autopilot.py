"""The issue-queue autopilot runner against a fake agent CLI and a fake gh."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
AUTOPILOT = SCRIPTS / "flow_autopilot.py"
sys.path.insert(0, str(SCRIPTS))

import consent_store  # noqa: E402
import flow_config  # noqa: E402

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
DOD = "## DoD\n- [ ] the feature exists `$ test -f feature.txt`\n"

FAKE_AGENT = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, re, subprocess, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_LOG"], "a") as log:
        log.write(json.dumps({"args": args, "window": os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")}) + "\\n")
    prompt = args[args.index("-p") + 1]
    item = re.search(r"(?:issue #|task file )(\\d+)", prompt).group(1)
    mode = json.loads(os.environ["FAKE_PLAN"]).get(item, "nothing")
    if mode == "decide":
        print("I need a call.\\nNEEDS_DECISION: pay for the API plan? I recommend the free tier.")
    elif mode == "commit":
        open("feature.txt", "w").write("done\\n")
        git = ["git", "-c", "user.name=a", "-c", "user.email=a@example.invalid"]
        subprocess.run(git + ["add", "feature.txt"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "feature"], check=True)
        print("Committed.")
    for dropped in filter(None, os.environ.get("FAKE_UNBUNDLE", "").split(",")):
        print("UNBUNDLE: " + dropped)
''')

FAKE_GH = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_LOG"], "a") as log:
        log.write(json.dumps({"gh": args, "repo": os.environ.get("GH_REPO")}) + "\\n")
    issues = json.loads(os.environ["FAKE_ISSUES"])
    if args[:2] == ["issue", "list"]:
        print(json.dumps(issues))
    elif args[:2] == ["api", "graphql"]:
        unresolved = int(os.environ.get("FAKE_UNRESOLVED", "0"))
        print(json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": {
            "totalCount": unresolved, "nodes": [{"isResolved": False}] * unresolved}}}}}))
    elif args[0] == "api" and args[1].endswith("/permission"):
        print(json.dumps({"permission": "admin"}))
    elif args[0] == "api":
        number = args[1].rstrip("/").split("/")[-1]
        issue = next(i for i in issues if str(i["number"]) == number)
        print(json.dumps({"body": issue["body"], "author_association": "OWNER", "user": {"login": "owner"}}))
    elif args[:2] == ["pr", "create"]:
        if os.environ.get("FAKE_PR_FAIL"):
            sys.exit("fake gh: GitHub is down")
        print("https://github.com/example/demo/pull/42")
    elif args[:2] == ["pr", "checks"]:
        if os.environ.get("FAKE_NO_CHECKS"):  # right after a push, before CI has started
            sys.exit("no checks reported on the '" + args[2] + "' branch")
        sys.exit(int(os.environ.get("FAKE_CHECKS", "0")))
    elif args[:2] == ["pr", "view"]:
        merged = os.path.exists(os.environ["FAKE_LOG"] + ".merged")
        head = os.environ.get("FAKE_EXISTING_PR_HEAD")
        readiness = any("closingIssuesReferences" in arg for arg in args)  # flow_merge's readiness read
        if not head and readiness and not args[2].startswith("-"):  # the pushed branch's head
            import subprocess
            found = subprocess.run(["git", "--git-dir", os.environ["FAKE_ORIGIN"], "rev-parse", "refs/heads/" + args[2]],
                                   capture_output=True, text=True)
            head = found.stdout.strip() or None
        body = ""
        if "FAKE_CLOSES" in os.environ:
            numbers = [n for n in os.environ["FAKE_CLOSES"].split(",") if n]
        else:  # what the created PR's body closes, as GitHub reads it
            import re
            made = [json.loads(line).get("gh", []) for line in open(os.environ["FAKE_LOG"])]
            made = [c for c in made if c[:2] == ["pr", "create"]]
            body = made[-1][made[-1].index("--body") + 1] if made else ""
            numbers = re.findall(r"Fixes #(\\d+)", body)
        closes = [{"number": int(n)} for n in numbers]
        print(json.dumps({"state": "MERGED" if merged else "OPEN", "baseRefName": os.environ.get("FAKE_PR_BASE", "main"),
                          "url": "https://github.com/example/demo/pull/42", "isCrossRepository": False,
                          "headRefOid": head, "number": 42, "isDraft": False, "body": body,
                          "closingIssuesReferences": closes,
                          "mergeStateStatus": os.environ.get("FAKE_MERGE_STATE", "CLEAN"),
                          "reviewDecision": "", "reviewRequests": []}))
    elif args[:2] == ["pr", "list"]:
        print(os.environ.get("FAKE_OPEN_PRS", "[]"))
    elif args[:2] == ["pr", "merge"]:
        if not os.environ.get("FAKE_MERGE_QUEUE"):  # a merge queue takes it later
            open(os.environ["FAKE_LOG"] + ".merged", "w").close()
    elif args[:2] == ["issue", "edit"]:
        if "--remove-label" in args and args[2] in os.environ.get("FAKE_REMOVE_FAIL", "").split(","):
            sys.exit("fake gh: label not removed")
        checkpoint = os.environ.get("FAKE_CLAIM_CHECKPOINT")
        if checkpoint and "--add-label" in args and args[args.index("--add-label") + 1] == "in-progress":
            with open(checkpoint) as state:
                item = json.load(state)["items"][args[2]]
            assert item["state"] == "WORKING" and item["shared_claim"] and item["pid"]
    else:
        sys.exit("fake gh: unsupported " + " ".join(args))
''')


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *IDENTITY, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


class AutopilotCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(os.path.realpath(self.tmp.name))
        self.origin = root / "example" / "demo.git"
        self.origin.parent.mkdir()
        git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.repo = root / "repo"
        git(root, "init", "-q", "-b", "main", str(self.repo))
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        remote = "https://github.com/example/demo.git"
        git(self.repo, "config", f"url.{self.origin}.insteadOf", remote)
        git(self.repo, "remote", "add", "origin", remote)
        git(self.repo, "push", "-q", "-u", "origin", "main")
        bin_dir = root / "bin"
        bin_dir.mkdir()
        for name, text in (("claude", FAKE_AGENT), ("gh", FAKE_GH)):
            (bin_dir / name).write_text(text, encoding="utf-8")
            (bin_dir / name).chmod(0o755)
        notifier = bin_dir / "notify"
        notifier.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$1\" >> {root / 'notes.txt'}\n", encoding="utf-8")
        notifier.chmod(0o755)
        self.log, self.notes = root / "log.jsonl", root / "notes.txt"
        self.env = {**{k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_AUTO_COMPACT_WINDOW"},
                    "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "FAKE_LOG": str(self.log),
                    "NOBRAINER_CONSENT_DIR": str(root / "consents"), "FAKE_PLAN": "{}",
                    "FAKE_ORIGIN": str(self.origin),
                    "FAKE_ISSUES": json.dumps([{"number": 5, "title": "Add feature", "labels": [{"name": "P1"}],
                                                "createdAt": "2026-12-01", "body": DOD}])}
        self.notifier = str(notifier)
        flow_config.set_values(flow_config.config_path(self.repo), ["init.state=ready", "tracker.mode=issues",
                                                                     "pr.open=allowed"])

    def autopilot(self, *args: str, plan: dict | None = None, issues: list | None = None) -> subprocess.CompletedProcess:
        env = dict(self.env, FAKE_PLAN=json.dumps(plan or {}))
        if issues is not None:
            env["FAKE_ISSUES"] = json.dumps(issues)
        return subprocess.run([sys.executable, str(AUTOPILOT), "--cwd", str(self.repo), "run", "--notify",
                               self.notifier, *args], capture_output=True, text=True, env=env, check=False)

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def state(self) -> dict:
        return json.loads((self.repo / ".nobrainer" / "autopilot" / "state.json").read_text(encoding="utf-8"))

    def grant(self, scope: str, base: str | None = None, decision: str = "allow") -> None:
        project = consent_store.project_identity(self.repo)
        old = os.environ.get("NOBRAINER_CONSENT_DIR")
        os.environ["NOBRAINER_CONSENT_DIR"] = self.env["NOBRAINER_CONSENT_DIR"]
        try:
            consent_store.grant(project, scope, decision, "example/demo", base, "user-message", "yes, do that", "user")
        finally:
            os.environ.pop("NOBRAINER_CONSENT_DIR") if old is None else os.environ.update(NOBRAINER_CONSENT_DIR=old)



class AutopilotTests(AutopilotCase):
    def test_the_default_is_a_dry_run_that_writes_nothing(self) -> None:
        done = self.autopilot(plan={"5": "commit"})
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("DRY_RUN: next issues item 5", done.stdout)
        self.assertIn("60 turns", done.stdout)
        self.assertFalse((self.repo / ".claude").exists())
        self.assertFalse((self.repo / ".nobrainer" / "autopilot").exists())
        self.assertFalse(any("args" in call for call in self.calls()))

    def test_a_passing_item_is_pushed_to_its_own_branch_and_left_for_a_person(self) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=false"])
        self.grant("open_pr")
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ITEM 5: READY_TO_MERGE (rounds 1, DoD PASS)", done.stdout)
        worktree = self.repo / ".claude" / "worktrees" / "autopilot-5"
        head = git(worktree, "rev-parse", "HEAD")
        self.assertEqual(head, git(self.origin, "rev-parse", "refs/heads/autopilot/5"))
        self.assertEqual(git(self.repo, "rev-parse", "main"), git(self.origin, "rev-parse", "refs/heads/main"))
        agent = next(call for call in self.calls() if "args" in call)
        self.assertIn("--max-turns", agent["args"])
        self.assertIn("--max-budget-usd", agent["args"])
        self.assertEqual("400000", agent["window"])
        gh = [call["gh"] for call in self.calls() if "gh" in call]
        self.assertTrue(any(c[:2] == ["pr", "create"] and "Fixes #5" in " ".join(c) for c in gh))
        self.assertFalse(any(c[:2] == ["pr", "merge"] for c in gh))
        self.assertEqual(1, len(self.notes.read_text(encoding="utf-8").splitlines()))
        self.assertEqual("https://github.com/example/demo/pull/42", self.state()["items"]["5"]["pr"])

    def test_a_branch_prefix_names_the_pushed_branch_but_never_the_base(self) -> None:
        flow_config.set_values(flow_config.config_path(self.repo),
                               ["pr.auto_merge=false", "autopilot.branch_prefix=release/autopilot-"])
        self.grant("open_pr")
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: READY_TO_MERGE (rounds 1, DoD PASS)", done.stdout)
        worktree = self.repo / ".claude" / "worktrees" / "autopilot-5"  # the worktree name stays
        self.assertEqual(git(worktree, "rev-parse", "HEAD"),
                         git(self.origin, "rev-parse", "refs/heads/release/autopilot-5"))
        create = next(c["gh"] for c in self.calls() if c.get("gh", [])[:2] == ["pr", "create"])
        self.assertIn("release/autopilot-5", create)
        refused = self.autopilot("--execute", "--base", "release/autopilot-6", plan={"6": "commit"},
                                 issues=[{"number": 6, "title": "Base", "labels": [], "createdAt": "2026-12-02",
                                          "body": DOD}])
        self.assertIn("ITEM 6: ERROR", refused.stdout)
        self.assertIn("push to the base branch release/autopilot-6", refused.stdout)
        self.assertNotIn("release/autopilot-6", git(self.origin, "branch", "--list", "release/*"))

    def test_three_failed_rounds_block_the_item_with_one_notification(self) -> None:
        done = self.autopilot("--execute", plan={"5": "nothing"})
        self.assertIn("ITEM 5: BLOCKED (rounds 3", done.stdout)
        self.assertEqual(3, sum("args" in call for call in self.calls()))
        self.assertEqual(1, len(self.notes.read_text(encoding="utf-8").splitlines()))

    def test_a_gate_notifies_once_and_the_queue_moves_on(self) -> None:
        issues = json.loads(self.env["FAKE_ISSUES"]) + [
            {"number": 6, "title": "Second", "labels": [{"name": "P2"}], "createdAt": "2026-12-01", "body": DOD}]
        self.env["FAKE_ISSUES"] = json.dumps(issues)
        done = self.autopilot("--execute", plan={"5": "decide", "6": "commit"})
        self.assertIn("ITEM 5: NEEDS_DECISION", done.stdout)
        self.assertIn("ITEM 6: READY_TO_MERGE", done.stdout)
        self.assertIn("needs a decision: pay for the API plan?", self.notes.read_text(encoding="utf-8"))
        before = sum("args" in call for call in self.calls())
        for claims in (self.repo / ".nobrainer" / "queue" / "claims.json",):
            claims.unlink()
        again = self.autopilot("--execute", plan={"5": "decide", "6": "commit"})
        self.assertIn("ITEM 5: still NEEDS_DECISION", again.stdout)
        self.assertEqual(before, sum("args" in call for call in self.calls()))
        self.assertEqual(1, self.notes.read_text(encoding="utf-8").count("needs a decision"))

    def test_unattended_merge_needs_the_consent_and_a_dod_pass(self) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=true"])
        self.grant("open_pr")
        self.grant("auto_merge", "main")
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED", done.stdout)
        merge = next(c["gh"] for c in self.calls() if "gh" in c and c["gh"][:2] == ["pr", "merge"])
        self.assertIn("--match-head-commit", merge)

    def test_merges_by_default_once_the_dod_is_met(self) -> None:
        self.grant("open_pr")  # opening the PR still needs its consent; the merge needs none
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED", done.stdout)

    def test_no_default_merge_while_a_thread_is_unresolved_or_auto_merge_is_off(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_UNRESOLVED"] = "1"
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: AWAITING_REVIEW", done.stdout)
        self.assertIn("review thread(s) unresolved", self.notes.read_text(encoding="utf-8"))
        self.assertFalse(any("gh" in c and c["gh"][:2] == ["pr", "merge"] for c in self.calls()))
        agents = sum("args" in c for c in self.calls())
        again = self.autopilot("--execute", plan={"5": "commit"})  # still waiting: checked, not rerun
        self.assertIn("ITEM 5: AWAITING_REVIEW (checks rechecked)", again.stdout)
        del self.env["FAKE_UNRESOLVED"]  # the thread was resolved
        last = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: MERGED (checks rechecked)", last.stdout)
        self.assertEqual(agents, sum("args" in c for c in self.calls()))  # the agent never ran again

    def test_no_default_merge_while_another_issue_the_pr_closes_has_no_pass(self) -> None:
        self.grant("open_pr")
        self.env["FAKE_CLOSES"] = "5,6"  # the PR was edited to close #6 as well
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: AWAITING_REVIEW", done.stdout)
        self.assertIn("no DoD verdict recorded for issue-6", self.notes.read_text(encoding="utf-8"))
        self.assertFalse(any("gh" in c and c["gh"][:2] == ["pr", "merge"] for c in self.calls()))

    def test_a_recorded_deny_switches_the_default_merge_off(self) -> None:
        self.grant("open_pr")
        self.grant("auto_merge", decision="deny")
        done = self.autopilot("--execute", plan={"5": "commit"})
        self.assertIn("ITEM 5: READY_TO_MERGE", done.stdout)
        self.assertFalse(any("gh" in c and c["gh"][:2] == ["pr", "merge"] for c in self.calls()))

    def test_no_merge_without_a_dod_pass(self) -> None:
        flow_config.set_values(flow_config.config_path(self.repo), ["pr.auto_merge=true"])
        self.grant("open_pr")
        self.grant("auto_merge", "main")
        self.autopilot("--execute", plan={"5": "nothing"})
        self.assertFalse(any("gh" in c and c["gh"][:2] == ["pr", "merge"] for c in self.calls()))


if __name__ == "__main__":
    unittest.main()
