"""The Claude-directory edition: ten core modules, no self-update, every merge waits for a yes."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import directory_edition as edition  # noqa: E402
import export_native  # noqa: E402
import verify_native_export as verifier  # noqa: E402
from test_native_export import COMMIT, current_copy  # noqa: E402


class DirectoryEditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = tempfile.TemporaryDirectory()
        output = Path(cls.scratch.name) / "plugin.zip"
        subprocess.run([sys.executable, str(ROOT / "scripts/build_plugin.py"), "--output", str(output)],
                       check=True, capture_output=True)
        cls.payload = output.read_bytes()
        with zipfile.ZipFile(io.BytesIO(cls.payload)) as archive:
            cls.release = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
        cls.tag = "v" + cls.release["skills/nobrainer-tech-flow/VERSION"].decode().strip()
        cls.files = export_native.build(cls.payload, cls.tag, COMMIT, current_copy())

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scratch.cleanup()

    def export(self) -> Path:
        out = Path(tempfile.mkdtemp(dir=self.scratch.name))
        export_native.write(self.files, out)
        return out

    def problems(self, out: Path) -> list[str]:
        return verifier.verify(out, self.payload, json.loads((out / "SOURCE.json").read_text()))

    def test_the_edition_holds_the_ten_core_modules_and_the_companion(self) -> None:
        modules = {n.split("/")[1] for n in self.files if n.startswith("skills/")}
        core = ("build", "decide", "rca", "research", "review", "security", "spec-driven-development",
                "team", "tech-flow", "writing")
        self.assertEqual({"can-do", *(f"nobrainer-{name}" for name in core)}, modules)
        self.assertEqual(edition.MODULES, len(core))

    def test_every_left_out_name_is_in_the_release(self) -> None:
        # A renamed or deleted file must not leave a dead entry that hides nothing.
        self.assertEqual(set(), edition.OMIT_FILES - set(self.release))
        for prefix in edition.OMIT_PREFIXES:
            self.assertTrue(any(n.startswith(prefix) for n in self.release), prefix)

    def test_every_link_in_the_edition_leads_to_a_file_and_heading_it_has(self) -> None:
        self.assertEqual([], edition.link_problems(self.files))
        name = "skills/nobrainer-build/SKILL.md"
        for link, reason in (("../nobrainer-tech-flow/references/setup.md", "which is not in the copy"),
                             ("../nobrainer-tech-flow/references/config.md#consents", "a heading the copy lacks")):
            files = {**self.files, name: self.files[name] + f"\nRead [this]({link}).\n".encode()}
            self.assertEqual([f"{name}: link to {link}, {reason}"], edition.link_problems(files))

    def test_the_link_check_reads_every_markdown_link_form_in_every_document(self) -> None:
        for name, text in (("README.md", "[Setup](docs/missing.md)"), ("docs/PRIVACY.md", "[a](missing.md)"),
                           ("skills/nobrainer-build/SKILL.md", '[a](missing.md "Setup guide")'),
                           ("skills/nobrainer-build/SKILL.md", "[a](<missing.md>)"),
                           ("skills/nobrainer-build/SKILL.md", "[a]: missing.md")):
            files = {**self.files, name: self.files[name] + f"\n{text}\n".encode()}
            self.assertEqual(1, len(edition.link_problems(files)), text)

    def test_the_verifier_refuses_a_listing_that_names_another_module_count(self) -> None:
        out = self.export()
        (out / "README.md").write_text("It ships 17 modules.\n")
        market = out / ".claude-plugin/marketplace.json"
        market.write_text(market.read_text().replace("10 core modules", "18 modules"))
        problems = "\n".join(self.problems(out))
        self.assertIn("README.md:1: module the edition leaves out", problems)
        self.assertIn('"ten core modules"', problems)
        self.assertIn(".claude-plugin: every description must say '10 core modules'", problems)

    def test_the_verifier_refuses_a_route_to_a_left_out_module(self) -> None:
        out = self.export()
        (out / "README.md").write_text("It ships seventeen modules, not ten core modules.\n")
        name = "skills/nobrainer-build/SKILL.md"
        (out / name).write_bytes(self.files[name] + b"\nRoute the queue to `nobrainer-dispatcher`.\n")
        labels = [p.split(": ")[0].split(":")[0] for p in self.problems(out) if "module the edition leaves out" in p]
        self.assertEqual(["README.md", name], labels)

    def test_every_rewrite_target_is_in_the_release_and_changes_it(self) -> None:
        self.assertEqual([], edition.check_rewrites(self.release))
        for name in edition.REWRITES:
            self.assertNotEqual(self.release[name], self.files[name], name)

    def test_the_edition_carries_no_no_ask_or_browser_session_text(self) -> None:
        self.assertEqual([], edition.rule_problems(self.files))
        config = self.files["skills/nobrainer-tech-flow/references/config.md"].decode()
        self.assertIn("every merge waits for the user's yes", config)
        self.assertNotIn("merges without asking", config)

    def test_the_canonical_release_breaks_the_edition_rules(self) -> None:
        # Guards the rules themselves: they must catch the wording the directory refused.
        kept = {n: d for n, d in self.release.items() if n.startswith("skills/") and n.endswith(".md")}
        labels = {problem.split(": ")[1] for problem in edition.rule_problems(kept)}
        self.assertEqual({"no-ask wording", "browser-session control", "self-update or download-and-run",
                          "module the edition leaves out"}, labels)

    def test_the_edition_never_updates_itself(self) -> None:
        self.assertNotIn("skills/nobrainer-tech-flow/references/daily-update.md", self.files)
        self.assertNotIn("skills/nobrainer-tech-flow/references/setup.md", self.files)
        skill = self.files["skills/nobrainer-tech-flow/SKILL.md"].decode()
        self.assertIn("Updates come only through the client's plugin manager", skill)
        self.assertNotIn("upgrade only within standing authorization", skill)

    def test_the_verifier_refuses_an_installer_route_put_back(self) -> None:
        out = self.export()
        name = "skills/nobrainer-tech-flow/references/delivery.md"
        (out / name).write_bytes(self.files[name] + b"\nFor a local checkout, dry-run `scripts/install_skills.py`.\n")
        self.assertTrue(any(p.startswith(f"{name}:") and "self-update or download-and-run" in p
                            for p in self.problems(out)))

    def test_a_whole_file_replacement_fails_when_the_canonical_text_drifts(self) -> None:
        name = "skills/nobrainer-tech-flow/references/config.md"
        with self.assertRaisesRegex(ValueError, "hash differs"):
            edition.rewrite(name, self.release[name] + b"\nA new canonical line.\n")

    def test_a_rewrite_fails_when_the_canonical_text_drifts(self) -> None:
        name = "skills/nobrainer-build/SKILL.md"
        with self.assertRaisesRegex(ValueError, "expects its text once, found 0"):
            edition.rewrite(name, self.release[name].replace(b"merges without asking", b"merges on its own"))

    def test_the_verifier_refuses_the_browser_module_put_back(self) -> None:
        out = self.export()
        name = "skills/nobrainer-browser/SKILL.md"
        (out / name).parent.mkdir(parents=True)
        (out / name).write_bytes(self.release[name])
        problems = self.problems(out)
        self.assertIn(f"{name}: not an allowed file of the release ZIP", problems)
        self.assertTrue(any("browser-session control" in p for p in problems))

    def test_the_verifier_refuses_no_ask_wording_added_to_the_readme(self) -> None:
        out = self.export()
        (out / "README.md").write_text("Flow merges without asking once checks pass.\n")
        self.assertIn("README.md:1: no-ask wording: 'without asking'", self.problems(out))

    def test_the_edition_docs_name_no_server_it_does_not_declare(self) -> None:
        # The directory refused v2.15.4: "Plugin text adds a server the plugin does not declare".
        docs = {name: self.release[name] for name in ("docs/CHAT_PLUGINS.md", "docs/PRIVACY.md")}
        labels = {problem.split(": ")[1] for problem in edition.rule_problems(docs)}
        self.assertEqual({"MCP server the edition does not declare"}, labels)
        for name in docs:
            text = self.files[name].decode()
            self.assertIn("declares no MCP server", text)
            self.assertNotIn("mcp.nobrainer.tech", text)

    def test_the_verifier_refuses_a_connector_step_added_to_the_readme(self) -> None:
        out = self.export()
        (out / "README.md").write_text("Add the server as a custom connector in claude.ai.\n")
        self.assertIn("README.md:1: MCP server the edition does not declare: 'custom connector'", self.problems(out))

    def test_source_json_discloses_the_edition(self) -> None:
        source = json.loads(self.files["SOURCE.json"])
        self.assertIn("directory edition", source["edition"])
        self.assertIn("10 core modules", source["edition"])


if __name__ == "__main__":
    unittest.main()
