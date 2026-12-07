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
from pathlib import Path

MAX_BYTES = 1024 * 1024
CHECK = re.compile(
    r"(?<![A-Za-z0-9])(test|tests|pytest|unittest|jest|vitest|mocha|playwright|cypress|lint|eslint|ruff|"
    r"flake8|pylint|mypy|pyright|tsc|typecheck|check|validate|verify|gitleaks|py_compile|"
    r"cmp|exit-code|go vet|clippy|build)(?![A-Za-z0-9])",
    re.I,
)
CI_VAR = re.compile(r"\$\{?[A-Z_][A-Z0-9_]*")
TEST = re.compile(r"\b(test|tests|pytest|unittest|jest|vitest|mocha|playwright|cypress)\b", re.I)
SETUP = re.compile(r"^(pip3?|npm (ci|install)|pnpm install|yarn( install)?$|apt(-get)?|brew|curl|wget|"
                   r"tar|echo|cd|export|mkdir|cp|mv|chmod|sudo|git (config|fetch|checkout))\b|^\w+=")
CMD_HINT = re.compile(r"^(\$ )?(npm|npx|pnpm|yarn|make|python3?|pytest|tox|nox|go|cargo|bundle|"
                      r"rake|mvn|gradle|\./gradlew|dotnet|bash|sh|uv|poetry|bun|deno|php|composer)\b")
CONTRIBUTING = ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md")
CODEOWNERS = ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS")
PR_TEMPLATES = (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md",
                "pull_request_template.md", "docs/pull_request_template.md")
INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md")
TEST_LEVELS = {
    "unit": ("tests", "test", "__tests__", "spec", "src/test"),
    "integration": ("tests/integration", "test/integration", "integration"),
    "end-to-end": ("e2e", "tests/e2e", "test/e2e", "cypress", "playwright"),
}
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


def kind(command: str) -> str:
    if SETUP.search(command):
        return "setup"
    if "${{" in command or CI_VAR.search(command):
        return "ci-only"
    return "check" if CHECK.search(command) else "other"


def unquote(value: str) -> str:
    """A YAML scalar quoted as a whole loses its quotes; inner quotes stay."""
    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _commands(body: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Join backslash continuations; each command keeps its first line number."""
    out, pending, start = [], "", 0
    for number, text in body:
        start = start or number
        if text.endswith("\\"):
            pending += text[:-1].strip() + " "
            continue
        out.append((start, (pending + text).strip()))
        pending, start = "", 0
    return out


def workflow_commands(root: Path) -> list[dict]:
    """Every `run:` command of GitHub Actions workflows, with step name, directory and line."""
    found = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        rel = path.relative_to(root).as_posix()
        lines = read(root, rel) or []
        on_pr = any(re.search(r"\bpull_request(_target)?\b", line) for line in lines[:40])
        step: dict = {}
        job_dir, defaults = "", -1

        def flush() -> None:
            folder = step.get("dir") or job_dir
            for number, command in _commands(step.get("body", [])):
                found.append({"command": command, "step": step.get("name", ""), "source": f"{rel}:{number}",
                              "directory": folder, "on_pull_request": on_pr,
                              "kind": "ci-only" if "${{" in folder else kind(command)})

        index = 0
        while index < len(lines):
            line, indent = lines[index], _indent(lines[index])
            index += 1
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if defaults >= 0 and indent <= defaults:
                defaults = -1
            if re.match(r"^  [\w-]+:\s*$", line):
                flush()
                step, job_dir = {}, ""
                continue
            if re.match(r"^\s*defaults:\s*$", line):
                defaults = indent
                continue
            folder = re.match(r"^\s*working-directory:\s*(.+?)\s*$", line)
            if folder:
                if defaults >= 0:
                    job_dir = folder.group(1).strip("'\"")
                else:
                    step["dir"] = folder.group(1).strip("'\"")
                continue
            if defaults >= 0:
                continue
            if re.match(r"^\s*-\s", line):
                flush()
                step = {}
            name = re.match(r"^\s*-?\s*name:\s*(.+?)\s*$", line)
            if name:
                step["name"] = name.group(1).strip("'\"")
            match = re.match(r"^\s*-?\s*run:\s*(.*?)\s*$", line)
            if not match:
                continue
            value, body = match.group(1), step.setdefault("body", [])
            if value in ("|", ">", "|-", ">-"):
                while index < len(lines) and (not lines[index].strip() or _indent(lines[index]) > indent):
                    if lines[index].strip():
                        body.append((index + 1, lines[index].strip()))
                    index += 1
            elif value:
                body.append((index, unquote(value)))
        flush()
    return found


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
    found, fenced = [], False
    for number, line in enumerate(read(root, rel) or [], 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        spans = [line.strip()] if fenced else re.findall(r"`([^`]+)`", line)
        for span in spans:
            text = span.strip().removeprefix("$ ").strip()
            if CMD_HINT.match(text) and len(text) < 200:
                found.append({"command": text, "source": f"{rel}:{number}", "kind": kind(text)})
    return found


def test_levels(root: Path) -> list[dict]:
    found = []
    for level, dirs in TEST_LEVELS.items():
        hit = next((d for d in dirs if (root / d).is_dir()), None)
        if hit:
            found.append({"level": level, "source": hit + "/"})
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
        "workflows": workflow_commands(root),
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
                             "source": f"https://github.com/{name}/settings/branches"}
    else:
        out["protection_error"] = error
    fields = "number,url,additions,deletions,reviews,mergedAt"
    pulls, error = _gh(root, "pr", "list", "--state", "merged", "--limit", str(limit), "--json", fields)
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
