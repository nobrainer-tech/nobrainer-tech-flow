"""Bot review of the tool fixes: companion updates across filesystems, one tidy state per wiki."""

from __future__ import annotations

import errno
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_flow_init as base  # noqa: E402
from test_flow_init import flow_config, wiki_tidy  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sync_companions  # noqa: E402


class CompanionAcrossFilesystemsTests(unittest.TestCase):
    def test_the_replacement_is_staged_beside_the_installed_skill(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            upstream = root / "upstream"
            upstream.mkdir()
            base.git(upstream, "init", "-q", "-b", "main")
            (upstream / "SKILL.md").write_text("new\n", encoding="utf-8")
            base.git(upstream, "add", "SKILL.md")
            base.git(upstream, "commit", "-q", "-m", "new")
            skills = root / "skills"
            (skills / "can-do").mkdir(parents=True)
            (skills / "can-do" / "SKILL.md").write_text("old\n", encoding="utf-8")
            rename = Path.rename

            def one_filesystem(path: Path, target) -> Path:  # renames across skills/ fail as across devices
                inside = [str(Path(p).resolve()).startswith(str(skills)) for p in (path, target)]
                if inside[0] != inside[1]:
                    raise OSError(errno.EXDEV, "Invalid cross-device link")
                return rename(path, target)

            lock = {"can-do": {"repository": str(upstream), "commit": "old", "files": {"SKILL.md": "x"}}}
            with mock.patch.object(sync_companions, "SKILLS", skills), \
                    mock.patch.object(Path, "rename", one_filesystem):
                sync_companions.update(lock, "main")
            self.assertEqual("new\n", (skills / "can-do" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual(["can-do"], sorted(p.name for p in skills.iterdir()))


class OneTidyStatePerWikiTests(base.InitCase):
    def connect(self, repo: Path, wiki: Path) -> None:
        flow_config.set_values(flow_config.config_path(repo),
                               ['wiki.state="connected"', f'wiki.path="{wiki}"', 'wiki.tidy.mode="audit"'])

    def test_a_new_wiki_is_due_and_a_shared_wiki_is_tidied_once(self) -> None:
        self.connect(self.repo, self.wiki)
        self.assertIsNotNone(self.start_tidy(self.repo))
        self.assertTrue((wiki_tidy.default_state(self.wiki) / "last-tidy").exists())
        other = Path(self.tmp.name) / "second-wiki"
        shutil.copytree(self.wiki, other, ignore=shutil.ignore_patterns(".okf"))
        self.connect(self.repo, other)
        self.assertIsNotNone(self.start_tidy(self.repo))  # never tidied: due
        second = Path(self.tmp.name) / "second-repo"
        second.mkdir()
        base.git(second, "init", "-q", "-b", "main")
        self.connect(second, self.wiki)
        self.assertIsNone(self.start_tidy(second))  # same wiki, same state: not due


if __name__ == "__main__":
    unittest.main()
