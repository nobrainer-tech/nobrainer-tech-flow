"""Three-state upgrade plan for copied installs: the six fixtures of issue #224."""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "nobrainer-tech-flow" / "scripts"))
sys.path.insert(0, str(ROOT / "scripts"))

import install_skills  # noqa: E402
import upgrade_plan  # noqa: E402

RELEASE = {"demo/SKILL.md": "v1 skill\n", "demo/references/a.md": "a v1\n", "demo/references/b.md": "b v1\n"}


def write(root: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class UpgradePlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        work = Path(self.tmp.name)
        self.base = write(work / "base", RELEASE)
        self.installed = write(work / "installed", RELEASE)
        self.new = write(work / "new", RELEASE)

    def run_plan(self, base: Path | None = None) -> tuple[int, str]:
        args = ["--installed", str(self.installed), "--new", str(self.new)]
        if base is not None:
            args += ["--base", str(base)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = upgrade_plan.main(args)
        return code, out.getvalue() + err.getvalue()

    def old_preview(self) -> str:
        return install_skills.existing_state(self.installed / "demo", self.new / "demo", "copy")

    def plan(self, base: Path | None = None) -> dict[str, str]:
        return {k: v for k, v in upgrade_plan.plan(base, self.installed, self.new).items() if v != "CURRENT"}

    def test_no_difference_needs_nothing(self) -> None:
        self.assertEqual(self.plan(self.base), {})
        self.assertEqual(self.run_plan(self.base)[0], 0)
        self.assertEqual(self.old_preview(), "current")

    def test_upstream_change_only_is_taken_not_a_conflict(self) -> None:
        write(self.new, {"demo/references/a.md": "a v2\n", "demo/references/c.md": "new file\n"})
        (self.new / "demo/references/b.md").unlink()
        self.assertEqual(self.plan(self.base), {"demo/references/a.md": "TAKE_UPSTREAM",
                                                "demo/references/b.md": "TAKE_UPSTREAM",
                                                "demo/references/c.md": "TAKE_UPSTREAM"})
        self.assertEqual(self.run_plan(self.base)[0], 0)
        self.assertEqual(self.old_preview(), "conflict")

    def test_local_edit_only_is_kept(self) -> None:
        write(self.installed, {"demo/references/a.md": "a v1 with my rule\n", "demo/notes.md": "mine\n"})
        self.assertEqual(self.plan(self.base), {"demo/references/a.md": "KEEP_LOCAL", "demo/notes.md": "UNMANAGED"})
        self.assertEqual(self.run_plan(self.base)[0], 0)
        self.assertEqual(self.old_preview(), "conflict")

    def test_independent_changes_on_both_sides_do_not_conflict(self) -> None:
        write(self.installed, {"demo/references/a.md": "a v1 with my rule\n"})
        write(self.new, {"demo/references/b.md": "b v2\n"})
        self.assertEqual(self.plan(self.base), {"demo/references/a.md": "KEEP_LOCAL",
                                                "demo/references/b.md": "TAKE_UPSTREAM"})
        self.assertEqual(self.old_preview(), "conflict")

    def test_same_file_changed_on_both_sides_is_a_conflict(self) -> None:
        write(self.installed, {"demo/references/a.md": "a v1 with my rule\n"})
        write(self.new, {"demo/references/a.md": "a v2\n"})
        self.assertEqual(self.plan(self.base), {"demo/references/a.md": "CONFLICT"})
        code, output = self.run_plan(self.base)
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT demo/references/a.md", output)
        self.assertEqual(self.old_preview(), "conflict")

    def test_local_deletion_of_a_changed_file_is_a_conflict(self) -> None:
        (self.installed / "demo/references/a.md").unlink()
        write(self.new, {"demo/references/a.md": "a v2\n"})
        self.assertEqual(self.plan(self.base), {"demo/references/a.md": "CONFLICT"})

    def test_without_a_base_every_changed_file_is_unknown(self) -> None:
        write(self.installed, {"demo/references/a.md": "a v1 with my rule\n"})
        write(self.new, {"demo/references/b.md": "b v2\n"})
        self.assertEqual(self.plan(None), {"demo/references/a.md": "UNKNOWN", "demo/references/b.md": "UNKNOWN"})
        code, output = self.run_plan(None)
        self.assertEqual(code, 1)
        self.assertIn("base=none", output)

    def test_a_wrong_base_never_marks_a_local_edit_for_replacement(self) -> None:
        other = write(Path(self.tmp.name) / "other", {**RELEASE, "demo/references/a.md": "a v0\n"})
        write(self.installed, {"demo/references/a.md": "a v1 with my rule\n"})
        write(self.new, {"demo/references/a.md": "a v2\n"})
        self.assertNotEqual(self.plan(other).get("demo/references/a.md"), "TAKE_UPSTREAM")

    def test_a_local_folder_where_upstream_adds_a_file_is_a_conflict(self) -> None:
        write(self.installed, {"demo/notes/mine.md": "mine\n"})
        write(self.new, {"demo/notes": "upstream file\n"})
        plan = self.plan(self.base)
        self.assertEqual(plan["demo/notes"], "CONFLICT")
        self.assertEqual(plan["demo/notes/mine.md"], "UNMANAGED")
        self.assertEqual(self.run_plan(self.base)[0], 1)

    def test_a_folder_replaced_upstream_over_a_local_file_is_a_conflict(self) -> None:
        write(self.installed, {"demo/references/note.md": "mine\n"})
        shutil.rmtree(self.new / "demo/references")
        write(self.new, {"demo/references": "now a file\n"})
        plan = self.plan(self.base)
        self.assertEqual(plan["demo/references"], "CONFLICT")
        self.assertEqual(plan["demo/references/a.md"], "TAKE_UPSTREAM")
        self.assertEqual(self.run_plan(self.base)[0], 1)

    def test_an_upstream_addition_under_a_folder_the_copy_made_a_file_is_a_conflict(self) -> None:
        shutil.rmtree(self.installed / "demo/references")
        write(self.installed, {"demo/references": "my file\n"})
        write(self.new, {"demo/references/c.md": "new file\n"})
        plan = self.plan(self.base)
        self.assertEqual(plan["demo/references"], "KEEP_LOCAL")
        self.assertEqual(plan["demo/references/c.md"], "CONFLICT")
        self.assertEqual(self.run_plan(self.base)[0], 1)

    def test_a_local_file_at_a_new_skill_name_is_a_conflict(self) -> None:
        write(self.installed, {"extra": "my file\n"})
        write(self.new, {"extra/SKILL.md": "new skill\n"})
        plan = self.plan(self.base)
        self.assertEqual(plan["extra"], "CONFLICT")
        self.assertEqual(plan["extra/SKILL.md"], "CONFLICT")

    def test_an_upstream_addition_under_a_locally_deleted_folder_is_a_conflict(self) -> None:
        shutil.rmtree(self.installed / "demo/references")
        write(self.new, {"demo/references/c.md": "new file\n"})
        plan = self.plan(self.base)
        self.assertEqual(plan["demo/references"], "KEEP_LOCAL")
        self.assertEqual(plan["demo/references/c.md"], "CONFLICT")

    def test_a_new_skill_is_taken_whole(self) -> None:
        write(self.new, {"extra/SKILL.md": "new skill\n", "extra/references/x.md": "x\n"})
        self.assertEqual(set(self.plan(self.base).values()), {"TAKE_UPSTREAM"})

    def test_a_folder_removed_upstream_without_local_files_is_taken(self) -> None:
        shutil.rmtree(self.new / "demo/references")
        self.assertEqual(set(self.plan(self.base).values()), {"TAKE_UPSTREAM"})

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads any folder")
    def test_an_unreadable_folder_stops_the_plan(self) -> None:
        hidden = self.new / "demo/references"
        os.chmod(hidden, 0)
        self.addCleanup(os.chmod, hidden, 0o755)
        code, output = self.run_plan(self.base)
        self.assertEqual(code, 2)
        self.assertIn("PLAN_ERROR", output)

    def test_plan_writes_nothing(self) -> None:
        write(self.installed, {"demo/references/a.md": "a v1 with my rule\n"})
        write(self.new, {"demo/references/a.md": "a v2\n"})
        before = [snapshot(root) for root in (self.base, self.installed, self.new)]
        self.run_plan(self.base)
        self.assertEqual([snapshot(root) for root in (self.base, self.installed, self.new)], before)

    def test_foreign_skills_junk_and_permission_bits_are_ignored(self) -> None:
        write(self.installed, {"someone-else/SKILL.md": "foreign\n", "demo/.DS_Store": "x",
                               "demo/__pycache__/m.pyc": "x"})
        os.chmod(self.installed / "demo/references/a.md", 0o600)
        self.assertEqual(self.plan(self.base), {})

    def test_an_executable_bit_is_a_difference(self) -> None:
        os.chmod(self.new / "demo/references/a.md", 0o755)
        os.chmod(self.base / "demo/references/a.md", 0o644)
        os.chmod(self.installed / "demo/references/a.md", 0o644)
        self.assertEqual(self.plan(self.base), {"demo/references/a.md": "TAKE_UPSTREAM"})

    def test_a_linked_install_is_refused(self) -> None:
        shutil.rmtree(self.installed / "demo")
        (self.installed / "demo").symlink_to(self.new / "demo", target_is_directory=True)
        code, output = self.run_plan(self.base)
        self.assertEqual(code, 2)
        self.assertIn("link, not a copy", output)

    def test_a_missing_directory_is_an_input_error(self) -> None:
        self.installed = Path(self.tmp.name) / "absent"
        self.assertEqual(self.run_plan(self.base)[0], 2)


if __name__ == "__main__":
    unittest.main()
