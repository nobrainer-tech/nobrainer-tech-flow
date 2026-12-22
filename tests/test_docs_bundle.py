"""docs/ is an Open Knowledge Format bundle: pages name their sources, and links between them work."""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BLOB = "https://github.com/nobrainer-tech/nobrainer-tech-flow/blob/main/"
RESERVED = {"index.md", "log.md"}
PAGES = sorted(p for p in [*DOCS.glob("*.md"), *DOCS.glob("decisions/*.md")] if p.name not in RESERVED)


def split(path: Path) -> tuple[str, str]:
    """(frontmatter, body); the frontmatter is empty when the page has none."""
    match = re.match(r"---\n(.*?)\n---\n(.*)", path.read_text(encoding="utf-8"), re.DOTALL)
    return (match[1], match[2]) if match else ("", path.read_text(encoding="utf-8"))


def anchors(path: Path) -> set[str]:
    body = re.sub(r"^```.*?^```", "", split(path)[1], flags=re.DOTALL | re.MULTILINE)
    plain = [re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h) for h in re.findall(r"^#+ (.+)$", body, re.MULTILINE)]
    return {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in plain}


class DocsBundleTests(unittest.TestCase):
    def test_bundle_conforms(self) -> None:
        checker = ROOT / "skills" / "nobrainer-wiki" / "scripts" / "check_okf.py"
        done = subprocess.run([sys.executable, str(checker), str(DOCS)], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stdout)

    def test_index_lists_every_page_with_its_title_and_description(self) -> None:
        index = (DOCS / "index.md").read_text(encoding="utf-8")
        self.assertIn('okf_version: "0.3"', index)
        for page in PAGES:
            with self.subTest(page=page.name):
                meta = split(page)[0]
                title = re.search(r"^title: (.+)$", meta, re.MULTILINE)[1]
                description = re.search(r"^description: (.+)$", meta, re.MULTILINE)[1]
                self.assertIn(f"* [{title}]({page.relative_to(DOCS).as_posix()}) - {description}\n", index)

    def test_pages_name_sources_and_footnotes_point_at_them(self) -> None:
        for page in PAGES:
            with self.subTest(page=page.name):
                meta, body = split(page)
                self.assertRegex(meta, r"(?m)^type: \S")
                sources = re.findall(r"\bid: ([\w-]+),?\s+resource: \"?([^\s\",]+)", meta)
                self.assertTrue(sources)
                for _, resource in sources:
                    local = resource.replace(BLOB, "")
                    if not local.startswith("http"):
                        base = ROOT if resource.startswith(BLOB) else page.parent
                        self.assertTrue((base / local).exists(), resource)
                used = set(re.findall(r"\[\^([\w-]+)\](?!:)", body))
                self.assertLessEqual(used, {name for name, _ in sources})
                self.assertEqual(used, set(re.findall(r"^\[\^([\w-]+)\]:", body, re.MULTILINE)))

    def test_local_links_and_anchors_resolve(self) -> None:
        for page in [*PAGES, DOCS / "index.md", DOCS / "log.md", ROOT / "README.md"]:
            for target in re.findall(r"\]\(([^)\s]+)\)", split(page)[1]):
                if re.match(r"[a-z]+:", target):
                    continue
                with self.subTest(page=page.name, target=target):
                    name, _, anchor = target.partition("#")
                    file = (page.parent / name).resolve() if name else page
                    self.assertTrue(file.exists())
                    if anchor and file.suffix == ".md":
                        self.assertIn(anchor, anchors(file))


if __name__ == "__main__":
    unittest.main()
