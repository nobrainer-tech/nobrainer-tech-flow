#!/usr/bin/env python3
"""Check a wiki against Open Knowledge Format (OKF) v0.3: conformance apart from quality.

CONFORMANCE (decides the exit code): every frontmatter block in a `.md` file is a YAML
mapping; only the root `index.md` has frontmatter; `index.md` entries use
`* [Title](path) - description` under `#` headings; `log.md` has no frontmatter, dated
`## YYYY-MM-DD` headings, newest first, and `*` entries; a declared `okf_version` is a
quoted version string.
QUALITY (reported, never fails unless `--strict-quality`): links to missing files, pages
without `type`, `stale_after` reached or malformed, pages no index links to.
A `.md` file without frontmatter or `type` is not an OKF page and breaks nothing.
Exit codes: 0 conformant, 1 not conformant (or quality findings with --strict-quality),
2 the folder cannot be read. Uses PyYAML when installed, else a strict subset parser.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import unquote

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INDEX_ENTRY = re.compile(r"^\* \[[^\]]+\]\([^)\s]+\)(?: - \S.*)?$")
LOG_HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$")
SKIP_DIRS = {".git", ".obsidian", "node_modules", ".okf", ".trash"}


FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")


def outside_fences(lines: list[str]) -> list[bool]:
    """For each line, False when it is a fence line or inside a fenced code block.

    A block closes only on a fence of the same character that is at least as long as
    the opening one and carries no info string (CommonMark)."""
    flags, fence = [], None
    for line in lines:
        match = FENCE.match(line)
        if fence is None:
            if match:
                fence = match.group(1)
                flags.append(False)
            else:
                flags.append(True)
            continue
        flags.append(False)
        if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not match.group(2).strip():
            fence = None
    return flags


def frontmatter(text: str) -> tuple[str | None, int]:
    """(frontmatter text or None, line number where the body starts)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, 0
    for number, line in enumerate(lines[1:], start=1):
        if line.strip() in ("---", "..."):
            return "\n".join(lines[1:number]), number + 1
    return "", -1  # opened but never closed


def parse_mapping(block: str) -> tuple[dict | None, str | None]:
    """(mapping, error). PyYAML when available, else a conservative subset."""
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        yaml = None
    if yaml is not None:
        try:
            value = yaml.safe_load(block) if block.strip() else {}
        except yaml.YAMLError as exc:
            return None, f"YAML error: {str(exc).splitlines()[0]}"
        return (value, None) if isinstance(value, dict) else (None, "frontmatter is not a mapping")
    result: dict = {}
    for number, line in enumerate(block.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if "\t" in line[: len(line) - len(line.lstrip())]:
            return None, f"line {number}: tab indentation"
        if line[0] in " -":
            continue  # nested value or list item of the previous key
        key, sep, value = line.partition(":")
        if not sep or not re.fullmatch(r"[A-Za-z_][\w.-]*", key.strip()):
            return None, f"line {number}: expected 'key: value'"
        value = value.strip()
        for opener, closer in (('"', '"'), ("'", "'"), ("[", "]"), ("{", "}")):
            if value.startswith(opener) and not value.endswith(closer):
                return None, f"line {number}: unclosed {opener}"
        result[key.strip()] = value.strip("\"'")
    return result, None


def check(root: Path, today: date) -> dict:
    conformance, quality, pages, linked = [], [], {}, set()
    files = sorted(p for p in root.rglob("*.md") if not SKIP_DIRS & set(p.relative_to(root).parts))
    for path in files:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        block, body_start = frontmatter(text)
        meta = None
        if block is not None:
            if body_start < 0:
                conformance.append(f"{rel}: frontmatter is never closed")
            else:
                meta, error = parse_mapping(block)
                if error:
                    conformance.append(f"{rel}: {error}")
        name = path.name
        if name == "index.md":
            if block is not None and rel != "index.md":
                conformance.append(f"{rel}: only the root index.md may have frontmatter")
            if rel == "index.md" and meta and "okf_version" in meta and not re.fullmatch(r"\d+\.\d+", str(meta["okf_version"])):
                conformance.append(f"{rel}: okf_version must be a version string such as \"0.3\"")
            body = text.splitlines()[max(body_start, 0):]
            for (number, line), plain in zip(enumerate(body, start=max(body_start, 0) + 1), outside_fences(body)):
                if plain and line.startswith(("*", "-", "+")) and not INDEX_ENTRY.match(line):
                    conformance.append(f"{rel}:{number}: index entry must be '* [Title](path) - description'")
        elif name == "log.md":
            if block is not None:
                conformance.append(f"{rel}: log.md has no frontmatter")
            dates = []
            log_lines = text.splitlines()
            for (number, line), plain in zip(enumerate(log_lines, start=1), outside_fences(log_lines)):
                if not plain:
                    continue
                if line.startswith("## "):
                    match = LOG_HEADING.match(line)
                    if not match:
                        conformance.append(f"{rel}:{number}: log heading must be '## YYYY-MM-DD'")
                    else:
                        dates.append(match.group(1))
                elif line.startswith(("-", "+")) and dates:
                    conformance.append(f"{rel}:{number}: log entries start with '* '")
            if dates != sorted(dates, reverse=True):
                conformance.append(f"{rel}: dated headings must be newest first")
        elif meta is not None:
            pages[rel] = meta
            if "type" not in meta:
                quality.append(f"{rel}: frontmatter without type (not an OKF page)")
            stale = meta.get("stale_after")
            if stale is not None:
                try:
                    if date.fromisoformat(str(stale)[:10]) <= today:
                        quality.append(f"{rel}: stale_after {stale} is reached")
                except ValueError:
                    quality.append(f"{rel}: stale_after {stale!r} is not a date")
        for target in LINK.findall(text):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            clean = unquote(target.split("#")[0])
            if not clean:
                continue
            resolved = (root / clean.lstrip("/")) if clean.startswith("/") else (path.parent / clean)
            try:
                resolved = resolved.resolve()
                resolved.relative_to(root.resolve())
            except (OSError, ValueError):
                quality.append(f"{rel}: link {target} leaves the wiki")
                continue
            if name == "index.md":
                linked.add(resolved)
            if not resolved.exists():
                quality.append(f"{rel}: link {target} points to a missing file")
    for rel in pages:
        if "type" in pages[rel] and (root / rel).resolve() not in linked:
            quality.append(f"{rel}: no index.md links to this page")
    return {"root": str(root), "files": len(files), "conformance": conformance, "quality": quality,
            "okf_conformant": not conformance}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path, help="wiki root folder")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict-quality", action="store_true", help="quality findings also fail")
    parser.add_argument("--today", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        print(f"OKF_ERROR: {args.root} is not a folder", file=sys.stderr)
        return 2
    result = check(args.root, date.fromisoformat(args.today) if args.today else date.today())
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"CONFORMANCE: {'PASS' if result['okf_conformant'] else 'FAIL'} ({len(result['conformance'])} findings)")
        for finding in result["conformance"]:
            print(f"  {finding}")
        print(f"QUALITY: {len(result['quality'])} findings")
        for finding in result["quality"]:
            print(f"  {finding}")
    if not result["okf_conformant"]:
        return 1
    return 1 if args.strict_quality and result["quality"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
