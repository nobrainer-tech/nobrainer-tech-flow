"""Routine setup (plan, consent, apply, readback, one per repository and kind) and one routine run."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
ROUTINES = SCRIPTS / "flow_routines.py"
RUN = SCRIPTS / "routine_run.py"
sys.path.insert(0, str(SCRIPTS))

import consent_store  # noqa: E402
import routine_run  # noqa: E402
import routine_templates  # noqa: E402

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
PROJECT = "github.com/example/demo"

FAKE_GH = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    state_path = os.environ["FAKE_GH_STATE"]
    state = json.load(open(state_path))
    args = sys.argv[1:]
    with open(state_path + ".log", "a") as log:
        log.write(" ".join(args) + "\\n")
    def out(value):
        print(json.dumps(value))
    if args[:2] == ["pr", "list"]:
        out(state["prs"])
    elif args[:2] == ["pr", "view"]:
        out(next(p for p in state["prs"] if str(p["number"]) == args[2]))
    elif args[:2] == ["issue", "list"]:
        out(state["issues"])
    elif args[:2] == ["issue", "view"]:
        out(next(i for i in state["issues"] + state.get("more", []) if str(i["number"]) == args[2]))
    elif args[0] == "api" and "-X" not in args:
        path = args[1].split("?")[0]
        if path == "user":
            out({"login": "flow-bot"})
        elif path.endswith("/comments") and "--paginate" in args:
            items = state["comments"].get(path.split("/")[-2], [])
            for start in range(0, max(len(items), 1), 100):
                print(json.dumps(items[start:start + 100]))
        elif path.endswith("/permission"):
            out({"permission": "admin"})
        elif path.endswith("/comments"):
            number = path.split("/")[-2]
            out(state["comments"].get(number, [])[:100])  # one page, as GitHub sends it
        else:
            number = path.split("/")[-1]
            issue = next(i for i in state["issues"] if str(i["number"]) == number)
            out({"body": issue["body"], "author_association": "OWNER", "user": {"login": "owner"}})
    elif args[0] == "api" and os.environ.get("FAKE_WRITE_DENIED"):
        sys.exit("HTTP 403: Resource not accessible by integration")
    elif args[0] == "api":
        body = json.loads(sys.stdin.read())["body"]
        path = args[3]
        if args[2] == "POST":
            number = path.split("/")[-2]
            state["comments"].setdefault(number, []).append({"id": len(state["comments"]) + 100, "body": body,
                                                             "user": {"login": "flow-bot"}})
        else:
            cid = int(path.split("/")[-1])
            for comments in state["comments"].values():
                for comment in comments:
                    if comment["id"] == cid:
                        comment["body"] = body
        json.dump(state, open(state_path, "w"))
        out({})
    else:
        sys.exit("fake gh: unsupported " + " ".join(args))
''')

FAKE_CRONTAB = textwrap.dedent('''\
    #!/bin/sh
    if [ "$1" = "-l" ]; then
      [ -f "$FAKE_CRONTAB_FILE" ] || { echo "no crontab for tester" >&2; exit 1; }
      cat "$FAKE_CRONTAB_FILE"
    else
      cat > "$FAKE_CRONTAB_FILE"
    fi
''')


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *IDENTITY, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


class RoutineCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.bare = root / "origin.git"
        git(root, "init", "-q", "--bare", "-b", "main", str(self.bare))
        self.repo = root / "demo"
        git(root, "init", "-q", "-b", "main", str(self.repo))
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        git(self.repo, "remote", "add", "origin", "https://github.com/example/demo.git")
        git(self.repo, "config", "remote.origin.pushurl", str(self.bare))
        bin_dir = self.bin_dir = root / "bin"
        bin_dir.mkdir()
        for name, text in (("gh", FAKE_GH), ("crontab", FAKE_CRONTAB)):
            (bin_dir / name).write_text(text, encoding="utf-8")
            (bin_dir / name).chmod(0o755 | stat.S_IXUSR)
        self.state = root / "gh-state.json"
        self.state.write_text(json.dumps({"prs": [], "issues": [], "comments": {}}), encoding="utf-8")
        self.crontab = root / "crontab.txt"
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                    "NOBRAINER_CONSENT_DIR": str(root / "consents"), "FAKE_GH_STATE": str(self.state),
                    "FAKE_CRONTAB_FILE": str(self.crontab)}
        self.env.pop("FLOW_CRONTAB", None)

    def routines(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROUTINES), "--cwd", str(self.repo), *args], capture_output=True,
                              text=True, env=self.env, check=False)

    def grant(self, scope: str = "routines") -> None:
        old = os.environ.get("NOBRAINER_CONSENT_DIR")
        os.environ["NOBRAINER_CONSENT_DIR"] = self.env["NOBRAINER_CONSENT_DIR"]
        try:
            project = consent_store.project_identity(self.repo)
            consent_store.grant(project, scope, "allow", project, None, "user-message",
                                "yes, set up the review routines", "user")
        finally:
            if old is None:
                os.environ.pop("NOBRAINER_CONSENT_DIR")
            else:
                os.environ["NOBRAINER_CONSENT_DIR"] = old


class SetupTests(RoutineCase):
    def test_plan_is_a_dry_run_and_issue_review_needs_the_issue_tracker(self) -> None:
        done = self.routines("plan")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("ROUTINE pr-review -> github: NEW", done.stdout)
        self.assertIn("ROUTINE issue-review -> github: SKIPPED", done.stdout)
        self.assertIn("DRY_RUN", done.stdout)
        self.assertFalse((self.repo / ".github").exists())

    def test_apply_needs_the_recorded_consent_and_writes_nothing_without_it(self) -> None:
        done = self.routines("apply", "--kind", "pr-review")
        self.assertEqual(3, done.returncode)
        self.assertIn("CONSENT_MISSING: routines", done.stderr)
        self.assertFalse((self.repo / ".github").exists())

    def test_apply_writes_reads_back_and_never_doubles(self) -> None:
        self.grant()
        self.grant("issues")
        done = self.routines("apply", "--kind", "pr-review", "--agent", "claude-code")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("APPLIED", done.stdout)
        self.assertIn("SECRET_NEEDED: ANTHROPIC_API_KEY", done.stdout)
        path = self.repo / ".github" / "workflows" / "flow-pr-review.yml"
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# flow-routine: pr-review"))
        for expected in ("pull_request:", "pull_request_review:", "schedule:", "secrets.ANTHROPIC_API_KEY",
                         "routine_run.py\" pr-review --comment --comment-consent-at-install", "issues: write"):
            self.assertIn(expected, text)
        again = self.routines("apply", "--kind", "pr-review", "--agent", "claude-code")
        self.assertIn("pr-review -> github: EXISTS", again.stdout)
        path.write_text(text + "# my edit\n", encoding="utf-8")
        edited = self.routines("apply", "--kind", "pr-review", "--agent", "claude-code")
        self.assertIn("EXISTS_DIFFERENT", edited.stdout)
        self.assertTrue(path.read_text(encoding="utf-8").endswith("# my edit\n"))
        elsewhere = self.routines("plan", "--target", "cron", "--kind", "pr-review")
        self.assertIn("EXISTS_ELSEWHERE", elsewhere.stdout)

    def test_crontab_routine_for_claude_code_is_tagged_and_deduplicated(self) -> None:
        self.grant()
        done = self.routines("apply", "--target", "claude-code", "--kind", "pr-review")
        self.assertEqual(0, done.returncode, done.stderr)
        line = self.crontab.read_text(encoding="utf-8").strip()
        self.assertTrue(line.startswith("17 6 * * * cd "))
        self.assertIn("--agent claude-code", line)
        self.assertTrue(line.endswith(f"# flow-routine: pr-review {PROJECT}"))
        self.assertIn("EXISTS", self.routines("apply", "--target", "claude-code", "--kind", "pr-review").stdout)
        self.assertEqual(1, len(self.crontab.read_text(encoding="utf-8").splitlines()))
        self.assertIn("EXISTS_ELSEWHERE", self.routines("plan", "--target", "github", "--kind", "pr-review").stdout)
        self.assertFalse((self.repo / ".github").exists())

    def test_templates_hold_no_secret_value(self) -> None:
        for kind in routine_templates.KINDS:
            for agent in routine_templates.AGENTS:
                text = routine_templates.workflow(kind, "9.9.9", agent)
                self.assertNotRegex(text, r"sk-[A-Za-z0-9]|ghp_[A-Za-z0-9]")
                if agent != "none":
                    self.assertIn(f"secrets.{routine_templates.SECRETS[agent]}", text)
                    self.assertIn("contents: write", text)
                else:
                    self.assertIn("contents: read", text)


def seed_pull_requests(self: RoutineCase) -> None:
    """A pushed feature head as PR 1, the same head from a fork as PR 2, issues 5 and 6."""
    git(self.repo, "push", "-q", str(self.bare), "main")
    git(self.repo, "checkout", "-q", "-b", "feature")
    (self.repo / "feature.txt").write_text("done\n", encoding="utf-8")
    git(self.repo, "add", "feature.txt")
    git(self.repo, "commit", "-q", "-m", "feature")
    head = git(self.repo, "rev-parse", "HEAD")
    git(self.repo, "push", "-q", str(self.bare), "HEAD:refs/pull/1/head")
    git(self.repo, "checkout", "-q", "main")
    git(self.repo, "config", "remote.origin.url", str(self.bare))
    state = {"prs": [{"number": 1, "title": "Feature", "headRefOid": head, "isCrossRepository": False,
                      "body": "Fixes #5"},
                     {"number": 2, "title": "From a fork", "headRefOid": head, "isCrossRepository": True,
                      "body": "Fixes #5"}],
             "issues": [{"number": 5, "title": "Feature", "labels": [], "createdAt": "2026-12-01",
                         "body": "## DoD\n- [ ] file exists `$ test -f feature.txt`\n"},
                        {"number": 6, "title": "Vague", "labels": [], "createdAt": "2026-12-01", "body": "x"}],
             "comments": {}}
    self.state.write_text(json.dumps(state), encoding="utf-8")


class RunTests(RoutineCase):
    def setUp(self) -> None:
        super().setUp()
        seed_pull_requests(self)

    def run_routine(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(RUN), *args, "--cwd", str(self.repo)], capture_output=True,
                              text=True, env=self.env, check=False)

    def test_pr_review_checks_the_dod_on_the_head_and_skips_forks(self) -> None:
        self.grant("issues")
        done = self.run_routine("pr-review", "--comment")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("PR #1: DOD_PASS", done.stdout)
        self.assertIn("[comment POSTED]", done.stdout)
        self.assertIn("PR #2: FORK_SKIPPED", done.stdout)
        self.assertEqual(1, len(git(self.repo, "worktree", "list").splitlines()))
        self.assertFalse((self.repo / "feature.txt").exists())
        again = self.run_routine("pr-review", "--comment", "--pr", "1")
        self.assertIn("[comment UNCHANGED]", again.stdout)
        comments = json.loads(self.state.read_text(encoding="utf-8"))["comments"]["1"]
        self.assertEqual(1, len(comments))
        self.assertIn("does not block", comments[0]["body"])

    def test_issue_review_lists_missing_dods_and_respects_a_pending_proposal(self) -> None:
        state = json.loads(self.state.read_text(encoding="utf-8"))
        state["comments"]["6"] = [{"id": 1, "body": "<!-- flow-dod-proposal -->\n## DoD\n- [ ] ..."}]
        self.state.write_text(json.dumps(state), encoding="utf-8")
        self.grant("issues")
        done = self.run_routine("issue-review", "--comment")
        self.assertIn("ISSUE #5: DOD_PRESENT", done.stdout)
        self.assertIn("ISSUE #6: NO_DOD", done.stdout)
        self.assertIn("[comment PROPOSAL_PENDING]", done.stdout)

    def test_the_agent_starts_headless_with_caps_and_the_launch_window(self) -> None:
        fake = self.bin_dir / "claude"
        fake.write_text("#!/bin/sh\nprintf 'ARGS:%s\\n' \"$*\"\n"
                        "printf 'WINDOW:%s\\n' \"$CLAUDE_CODE_AUTO_COMPACT_WINDOW\"\n", encoding="utf-8")
        fake.chmod(0o755)
        env = {key: value for key, value in self.env.items() if key != "CLAUDE_CODE_AUTO_COMPACT_WINDOW"}
        done = subprocess.run([sys.executable, str(RUN), "issue-review", "--agent", "claude-code", "--max-turns", "3",
                               "--cwd", str(self.repo)], capture_output=True, text=True, env=env, check=False)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("--max-turns 3", done.stdout)
        self.assertIn("--max-budget-usd", done.stdout)
        self.assertIn("WINDOW:400000", done.stdout)
        self.assertIn("AGENT claude-code: exit 0", done.stdout)

    def test_headless_commands_carry_the_caps(self) -> None:
        caps = {"max_turns": 7, "max_budget_usd": 1.5}
        claude = routine_run.headless_command("claude-code", "do it", caps)
        self.assertEqual(["claude", "-p", "do it"], claude[:3])
        self.assertIn("--max-turns", claude)
        self.assertIn("--max-budget-usd", claude)
        codex = routine_run.headless_command("codex", "do it", caps)
        self.assertEqual(["codex", "exec"], codex[:2])
        self.assertIn("workspace-write", codex)


if __name__ == "__main__":
    unittest.main()
