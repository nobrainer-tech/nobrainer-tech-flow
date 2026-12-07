#!/usr/bin/env python3
"""Read the commands a repository's GitHub Actions workflows run. Never writes.

Each command keeps its step name, working directory, `file:line` and a kind: `check`
(a test, lint, type or build gate), `setup`, `ci-only` (needs CI values or shell state
that a local run would not have) or `other`. Used by process_sources.py.
"""

from __future__ import annotations

import re
from pathlib import Path

CHECK = re.compile(
    r"(?<![A-Za-z0-9])(test|tests|pytest|unittest|jest|vitest|mocha|playwright|cypress|lint|eslint|ruff|"
    r"flake8|pylint|mypy|pyright|tsc|typecheck|check|validate|verify|gitleaks|py_compile|"
    r"cmp|exit-code|go vet|clippy|build)(?![A-Za-z0-9])",
    re.I,
)
TEST = re.compile(r"\b(test|tests|pytest|unittest|jest|vitest|mocha|playwright|cypress)\b", re.I)
CI_VAR = re.compile(r"\$\{?[A-Z_][A-Z0-9_]*")
SETUP = re.compile(r"^(pip3?|npm (ci|install)|pnpm install|yarn( install)?$|apt(-get)?|brew|curl|wget|"
                   r"tar|echo|cd|export|mkdir|cp|mv|chmod|sudo|source|git (config|fetch|checkout))\b|^\w+=\S*$")
ASSIGN = re.compile(r"^(\w+=\S*\s+)+")
SHELL_STATE = re.compile(r"^(cd|export|source|\.)\s|^\w+=")
CONTROL = re.compile(r"^(if|then|else|elif|fi|for|while|until|do|done|case|esac|function)\b|^[{}]|<<")
PR_TRIGGER = re.compile(r"(?<![\w-])pull_request(_target)?(?![\w-])")


def kind(command: str) -> str:
    """Classify a command; a chain counts as a check when one of its parts is a check."""
    parts = [ASSIGN.sub("", part.strip()) for part in re.split(r"&&|;|\|\|", command) if part.strip()]
    if parts and all(SETUP.search(part) for part in parts):
        return "setup"
    if "${{" in command or CI_VAR.search(command):
        return "ci-only"
    return "check" if any(CHECK.search(p) and not SETUP.search(p) for p in parts) else "other"


def unquote(value: str) -> str:
    """A YAML scalar quoted as a whole loses its quotes; inner quotes stay."""
    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def on_pull_request(lines: list[str]) -> bool:
    """Whether the top-level `on:` declaration names a pull request event."""
    for index, line in enumerate(lines):
        match = re.match(r"^[\"']?(on|true)[\"']?\s*:\s*(.*?)\s*$", line)
        if not match:
            continue
        inline = match.group(2).split("#", 1)[0]
        if inline:
            return bool(PR_TRIGGER.search(inline))
        keys = []
        for following in lines[index + 1:]:
            if following.strip() and not following.lstrip().startswith("#"):
                if _indent(following) == 0:
                    break
                keys.append(following)
        level = min((_indent(k) for k in keys), default=0)
        return any(_indent(k) == level and PR_TRIGGER.search(k.split("#", 1)[0]) for k in keys)
    return False


def block_commands(lines: list[tuple[int, str]], folded: bool) -> list[tuple[int, str, bool]]:
    """Commands of a `run:` block as (line, command, keeps_state)."""
    if not lines:
        return []
    texts = [text for _, text in lines]
    if folded:
        return [(lines[0][0], " ".join(texts), False)]
    if any(CONTROL.search(text) for text in texts):
        return [(lines[0][0], f"{texts[0]} ... ({len(texts)}-line script)", True)]  # listed, never run
    out, pending, start = [], "", 0
    for number, text in lines:
        start = start or number
        if text.endswith("\\"):
            pending += text[:-1].strip() + " "
            continue
        out.append((start, (pending + text).strip(), False))
        pending, start = "", 0
    if any(SHELL_STATE.search(command) for _, command, _ in out[:-1]):
        return [(lines[0][0], " && ".join(command for _, command, _ in out), False)]
    return out


def workflow_commands(root: Path, read) -> list[dict]:
    """Every `run:` command of GitHub Actions workflows."""
    found = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        rel = path.relative_to(root).as_posix()
        lines = read(root, rel) or []
        on_pr = on_pull_request(lines)
        step: dict = {}
        workflow_dir = job_dir = ""
        defaults, in_jobs = -1, False

        def flush() -> None:
            folder = step.get("dir") or job_dir
            body = step.get("body", [])
            for number, command, script in block_commands(body, step.get("folded", False)):
                label = "ci-only" if script or "${{" in folder else kind(command)
                found.append({"command": command, "step": step.get("name", ""), "source": f"{rel}:{number}",
                              "directory": folder, "on_pull_request": on_pr, "kind": label})

        index = 0
        while index < len(lines):
            line, indent = lines[index], _indent(lines[index])
            index += 1
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if defaults >= 0 and indent <= defaults:
                defaults = -1
            if indent == 0:
                in_jobs = line.startswith("jobs:")
            if in_jobs and re.match(r"^  [\w-]+:\s*$", line):
                flush()
                step, job_dir = {}, workflow_dir
                continue
            if re.match(r"^\s*defaults:\s*$", line):
                defaults = indent
                continue
            folder = re.match(r"^\s*working-directory:\s*(.+?)\s*$", line)
            if folder:
                value = unquote(folder.group(1))
                if defaults == 0:
                    workflow_dir = job_dir = value
                elif defaults > 0:
                    job_dir = value
                else:
                    step["dir"] = value
                continue
            if defaults >= 0:
                continue
            if re.match(r"^\s*-\s", line):
                flush()
                step = {}
            name = re.match(r"^\s*-?\s*name:\s*(.+?)\s*$", line)
            if name:
                step["name"] = unquote(name.group(1))
            match = re.match(r"^\s*-?\s*run:\s*(.*?)\s*$", line)
            if not match:
                continue
            value, body = match.group(1), step.setdefault("body", [])
            if value[:1] in ("|", ">"):
                step["folded"] = value.startswith(">")
                while index < len(lines) and (not lines[index].strip() or _indent(lines[index]) > indent):
                    if lines[index].strip():
                        body.append((index + 1, lines[index].strip()))
                    index += 1
            elif value:
                body.append((index, unquote(value)))
        flush()
    return found
