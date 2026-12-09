#!/usr/bin/env python3
"""Report acceptance criteria that lack a stimulus, an observable result or evidence.

Opt-in and report-only. A spec is checked only when it declares
`ACCEPTANCE_PROFILE: scenario` outside code blocks; any other spec, and any other
profile, is skipped unchanged. The check reads the table whose header has the columns
ACCEPTANCE_ID, Stimulus, Expected result and Evidence, and flags each row whose cell
is empty, a `<placeholder>`, or only joining words such as "and" or "TBD".
Cells are judged by column, never by language or Gherkin keywords.

A clean report only means the fields are filled in; it is not ACCEPTED and does not
judge whether the test is good. Exit codes: 0 report (findings are warnings),
1 findings with --strict, 2 the file cannot be read. Standard library only.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROFILE = re.compile(r"^\s*ACCEPTANCE_PROFILE:\s*(\S+)\s*$", re.IGNORECASE)
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
PIPE = re.compile(r"(?<!\\)\|")
# `<stimulus>` is a placeholder; an autolink such as `<https://...>` or `<a@b.c>` is content.
PLACEHOLDER = re.compile(r"<(?![A-Za-z][A-Za-z0-9+.-]*:|[^>\s]+@)[^>]*>")
COLUMNS = {
    "id": ("acceptance_id",),
    "stimulus": ("stimulus",),
    "result": ("expected result", "expected_result"),
    "evidence": ("evidence", "evidence/command"),
}
FINDING = {"stimulus": "MISSING_STIMULUS", "result": "MISSING_RESULT", "evidence": "MISSING_EVIDENCE"}
FILLER = {"and", "or", "also", "then", "-", "--", "—", "tbd", "todo", "n/a", "na", "none", "?", "...", "…"}


def unfenced(text: str) -> list[str]:
    """The lines outside fenced code blocks."""
    lines, marker = [], ""
    for line in text.splitlines():
        fence = FENCE.match(line)
        if not marker:
            if fence:
                marker = fence.group(1)
            else:
                lines.append(line)
        elif fence and fence.group(1)[0] == marker[0] and len(fence.group(1)) >= len(marker) \
                and not line.strip().strip(marker[0]):
            marker = ""  # only a bare fence of the same character, at least as long, closes it
    return lines


def cells(line: str) -> list[str]:
    """Split a table row on unescaped pipes only; `a\\|b` stays one cell."""
    parts = [cell.strip() for cell in PIPE.split(line.strip())]
    if parts and not parts[0]:
        parts = parts[1:]
    if parts and not parts[-1]:
        parts = parts[:-1]
    return parts


def empty(cell: str) -> bool:
    words = PLACEHOLDER.sub(" ", cell).replace("`", " ").lower().split()
    # Emphasis markers (`**TBD**`, `_and_`) are formatting, not content.
    bare = [word.strip(".,;:*_~") for word in words]
    return all(word in FILLER or not word for word in bare)


def header_map(row: list[str]) -> dict[str, int] | None:
    names = [cell.lower().strip("* ") for cell in row]
    found = {}
    for key, options in COLUMNS.items():
        for index, name in enumerate(names):
            if name in options:
                found[key] = index
                break
    return found if len(found) == len(COLUMNS) else None


def lint(text: str) -> tuple[str, list[str]]:
    """Return (status, findings); status is SKIPPED, OK or WARN."""
    lines = unfenced(text)
    profiles = [match.group(1).lower() for match in map(PROFILE.match, lines) if match]
    if not profiles:
        return "SKIPPED", ["no ACCEPTANCE_PROFILE line: nothing checked"]
    if profiles[0] != "scenario":
        return "SKIPPED", [f"profile {profiles[0]} is not checked"]
    findings: list[str] = []
    rows = 0
    columns: dict[str, int] | None = None
    for line in lines:
        if not PIPE.search(line):  # the outer pipes of a row are optional
            columns = None
            continue
        row = cells(line)
        if columns is None:
            columns = header_map(row)
            continue
        filled = [cell for cell in row if cell]
        if filled and all(re.fullmatch(r":?-{3,}:?", cell) for cell in filled):
            continue
        rows += 1
        name = row[columns["id"]] if columns["id"] < len(row) and row[columns["id"]] else f"row {rows}"
        for key, code in FINDING.items():
            index = columns[key]
            if index >= len(row) or empty(row[index]):
                findings.append(f"{name}: {code}")
    if rows == 0:
        findings.append("NO_SCENARIO_TABLE: add a table with ACCEPTANCE_ID, Stimulus, Expected result and Evidence")
    return ("WARN" if findings else "OK"), findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec", type=Path)
    parser.add_argument("--strict", action="store_true", help="exit 1 when there are findings")
    args = parser.parse_args(argv)
    try:
        text = args.spec.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"SPEC_LINT: ERROR cannot read {args.spec}: {exc}", file=sys.stderr)
        return 2
    status, findings = lint(text)
    print(f"SPEC_LINT: {status}")
    for line in findings:
        print(f"- {line}")
    if status != "SKIPPED":
        print("NOTE: report only; filled fields are not ACCEPTED and do not prove the test is good.")
    return 1 if args.strict and status == "WARN" else 0


if __name__ == "__main__":
    raise SystemExit(main())
