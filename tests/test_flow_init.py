"""Init contract, wiki detection order and the 48-hour wiki tidy."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "nobrainer-tech-flow" / "scripts"
WIKI_SCRIPTS = ROOT / "skills" / "nobrainer-wiki" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(WIKI_SCRIPTS))

import flow_config  # noqa: E402
import flow_gates  # noqa: E402
import flow_init  # noqa: E402
import wiki_tidy  # noqa: E402

GOOD_WIKI = {
    "WIKI.md": "# Rules\n",
    "index.md": "---\nokf_version: \"0.3\"\n---\n\n# Pages\n\n- [Cadence](/pages/cadence.md) - Weekly.\n",
    "log.md": "# Log\n\n## 2026-11-20\n- **Creation**: one.\n",
    "pages/cadence.md": "---\ntype: Decision\n---\nWeekly.\n",
}


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class InitCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.wiki = base / "wiki"
        write(self.wiki, GOOD_WIKI)
        self.home = base / "home"
        self.home.mkdir()
        self.env = mock.patch.dict(os.environ, {"NOBRAINER_CONSENT_DIR": str(base / "consents"),
                                                "NOBRAINER_WIKI_ROOTS": "", "HOME": str(self.home)})
        self.env.start()
        os.environ["XDG_STATE_HOME"] = str(base / "state")

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def start_tidy(self, repo: Path) -> str | None:
        """Start the tidy and wait for its process: it writes into the folder that tearDown removes."""
        started, popen = [], subprocess.Popen

        def record(*args, **kwargs):
            started.append(popen(*args, **kwargs))
            return started[-1]

        with mock.patch.object(subprocess, "Popen", record):
            line = flow_gates.wiki_tidy_start(str(repo))
        for process in started:
            process.wait(timeout=60)
        return line

    def init(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "flow_init.py"), "--cwd", str(self.repo), *args],
                              capture_output=True, text=True, input=stdin, env={**os.environ})


class ContractTests(InitCase):
    def test_every_question_has_a_safe_default_that_needs_no_consent(self) -> None:
        for question in flow_init.QUESTIONS:
            with self.subTest(question["id"]):
                self.assertIn(question["default"], question["choices"])
                self.assertIsNone((question["consent"] or {}).get(question["default"]))
                if question["key"] is None:  # the wiki place decides a path, not a config value
                    continue
                key = question["key"].split(".")
                node = flow_config.DEFAULT
                for part in key:
                    node = node[part]  # every key exists in the v2 document

    def test_chat_and_terminal_share_one_contract(self) -> None:
        printed = json.loads(self.init("questions").stdout)["questions"]
        self.assertEqual([q["id"] for q in flow_init.QUESTIONS], [q["id"] for q in printed])

    def test_defaults_preview_then_save_and_read_back(self) -> None:
        self.assertIn("INIT_NEEDED: missing", self.init("status").stdout)
        preview = self.init("apply", "--defaults", "--wiki-path", str(self.wiki))
        self.assertIn("PREVIEW", preview.stdout)
        self.assertFalse(flow_config.config_path(self.repo).exists())
        saved = self.init("apply", "--defaults", "--wiki-path", str(self.wiki), "--yes")
        self.assertEqual(0, saved.returncode, saved.stderr)
        self.assertIn("read back: init ready", saved.stdout)
        self.assertNotIn("CONSENT_NEEDED", saved.stdout)
        status, document = flow_config.load(flow_config.config_path(self.repo))
        self.assertEqual(("V2", "connected", str(self.wiki.resolve())),
                         (status, document["wiki"]["state"], document["wiki"]["path"]))
        self.assertEqual("files", document["tracker"]["mode"])
        self.assertIn("/.nobrainer/", (self.repo / ".git" / "info" / "exclude").read_text(encoding="utf-8"))

    def test_chat_answers_that_need_consent_say_so(self) -> None:
        answers = Path(self.tmp.name) / "answers.json"
        answers.write_text(json.dumps({"tracker": "issues", "priorities": True, "auto_merge": True}), encoding="utf-8")
        saved = self.init("apply", "--answers", str(answers), "--yes")
        for scope in ("issues", "priorities"):
            self.assertIn(f"CONSENT_NEEDED: {scope}", saved.stdout)
        self.assertNotIn("CONSENT_NEEDED: auto_merge", saved.stdout)
        answers.write_text(json.dumps({"tracker": "jira"}), encoding="utf-8")
        self.assertEqual(2, self.init("apply", "--answers", str(answers), "--yes").returncode)

    def test_no_terminal_means_nothing_saved(self) -> None:
        done = self.init("wizard", stdin="")
        self.assertEqual(3, done.returncode)
        self.assertIn("INIT_PENDING", done.stdout)
        self.assertFalse(flow_config.config_path(self.repo).exists())


class WikiDetectionTests(InitCase):
    def test_detection_order(self) -> None:
        in_repo = self.repo / "docs" / "wiki"
        write(in_repo, {"index.md": "# Pages\n"})
        (self.repo / "AGENTS.md").write_text(f"Read `{self.wiki}/WIKI.md` first.\n", encoding="utf-8")
        explicit = Path(self.tmp.name) / "explicit"
        write(explicit, {"WIKI.md": "x"})
        sources = [c["source"] for c in flow_init.detect_wiki(self.repo, str(explicit))]
        self.assertEqual(["user path", "project instructions (AGENTS.md)", "beside the repository", "home wiki",
                          "inside the repository (docs/wiki)"], sources)
        flow_config.set_values(flow_config.config_path(self.repo), [f'wiki.path="{self.wiki}"'])
        sources = [c["source"] for c in flow_init.detect_wiki(self.repo)]
        self.assertEqual("saved wiki.path", sources[0])

    def test_relative_paths_are_saved_absolute(self) -> None:
        write(self.repo / "knowledge", {"WIKI.md": "x"})
        saved = self.init("apply", "--defaults", "--wiki-path", "knowledge", "--yes")
        self.assertEqual(0, saved.returncode, saved.stderr)
        _, document = flow_config.load(flow_config.config_path(self.repo))
        self.assertTrue(Path(document["wiki"]["path"]).is_absolute())
        self.assertEqual((self.repo / "knowledge").resolve(), Path(document["wiki"]["path"]))

    def test_missing_wiki_is_reported_not_invented(self) -> None:
        self.assertEqual([], [c for c in flow_init.detect_wiki(self.repo) if c["exists"]])
        saved = self.init("apply", "--defaults", "--yes")
        self.assertEqual(0, saved.returncode, saved.stderr)
        _, document = flow_config.load(flow_config.config_path(self.repo))
        self.assertEqual(("pending", None), (document["wiki"]["state"], document["wiki"]["path"]))


class TidyTests(InitCase):
    def test_due_lock_and_stamp(self) -> None:
        state = wiki_tidy.default_state(self.wiki)
        self.assertEqual((True, "no tidy recorded yet"), wiki_tidy.is_due(self.wiki, 48))
        result = wiki_tidy.run(self.wiki, "audit")
        self.assertEqual("DONE", result["status"])
        self.assertFalse(result["okf_conformant"])  # "- " entries in index and log
        self.assertEqual(GOOD_WIKI["index.md"], (self.wiki / "index.md").read_text(encoding="utf-8"))  # audit wrote nothing
        self.assertFalse((self.wiki / ".okf").exists())  # no stamp, report or lock in the wiki
        self.assertTrue((state / "last-tidy").exists())
        self.assertFalse(wiki_tidy.is_due(self.wiki, 48)[0])
        old = (datetime.now(timezone.utc) - timedelta(hours=49)).isoformat()
        (state / "last-tidy").write_text(old + "\n", encoding="utf-8")
        self.assertTrue(wiki_tidy.is_due(self.wiki, 48)[0])
        fd = wiki_tidy.acquire(state)
        try:
            self.assertEqual((False, "another tidy run holds the lock"), wiki_tidy.is_due(self.wiki, 48))
            self.assertEqual({"status": "LOCKED"}, wiki_tidy.run(self.wiki, "audit"))
        finally:
            os.close(fd)
            (state / "tidy.lock").unlink()

    def test_a_run_that_waited_rechecks_the_stamp_under_the_lock(self) -> None:  # review finding 17
        state = Path(self.tmp.name) / "tidy-state"
        self.assertTrue(wiki_tidy.is_due(self.wiki, 48, state)[0])  # both startups saw it due
        self.assertEqual("DONE", wiki_tidy.run(self.wiki, "audit", state, 48)["status"])
        self.assertEqual({"status": "NOT_DUE"}, wiki_tidy.run(self.wiki, "audit", state, 48))

    def test_mechanical_mode_fixes_formats_only(self) -> None:
        page_before = (self.wiki / "pages" / "cadence.md").read_bytes()
        result = wiki_tidy.run(self.wiki, "mechanical")
        self.assertTrue(result["okf_conformant"], result["conformance"])
        self.assertIn("* [Cadence](/pages/cadence.md) - Weekly.", (self.wiki / "index.md").read_text(encoding="utf-8"))
        log = (self.wiki / "log.md").read_text(encoding="utf-8")
        self.assertIn("* **Tidy**:", log)
        self.assertLess(log.index("* **Tidy**"), log.index("## 2026-11-20"))
        self.assertEqual(page_before, (self.wiki / "pages" / "cadence.md").read_bytes())

    @unittest.skipIf(os.name == "nt", "symlinks need extra rights on Windows")
    def test_mechanical_mode_keeps_a_linked_index_linked(self) -> None:
        shared = self.wiki / "shared" / "index-source.md"
        shared.parent.mkdir()
        (self.wiki / "index.md").replace(shared)
        (self.wiki / "index.md").symlink_to(shared)
        wiki_tidy.run(self.wiki, "mechanical")
        self.assertTrue((self.wiki / "index.md").is_symlink())
        self.assertIn("* [Cadence]", shared.read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "symlinks need extra rights on Windows")
    def test_mechanical_mode_never_writes_through_a_link_out_of_the_wiki(self) -> None:
        outside = Path(self.tmp.name) / "elsewhere.md"
        (self.wiki / "index.md").replace(outside)
        before = outside.read_bytes()
        (self.wiki / "index.md").symlink_to(outside)
        wiki_tidy.run(self.wiki, "mechanical")
        self.assertTrue((self.wiki / "index.md").is_symlink())
        self.assertEqual(before, outside.read_bytes())

    def test_mechanical_mode_keeps_file_permissions(self) -> None:
        index = self.wiki / "index.md"
        os.chmod(index, 0o644)
        wiki_tidy.run(self.wiki, "mechanical")
        self.assertIn("* [Cadence]", index.read_text(encoding="utf-8"))  # it was rewritten
        self.assertEqual(0o644, index.stat().st_mode & 0o777)

    def test_fenced_code_is_never_normalized_or_flagged(self) -> None:
        fenced = "# Log\n\n## 2026-11-20\n* **Update**: diff below.\n\n```diff\n- Authorization: old\n+ Authorization: new\n```\n"
        (self.wiki / "log.md").write_text(fenced, encoding="utf-8")
        (self.wiki / "index.md").write_text(GOOD_WIKI["index.md"].replace("- [", "* ["), encoding="utf-8")
        result = wiki_tidy.run(self.wiki, "mechanical")
        self.assertTrue(result["okf_conformant"], result["conformance"])
        self.assertIn("- Authorization: old\n+ Authorization: new", (self.wiki / "log.md").read_text(encoding="utf-8"))

    def test_longer_fences_and_fenced_headings_are_respected(self) -> None:
        from datetime import date as _date  # noqa: PLC0415

        today = _date.today().isoformat()
        log = ("# Log\n\n````markdown\n```\n- old\n+ new\n```\n## " + today + "\n````\n\n"
               "## 2026-11-20\n- **Creation**: one.\n")
        (self.wiki / "log.md").write_text(log, encoding="utf-8")
        wiki_tidy.run(self.wiki, "mechanical")
        text = (self.wiki / "log.md").read_text(encoding="utf-8")
        self.assertIn("```\n- old\n+ new\n```", text)  # inside the four-backtick block
        self.assertIn("* **Creation**: one.", text)  # the real entry was fixed
        inner = text.index("````markdown")
        tidy = text.index("* **Tidy**")
        self.assertFalse(inner < tidy < text.index("````\n", inner + 5))  # not inside the example

    def test_wiki_write_consent_is_bound_to_the_wiki(self) -> None:
        import consent_store  # noqa: PLC0415

        other = Path(self.tmp.name) / "other-wiki"
        write(other, GOOD_WIKI)
        flow_config.set_values(flow_config.config_path(self.repo),
                               ['wiki.state="connected"', f'wiki.path="{other}"', 'wiki.tidy.mode="mechanical"'])
        consent_store.grant(consent_store.project_identity(self.repo), "wiki_write", "allow", str(self.wiki.resolve()),
                            None, "user-message", "tak, porządkuj tę wiki", "user")
        line = self.start_tidy(self.repo)
        self.assertIn("(audit;", line)  # consent was for another wiki

    def test_session_hook_starts_a_due_tidy_once_and_downgrades_without_consent(self) -> None:
        self.assertIsNone(self.start_tidy(self.repo))  # no v2 config
        flow_config.set_values(flow_config.config_path(self.repo),
                               ['wiki.state="connected"', f'wiki.path="{self.wiki}"', 'wiki.tidy.mode="mechanical"'])
        line = self.start_tidy(self.repo)
        self.assertIn("wiki tidy started in the background (audit;", line)  # no wiki_write consent
        state = wiki_tidy.default_state(self.wiki)  # one local state per wiki
        self.assertTrue((state / "last-tidy").exists())
        self.assertTrue((state / "tidy-report.json").exists())
        self.assertFalse((self.wiki / ".okf").exists())  # review finding 14: an audit writes nothing there
        self.assertIsNone(self.start_tidy(self.repo))  # stamped: not due again


if __name__ == "__main__":
    unittest.main()
