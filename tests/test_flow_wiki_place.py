"""Where a new wiki goes at setup, its creation with consent, and plain wizard answers."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_flow_init import InitCase, flow_config, flow_init, write  # noqa: E402


class WikiLocationTests(InitCase):
    def apply(self, answers: dict, *extra: str) -> subprocess.CompletedProcess:
        path = Path(self.tmp.name) / "answers.json"
        path.write_text(json.dumps(answers), encoding="utf-8")
        return self.init("apply", "--answers", str(path), *extra)

    def consent(self, target: Path) -> bool:
        import consent_store  # noqa: PLC0415

        project = consent_store.project_identity(self.repo)
        return consent_store.check(project, "wiki_write", target=str(target.resolve()))[0]

    def assert_okf(self, root: Path) -> None:
        import check_okf  # noqa: PLC0415
        from datetime import date  # noqa: PLC0415

        result = check_okf.check(root, date.today())
        self.assertTrue(result["okf_conformant"], result["conformance"])
        for name in ("WIKI.md", "index.md", "log.md", "pages", "sources"):
            self.assertTrue((root / name).exists(), name)
        self.assertIn('okf_version: "0.3"', (root / "index.md").read_text(encoding="utf-8"))

    def test_new_wikis_are_suggested_outside_the_repository(self) -> None:
        sources = {c["source"]: c for c in flow_init.detect_wiki(self.repo)}
        self.assertFalse(sources["home wiki"]["inside_repo"])
        self.assertEqual(os.path.realpath(self.home / "wiki"), os.path.realpath(sources["home wiki"]["path"]))
        self.assertEqual(os.path.realpath(self.repo.parent / "repo-wiki"),
                         os.path.realpath(sources["beside the repository"]["path"]))
        self.assertFalse(any(c["inside_repo"] for c in sources.values()))

    def test_create_beside_records_the_users_words_as_wiki_write(self) -> None:
        target = self.repo.resolve().parent / "repo-wiki"
        preview = self.apply({"wiki_location": "beside"})
        self.assertIn(f"wiki: {target} (new: created only after you agree)", preview.stdout)
        self.assertFalse(target.exists())  # the preview creates nothing
        done = self.apply({"wiki_location": "beside"}, "--create-wiki", "--evidence-text",
                          "yes, create the wiki next to the repository", "--yes")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assert_okf(target)
        _, document = flow_config.load(flow_config.config_path(self.repo))
        self.assertEqual(("connected", str(target)), (document["wiki"]["state"], document["wiki"]["path"]))
        self.assertTrue(self.consent(target))

    def test_the_default_place_is_one_wiki_in_the_home_folder(self) -> None:
        done = self.init("apply", "--defaults", "--create-wiki", "--evidence-text", "tak, załóż wiki", "--yes")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assert_okf(self.home / "wiki")
        self.assertTrue(self.consent(self.home / "wiki"))

    def test_a_custom_path_inside_the_repository_is_saved_with_one_note(self) -> None:
        done = self.init("apply", "--defaults", "--wiki-path", "docs/kb", "--create-wiki", "--evidence-text",
                         "yes, keep the wiki in docs/kb", "--yes")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(1, done.stdout.count("inside the repository, so its files become part of the repository"))
        self.assert_okf(self.repo / "docs" / "kb")
        _, document = flow_config.load(flow_config.config_path(self.repo))
        self.assertEqual(str((self.repo / "docs" / "kb").resolve()), document["wiki"]["path"])

    def test_creation_needs_the_users_words_and_an_empty_folder(self) -> None:
        refused = self.init("apply", "--defaults", "--create-wiki", "--yes")
        self.assertEqual(2, refused.returncode)
        self.assertFalse((self.home / "wiki").exists())
        busy = Path(self.tmp.name) / "busy"
        write(busy, {"notes.txt": "mine"})
        taken = self.init("apply", "--defaults", "--wiki-path", str(busy), "--create-wiki", "--evidence-text",
                          "yes, there", "--yes")
        self.assertEqual(2, taken.returncode)
        self.assertEqual(["notes.txt"], [p.name for p in busy.iterdir()])

    def test_invalid_answers_create_no_wiki_and_record_no_consent(self) -> None:
        done = self.apply({"tracker": "files", "priorities": True, "wiki_location": "beside"}, "--create-wiki",
                          "--evidence-text", "yes, create it", "--yes")
        self.assertEqual(2, done.returncode)
        self.assertIn("priorities need the issues tracker", done.stderr)
        target = self.repo.resolve().parent / "repo-wiki"
        self.assertFalse(target.exists())
        self.assertFalse(self.consent(target))
        self.assertFalse(flow_config.config_path(self.repo).exists())

    def test_words_too_short_for_consent_create_no_wiki(self) -> None:
        done = self.init("apply", "--defaults", "--create-wiki", "--evidence-text", "y", "--yes")
        self.assertEqual(2, done.returncode)
        self.assertFalse((self.home / "wiki").exists())
        again = self.init("apply", "--defaults", "--create-wiki", "--evidence-text", "yes, create it", "--yes")
        self.assertEqual(0, again.returncode, again.stderr)
        self.assertTrue(self.consent(self.home / "wiki"))

    def test_a_failed_new_wiki_keeps_the_earlier_consent(self) -> None:
        done = self.init("apply", "--defaults", "--create-wiki", "--evidence-text", "yes, create it", "--yes")
        self.assertEqual(0, done.returncode, done.stderr)
        busy = Path(self.tmp.name) / "busy"
        write(busy, {"notes.txt": "mine"})
        again = self.init("apply", "--defaults", "--wiki-path", str(busy), "--create-wiki", "--evidence-text",
                          "yes, there instead", "--yes")
        self.assertEqual(2, again.returncode)
        self.assertTrue(self.consent(self.home / "wiki"))

    def test_a_failed_write_leaves_no_half_wiki(self) -> None:
        import flow_wiki  # noqa: PLC0415

        target = Path(self.tmp.name) / "half"
        write_text = Path.write_text

        def full_disk(path: Path, *args, **kwargs):
            if path.name == "index.md":
                raise OSError(28, "No space left on device")
            return write_text(path, *args, **kwargs)

        with mock.patch.object(Path, "write_text", full_disk), self.assertRaises(OSError):
            flow_wiki.create(target)
        self.assertFalse(target.exists())
        self.assertEqual([], [p.name for p in target.parent.iterdir() if p.name.startswith(".half")])
        self.assertEqual(sorted(flow_wiki.skeleton()), flow_wiki.create(target))

    def test_an_existing_wiki_inside_the_repository_is_still_found(self) -> None:
        write(self.repo, {"WIKI.md": "# Rules\n"})
        path, exists = flow_init.target_wiki(self.repo, {}, None)
        self.assertEqual((os.path.realpath(self.repo), True), (os.path.realpath(path), exists))


class WizardAnswerTests(InitCase):  # review finding 19
    def question(self, name: str) -> dict:
        return next(q for q in flow_init.QUESTIONS if q["id"] == name)

    def test_yes_means_on_blank_means_default_and_nonsense_asks_again(self) -> None:
        merge = self.question("auto_merge")
        self.assertIs(True, flow_init.parse_answer(merge, "yes"))
        self.assertIs(False, flow_init.parse_answer(merge, "nie"))
        self.assertIs(False, flow_init.parse_answer(merge, ""))
        self.assertIsNone(flow_init.parse_answer(merge, "maybe"))
        with mock.patch("builtins.input", side_effect=["maybe", "yes"]):
            self.assertIs(True, flow_init.ask("Auto-merge? ", merge))
        self.assertEqual("beside", flow_init.parse_answer(self.question("wiki_location"), "Beside"))


if __name__ == "__main__":
    import unittest

    unittest.main()
