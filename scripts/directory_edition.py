#!/usr/bin/env python3
"""The Claude-directory edition of nobrainer-tech-flow: what it leaves out and rewrites.

GitHub, npm, the plugin ZIP and the MCP server keep the full product. The directory copy is a
separate, disclosed edition, shaped by what the directory refused:

- v2.15.1: a module that drives websites in the user's signed-in browser sessions ("Resubmitting
  will not change that"), and standing text telling Claude to merge "without asking";
- v2.15.2: "code is downloaded and run, or swapped in, after review" (Flow updated itself);
- v2.15.4: "Plugin text adds a server the plugin does not declare";
- v2.16.0: about 518 KB of text in 76 files, more than the directory reviews in full.

directory_rewrites.py lists the modules and files left out and the exact replacements;
directory_texts.py holds the files replaced whole. This file applies them, and EDITION_RULES and link_problems refuse
text that would bring a finding back or point to a file the edition does not have. A rewrite
whose old text is not found exactly once fails the export, so a change to the canonical wording
cannot slip into the copy unreviewed. All three live only in the canonical repository; the
copy's CI reads them through the pinned verifier checkout.
"""

from __future__ import annotations

import hashlib
import posixpath
import re

from directory_rewrites import MODULES, OMIT_FILES, OMIT_MODULES, OMIT_PREFIXES, REWRITES
from directory_texts import REPLACE_FILES

# Text the edition must not carry: wording that tells Claude not to ask (the directory reads it
# as covering push, merge, publish, delete, send and pay), or any route to the user's own
# browser session.
EDITION_RULES = (
    ("no-ask wording",
     re.compile(r"without (asking|confirming)|nobody is asked|merge-when-done|auto-merge is (on|off)",
                re.IGNORECASE)),
    ("browser-session control",
     re.compile(r"nobrainer-browser|claude in chrome|remote[- ]debugging|browser[- ]profile|browser[- ]session",
                re.IGNORECASE)),
    ("self-update or download-and-run",
     re.compile(r"check_flow_update|safe upgrade|eval \"\$\(|\bcurl\b|install_skills\.py|install_personalization\.py",
                re.IGNORECASE)),
    ("module the edition leaves out",
     re.compile(r"nobrainer-(" + "|".join(OMIT_MODULES) + r")\b|\b(?:seventeen|17)\b(?= (?:core )?modules)|\bseventeen of\b|(?-i:\bDispatcher\b|\bSessions\b)", re.IGNORECASE)),
    ("MCP server the edition does not declare",
     re.compile(r"mcp\.nobrainer\.tech|custom connector|\.mcp\.json|mcpServers", re.IGNORECASE)),
)

LINK = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'(][^\n]*?[\"')])?\s*\)|^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)", re.MULTILINE)


def omitted(name: str) -> bool:
    return name.startswith(OMIT_PREFIXES) or name in OMIT_FILES


def rewrite(name: str, data: bytes) -> bytes:
    """DATA of release file NAME as the edition ships it; raises ValueError on drift."""

    if name in REPLACE_FILES:
        expected, new_text = REPLACE_FILES[name]
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"{name}: directory-edition replacement expects the reviewed canonical text (hash differs)")
        return new_text.encode("utf-8")
    edits = REWRITES.get(name)
    if not edits:
        return data
    text = data.decode("utf-8")
    for old, new in edits:
        count = text.count(old)
        if count != 1:
            raise ValueError(f"{name}: directory-edition rewrite expects its text once, found {count}: {old[:70]!r}")
        text = text.replace(old, new)
    return text.encode("utf-8")


def check_rewrites(release: dict[str, bytes]) -> list[str]:
    """Every REWRITES target the release lacks; the export needs each one."""

    return [f"{name}: directory-edition rewrite target missing from the release"
            for name in [*REWRITES, *REPLACE_FILES] if name not in release]


def rule_problems(files: dict[str, bytes]) -> list[str]:
    """Every file of the copy that breaks EDITION_RULES, with the first offending line."""

    problems = []
    for name, data in sorted(files.items()):
        if not name.endswith((".md", ".txt", ".json", ".yml", ".yaml")) or name == "SOURCE.json":
            continue
        text = data.decode("utf-8", "replace")
        for label, pattern in EDITION_RULES:
            match = pattern.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                problems.append(f"{name}:{line}: {label}: {match.group(0).strip()[:90]!r}")
                break
    return problems


def link_problems(files: dict[str, bytes]) -> list[str]:
    """Every relative Markdown link of the copy whose file or heading the copy lacks."""

    problems = []
    for name, data in sorted(files.items()):
        if not name.endswith(".md"):
            continue
        for inline, reference in LINK.findall(data.decode("utf-8", "replace")):
            target = inline or reference
            if re.match(r"[a-z][a-z0-9+.-]*:", target):
                continue
            path, _, anchor = target.partition("#")
            linked = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            if linked not in files:
                problems.append(f"{name}: link to {target}, which is not in the copy")
            elif anchor and anchor not in headings(files[linked].decode("utf-8", "replace")):
                problems.append(f"{name}: link to {target}, a heading the copy lacks")
    return problems


def headings(text: str) -> set[str]:
    """GitHub's anchors for TEXT's headings."""

    titles = re.findall(r"^#+ +(.+?) *$", text, re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}
