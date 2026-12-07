#!/usr/bin/env python3
"""Read what a repository already shows about how its team works. Never writes.

Each fact carries its source as `path:line` (or a pull request URL) so the process
document built from it can cite every rule. Local reads only, unless `remote()` is
called; that one uses the GitHub CLI read-only and reports what it could not read.
Used by process_doc.py; rules: ../references/process.md.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_ci import kind, workflow_commands  # noqa: E402

MAX_BYTES = 1024 * 1024
CMD_HINT = re.compile(r"^(\$ )?(npm|npx|pnpm|yarn|make|python3?|pytest|tox|nox|go|cargo|bundle|"
                      r"rake|mvn|gradle|\./gradlew|dotnet|bash|sh|uv|poetry|bun|deno|php|composer)\b")
CONTRIBUTING = ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md")
CODEOWNERS = ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS")
PR_TEMPLATES = (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md",
                "pull_request_template.md", "docs/pull_request_template.md")
INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md")
TEST_LEVELS = {
    "unit": ("tests/unit", "test/unit", "__tests__/unit", "spec/unit"),
    "integration": ("tests/integration", "test/integration", "integration"),
    "end-to-end": ("e2e", "tests/e2e", "test/e2e", "cypress", "playwright"),
}
TEST_DIRS = ("tests", "test", "__tests__", "spec", "src/test")  # tests, level not stated
TEST_CONFIGS = ("pytest.ini", "tox.ini", "noxfile.py", "jest.config.js", "jest.config.ts",
                "vitest.config.ts", "vitest.config.js", "playwright.config.ts",
                "playwright.config.js", "cypress.config.ts", "cypress.config.js", "phpunit.xml")


def read(root: Path, rel: str) -> list[str] | None:
    path = root / rel
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None


def exists(root: Path, rel: str) -> bool:
    """Case-exact file check, also on case-insensitive disks."""
    path = root / rel
    try:
        return path.is_file() and path.name in os.listdir(path.parent)
    except OSError:
        return False


def first(root: Path, names: tuple[str, ...]) -> str | None:
    return next((name for name in names if exists(root, name)), None)


def package_scripts(root: Path) -> list[dict]:
    lines = read(root, "package.json")
    if lines is None:
        return []
    try:
        scripts = json.loads("\n".join(lines)).get("scripts") or {}
    except (ValueError, AttributeError):
        return []
    found = []
    for name, body in scripts.items():
        number = next((i for i, line in enumerate(lines, 1) if f'"{name}"' in line), 0)
        command = "npm test" if name == "test" else f"npm run {name}"
        found.append({"command": command, "runs": str(body), "source": f"package.json:{number}",
                      "kind": kind(f"{name} {body}")})
    return found


def make_targets(root: Path) -> list[dict]:
    lines = read(root, "Makefile") or []
    found = []
    for number, line in enumerate(lines, 1):
        match = re.match(r"^([A-Za-z][\w.-]*)\s*:(?!=)", line)
        if match and not match.group(1).startswith("."):
            command = f"make {match.group(1)}"
            found.append({"command": command, "source": f"Makefile:{number}", "kind": kind(command)})
    return found


def doc_commands(root: Path, rel: str | None) -> list[dict]:
    """Shell commands a document names in code spans or code blocks."""
    if not rel:
        return []
    found, fenced, pending, start = [], False, "", 0
    for number, line in enumerate(read(root, rel) or [], 1):
        if line.lstrip().startswith("```"):
            fenced, pending = not fenced, ""
            continue
        if fenced and line.rstrip().endswith("\\"):  # a shell continuation: one command
            start = start if pending else number
            pending += line.rstrip()[:-1].strip() + " "
            continue
        spans = [pending + line.strip()] if fenced else re.findall(r"`([^`]+)`", line)
        cited = start if fenced and pending else number
        pending = ""
        for span in spans:
            text = span.strip().removeprefix("$ ").strip()
            if CMD_HINT.match(text) and len(text) < 200:
                found.append({"command": text, "source": f"{rel}:{cited}", "kind": kind(text)})
    return found


def test_levels(root: Path) -> list[dict]:
    found = []
    for level, dirs in TEST_LEVELS.items():
        hit = next((d for d in dirs if (root / d).is_dir()), None)
        if hit:
            found.append({"level": level, "source": hit + "/"})
    for folder in TEST_DIRS:
        if (root / folder).is_dir():
            found.append({"level": "tests, level not stated", "source": folder + "/"})
    for name in TEST_CONFIGS:
        if (root / name).is_file():
            found.append({"level": "config", "source": name})
    pyproject = read(root, "pyproject.toml") or []
    for number, line in enumerate(pyproject, 1):
        if line.strip().startswith("[tool.pytest"):
            found.append({"level": "config", "source": f"pyproject.toml:{number}"})
    return found


def local(root: Path) -> dict:
    contributing = first(root, CONTRIBUTING)
    return {
        "workflows": workflow_commands(root, read),
        "package_scripts": package_scripts(root),
        "make_targets": make_targets(root),
        "test_levels": test_levels(root),
        "pr_template": first(root, PR_TEMPLATES),
        "issue_templates": sorted(p.relative_to(root).as_posix()
                                  for p in (root / ".github" / "ISSUE_TEMPLATE").glob("*") if p.is_file()),
        "contributing": contributing,
        "contributing_commands": doc_commands(root, contributing),
        "codeowners": first(root, CODEOWNERS),
        "instructions": [name for name in INSTRUCTIONS if (root / name).is_file()],
        "instruction_commands": [c for name in INSTRUCTIONS for c in doc_commands(root, first(root, (name,)))],
    }


def _gh(root: Path, *args: str) -> tuple[object | None, str]:
    try:
        result = subprocess.run(["gh", *args], cwd=root, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    if result.returncode != 0:
        return None, (result.stderr.strip().splitlines() or ["gh failed"])[-1]
    try:
        return json.loads(result.stdout), ""
    except ValueError:
        return None, "gh returned no JSON"


def remote(root: Path, limit: int = 20) -> dict:
    """Branch protection and recent merged pull requests, read-only through `gh`."""
    repo, error = _gh(root, "repo", "view", "--json", "nameWithOwner,defaultBranchRef")
    if not isinstance(repo, dict):
        return {"error": f"repository not readable: {error}"}
    name, branch = repo["nameWithOwner"], (repo.get("defaultBranchRef") or {}).get("name", "main")
    out: dict = {"repository": name, "default_branch": branch}
    protection, error = _gh(root, "api", f"repos/{name}/branches/{branch}/protection")
    if isinstance(protection, dict):
        checks = (protection.get("required_status_checks") or {}).get("contexts") or []
        reviews = protection.get("required_pull_request_reviews") or {}
        out["protection"] = {"required_checks": checks,
                             "required_approvals": reviews.get("required_approving_review_count", 0),
                             "code_owner_reviews": bool(reviews.get("require_code_owner_reviews")),
                             "pull_requests_required": bool(reviews),
                             "source": f"https://github.com/{name}/settings/branches"}
    else:
        out["protection_error"] = error
    fields = "number,url,additions,deletions,reviews,mergedAt"
    pulls, error = _gh(root, "pr", "list", "--state", "merged", "--base", branch, "--limit", str(limit),
                       "--json", fields)
    if isinstance(pulls, list) and pulls:
        rounds = [len(p.get("reviews") or []) for p in pulls]
        sizes = [int(p.get("additions", 0)) + int(p.get("deletions", 0)) for p in pulls]
        out["merged"] = {"count": len(pulls), "median_reviews": statistics.median(rounds),
                         "unreviewed": sum(1 for r in rounds if r == 0),
                         "median_changed_lines": statistics.median(sizes),
                         "links": [p["url"] for p in pulls[:5]]}
    else:
        out["merged_error"] = error or "no merged pull requests"
    return out
