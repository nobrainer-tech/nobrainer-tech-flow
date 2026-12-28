"""Flow config v2: schema, v1 migration, worktree-safe state, tracker exclusion and consents."""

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
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))


import consent_store  # noqa: E402
import decision_config  # noqa: E402
import flow_config  # noqa: E402

V1 = {"schema_version": 1, "provider": "jev", "mode": "shadow", "model": "jev-latest",
      "timeout_seconds": 10, "max_calls_per_run": 3}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def make_repo(root: Path) -> Path:
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "init")
    return repo


class SchemaTests(unittest.TestCase):
    def test_default_document_is_valid_and_carries_flows_context_policy(self) -> None:
        document = flow_config.validate(json.loads(json.dumps(flow_config.DEFAULT)))
        self.assertEqual(2, document["schema_version"])
        self.assertEqual({"compact_after_task_tokens": 200_000, "safety_window_tokens": 400_000,
                          "large_task_window_tokens": 600_000}, document["context"])
        self.assertEqual("files", document["tracker"]["mode"])
        self.assertTrue(document["pr"]["auto_merge"])
        self.assertIsNone(document["decisions"])
        self.assertEqual({}, document["consents"])

    def test_json_schema_matches_the_reference_validator(self) -> None:
        schema = json.loads((ROOT / "schemas" / "flow.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(flow_config.DEFAULT), set(schema["required"]))
        self.assertEqual(set(flow_config.DEFAULT), set(schema["properties"]))

        def node(path):
            current = schema
            for key in path:
                current = current["properties"][key]
            return current

        for path, values in flow_config.ENUMS.items():
            with self.subTest(path=path):
                self.assertEqual(list(values), node(path)["enum"])
        for section, value in flow_config.DEFAULT.items():
            if isinstance(value, dict) and value:
                with self.subTest(section=section):
                    self.assertEqual(set(value), set(node((section,))["required"]))
        self.assertEqual(0, schema["properties"]["consents"]["maxProperties"])

    def test_invalid_documents_are_rejected_with_a_reason(self) -> None:
        cases = {
            "unknown version": {"schema_version": 3},
            "unknown key": {"extra": True},
            "bad tracker": {"tracker": {"mode": "jira", "priorities": False}},
            "priorities without issues": {"tracker": {"mode": "files", "priorities": True}},
            "window too small": {"context": {"compact_after_task_tokens": 5000, "safety_window_tokens": None,
                                             "large_task_window_tokens": None}},
            "compact above window": {"context": {"compact_after_task_tokens": 600000, "safety_window_tokens": 400000,
                                                 "large_task_window_tokens": 600000}},
            "large below window": {"context": {"compact_after_task_tokens": 200000, "safety_window_tokens": 400000,
                                               "large_task_window_tokens": 300000}},
            "context key missing": {"context": {"compact_after_task_tokens": None, "safety_window_tokens": None}},
            "consent in the repository": {"consents": {"auto_merge": {"decision": "allow"}}},
            "optional checks as text": {"pr": {"open": "ask", "auto_merge": True, "optional_checks": "review"}},
            "optional check without a name": {"pr": {"open": "ask", "auto_merge": True, "optional_checks": [None]}},
            "too many workers": {"workers": {"series": "reuse", "max_parallel": 99}},
            "empty branch prefix": {"autopilot": {"branch_prefix": ""}},
            "branch prefix with dots": {"autopilot": {"branch_prefix": "release/../main-"}},
            "branch prefix with a space": {"autopilot": {"branch_prefix": "release autopilot-"}},
            "branch prefix with a double slash": {"autopilot": {"branch_prefix": "release//"}},
        }
        for name, change in cases.items():
            with self.subTest(name):
                document = json.loads(json.dumps(flow_config.DEFAULT))
                document.update(change)
                with self.assertRaises(flow_config.ConfigError):
                    flow_config.validate(document)


    def test_a_file_without_the_autopilot_section_keeps_the_default_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "flow.json"
            document = json.loads(json.dumps(flow_config.DEFAULT))
            del document["autopilot"]
            path.write_text(json.dumps(document), encoding="utf-8")
            status, loaded = flow_config.load(path)
            self.assertEqual("V2", status)
            self.assertEqual({"branch_prefix": "autopilot/"}, loaded["autopilot"])
            flow_config.set_values(path, ["autopilot.branch_prefix=release/autopilot-"])
            self.assertEqual("release/autopilot-", flow_config.load(path)[1]["autopilot"]["branch_prefix"])

    def test_a_file_without_optional_checks_stays_valid_and_every_check_counts(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "flow.json"
            document = json.loads(json.dumps(flow_config.DEFAULT))
            del document["pr"]["optional_checks"]
            path.write_text(json.dumps(document), encoding="utf-8")
            status, loaded = flow_config.load(path)
            self.assertEqual(("V2", []), (status, loaded["pr"]["optional_checks"]))


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / ".nobrainer" / "flow.json"
        self.path.parent.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_v1_moves_into_decisions_once_and_keeps_ask_once(self) -> None:
        original = json.dumps(V1, indent=2) + "\n"
        self.path.write_text(original, encoding="utf-8")
        self.assertEqual("MIGRATED", flow_config.migrate_file(self.path))
        migrated = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(2, migrated["schema_version"])
        self.assertEqual({k: V1[k] for k in flow_config.DECISION_KEYS}, migrated["decisions"])
        self.assertEqual(original, self.path.with_name("flow.json.v1").read_text(encoding="utf-8"))
        # Idempotent: a second run changes nothing.
        before = self.path.read_bytes()
        self.assertEqual("ALREADY_V2", flow_config.migrate_file(self.path))
        self.assertEqual(before, self.path.read_bytes())
        # Ask-once: the decisions question stays answered after the upgrade.
        result = decision_config.read(self.path)
        self.assertEqual(("CONFIGURED", "jev"), (result["status"], result["config"]["provider"]))
        command = [sys.executable, str(SCRIPTS / "decision_config.py"), "--config", str(self.path), "setup", "--non-interactive"]
        self.assertEqual(0, subprocess.run(command, capture_output=True).returncode)
        self.assertEqual(before, self.path.read_bytes())

    def test_implicit_upgrades_keep_the_v1_bytes(self) -> None:
        original = json.dumps(V1, indent=2) + "\n"
        for writer in (lambda: flow_config.set_values(self.path, ["tracker.mode=off"]),
                       lambda: decision_config.configure(self.path, "core", "off", None, 10, 0)):
            with self.subTest(writer=writer):
                self.path.write_text(original, encoding="utf-8")
                self.path.with_name("flow.json.v1").unlink(missing_ok=True)
                writer()
                self.assertEqual(2, json.loads(self.path.read_text(encoding="utf-8"))["schema_version"])
                self.assertEqual(original, self.path.with_name("flow.json.v1").read_text(encoding="utf-8"))

    def test_invalid_or_unknown_files_are_never_overwritten(self) -> None:
        for content in ('{"schema_version": 1, "provider": "nope"}', '{"schema_version": 9}', "not json"):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")
                self.assertEqual("INVALID_UNCHANGED", flow_config.migrate_file(self.path))
                with self.assertRaises(flow_config.ConfigError):
                    flow_config.set_values(self.path, ["tracker.mode=off"])
                with self.assertRaises(ValueError):
                    decision_config.configure(self.path, "core", "off", None, 10, 0)
                self.assertEqual(content, self.path.read_text(encoding="utf-8"))

    def test_decisions_question_is_still_open_in_a_fresh_v2_file(self) -> None:
        flow_config.set_values(self.path, ["init.state=ready"])
        self.assertFalse(decision_config.read(self.path)["configured"])
        decision_config.configure(self.path, "core", "off", None, 10, 0)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual("ready", saved["init"]["state"])
        self.assertEqual("core", saved["decisions"]["provider"])

    def test_set_validates_before_writing(self) -> None:
        flow_config.set_values(self.path, ["tracker.mode=issues", "tracker.priorities=true"])
        before = self.path.read_bytes()
        for bad in (["tracker.mode=jira"], ["nope.key=1"], ["consents.x=1"], ["schema_version=3"]):
            with self.subTest(bad=bad), self.assertRaises(flow_config.ConfigError):
                flow_config.set_values(self.path, bad)
        self.assertEqual(before, self.path.read_bytes())


class WorktreeStateTests(unittest.TestCase):
    def test_state_lives_in_the_main_checkout_and_stays_out_of_git(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo = make_repo(Path(raw))
            tree = repo / ".claude" / "worktrees" / "task"
            git(repo, "worktree", "add", "-q", "-b", "task", str(tree))
            expected = repo.resolve() / ".nobrainer" / "flow.json"
            self.assertEqual(expected, flow_config.config_path(tree).resolve())
            self.assertEqual(expected, flow_config.config_path(repo).resolve())
            self.assertEqual("EXCLUDED", flow_config.exclude_state(tree))
            self.assertEqual("ALREADY_EXCLUDED", flow_config.exclude_state(repo))
            flow_config.set_values(flow_config.config_path(tree), ["tracker.mode=files"])
            (repo / ".nobrainer" / "tasks").mkdir()
            (repo / ".nobrainer" / "tasks" / "t1.md").write_text("task", encoding="utf-8")
            self.assertNotIn(".nobrainer", git(repo, "status", "--porcelain", "--untracked-files=all"))

    def test_a_separate_git_dir_still_shares_one_state_folder(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            repo = base / "repo"
            subprocess.run(["git", "init", "-q", "-b", "main", "--separate-git-dir", str(base / "meta"), str(repo)],
                           check=True, capture_output=True)
            git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty",
                "-m", "init")
            tree = base / "tree"
            git(repo, "worktree", "add", "-q", "-b", "task", str(tree))
            self.assertEqual(flow_config.config_path(repo).resolve(), flow_config.config_path(tree).resolve())
            self.assertEqual((base / "meta" / "nobrainer" / "flow.json").resolve(), flow_config.config_path(tree).resolve())

    def test_outside_git_the_state_is_local(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            self.assertEqual(folder.resolve() / ".nobrainer", flow_config.state_dir(folder).resolve())
            self.assertEqual("NOT_A_GIT_REPOSITORY", flow_config.exclude_state(folder))


class ConsentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"NOBRAINER_CONSENT_DIR": str(Path(self.tmp.name) / "store")})
        self.env.start()
        self.project = "github.com/example/shop"

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def grant(self, **changes):
        values = dict(project=self.project, scope="auto_merge", decision="allow", target="example/shop",
                      base_branch="main", evidence_source="user-message",
                      evidence_text="yes, merge on your own after DoD and green CI", actor="user")
        values.update(changes)
        return consent_store.grant(**values)

    def test_missing_consent_denies_and_a_user_grant_allows(self) -> None:
        self.assertEqual((False, "CONSENT_MISSING: auto_merge"), consent_store.check(self.project, "auto_merge"))
        self.grant()
        self.assertTrue(consent_store.check(self.project, "auto_merge", "example/shop", "main")[0])
        store = consent_store.store_file(self.project)
        self.assertTrue(store.is_file())
        self.assertNotIn(str(ROOT), str(store))

    def test_branch_scopes_bind_one_base_branch(self) -> None:
        with self.assertRaises(flow_config.ConfigError):
            self.grant(base_branch=None)
        self.grant()
        target = "example/shop"
        self.assertEqual("CONSENT_BRANCH_REQUIRED", consent_store.check(self.project, "auto_merge", target)[1].split(":")[0])
        self.assertFalse(consent_store.check(self.project, "auto_merge", target, base_branch="release")[0])
        self.assertTrue(consent_store.check(self.project, "auto_merge", target, base_branch="main")[0])
        self.assertEqual("CONSENT_TARGET_REQUIRED",
                         consent_store.check(self.project, "auto_merge", base_branch="main")[1].split(":")[0])

    def test_paths_compare_exactly_and_repositories_without_case(self) -> None:
        self.grant(scope="wiki_write", target="/wiki/Approved", base_branch=None)
        self.assertTrue(consent_store.check(self.project, "wiki_write", "/wiki/Approved")[0])
        self.assertFalse(consent_store.check(self.project, "wiki_write", "/wiki/approved")[0])
        self.grant(scope="issues", target="Example/Shop", base_branch=None)
        self.assertTrue(consent_store.check(self.project, "issues", "example/shop")[0])

    def test_scope_change_denial_and_revoke(self) -> None:
        self.grant()
        allowed, reason = consent_store.check(self.project, "auto_merge", "example/other")
        self.assertFalse(allowed)
        self.assertIn("CONSENT_SCOPE_CHANGED", reason)
        self.assertFalse(consent_store.check(self.project, "auto_merge", "example/shop", "release")[0])
        self.grant(decision="deny")
        self.assertEqual((False, "CONSENT_DENIED: auto_merge"),
                         consent_store.check(self.project, "auto_merge", "example/shop", base_branch="main"))
        self.assertTrue(consent_store.revoke(self.project, "auto_merge"))
        self.assertFalse(consent_store.check(self.project, "auto_merge")[0])

    def test_a_grant_needs_the_users_words(self) -> None:
        for changes in ({"evidence_source": "repository"}, {"evidence_text": ""}, {"evidence_text": "y"},
                        {"scope": "everything"}, {"target": ""}):
            with self.subTest(changes=changes), self.assertRaises(flow_config.ConfigError):
                self.grant(**changes)
        self.assertFalse(consent_store.store_file(self.project).exists())

    def test_terminal_evidence_refuses_without_a_terminal(self) -> None:
        command = [sys.executable, str(SCRIPTS / "consent_store.py"), "--project", self.project, "grant",
                   "--scope", "issues", "--target", "example/shop", "--evidence-source", "terminal"]
        done = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              env={**os.environ})
        self.assertEqual(2, done.returncode)
        self.assertIn("interactive terminal", done.stderr)

    def test_cli_check_exit_codes(self) -> None:
        base = [sys.executable, str(SCRIPTS / "consent_store.py"), "--project", self.project]
        check = base + ["check", "--scope", "issues", "--target", "example/shop"]
        self.assertEqual(3, subprocess.run(check, capture_output=True).returncode)
        grant = base + ["grant", "--scope", "issues", "--target", "example/shop", "--evidence-source",
                        "user-message", "--evidence-text", "tak, zakładaj issues w tym repo"]
        self.assertEqual(0, subprocess.run(grant, capture_output=True).returncode)
        self.assertEqual(0, subprocess.run(check, capture_output=True).returncode)


if __name__ == "__main__":
    unittest.main()
