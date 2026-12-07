#!/usr/bin/env python3
"""Read the commands a repository's GitHub Actions workflows run. Never writes.

Each command keeps its step name, working directory, environment, `file:line` and a kind:
`check` (a test, lint, type or build gate), `setup`, `ci-only` (a CI value, an `if:`
condition, a script or a quoting form that a local `$ command` cannot reproduce) or
`other`. Used by process_sources.py.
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
    if "${{" in command or CI_VAR.search(command) or "`" in command:
        return "ci-only"  # needs CI values, or cannot round-trip through a `$ command` item
    return "check" if any(CHECK.search(p) and not SETUP.search(p) for p in parts) else "other"


def scalar(value: str) -> str | None:
    """Decode a one-line YAML scalar; None when its escapes are not supported here."""
    if len(value) > 1 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) > 1 and value[0] == value[-1] == '"':
        return None if "\\" in value else value[1:-1]
    return re.split(r"\s#", value, maxsplit=1)[0].strip()  # a plain scalar ends at a comment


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


def mapping(lines: list[str], index: int, indent: int) -> tuple[dict, int]:
    """The `KEY: value` children below a key at INDENT, and the index after them."""
    out = {}
    while index < len(lines) and (not lines[index].strip() or _indent(lines[index]) > indent):
        pair = re.match(r"^\s*([\w.-]+)\s*:\s*(.*?)\s*$", lines[index])
        if pair and not lines[index].lstrip().startswith("#"):
            out[pair.group(1)] = scalar(pair.group(2))
        index += 1
    return out, index


def block_commands(lines: list[tuple[int, str]], folded: bool) -> list[tuple[int, str, bool]]:
    """Commands of a `run:` block as (line, command, ci_only)."""
    lines = [(n, t) for n, t in lines if not t.startswith("#")]
    if not lines:
        return []
    texts = [text for _, text in lines]
    if folded:
        return [(lines[0][0], " ".join(texts), False)]
    if any(CONTROL.search(text) or re.search(r"\s#", text) for text in texts):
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


def _block(lines: list[str], index: int, column: int) -> tuple[list[tuple[int, str]], int]:
    """The non-blank lines indented deeper than COLUMN, as (line number, text)."""
    body = []
    while index < len(lines) and (not lines[index].strip() or _indent(lines[index]) > column):
        if lines[index].strip():
            body.append((index + 1, lines[index].strip()))
        index += 1
    return body, index


def _parse(lines: list[str]) -> tuple[dict, list[dict]]:
    """Top-level settings and jobs. A key belongs to the scope its indentation names, so
    YAML key order (an `env:` after `steps:`, an `- if:` that opens a step) does not matter."""
    top: dict = {"env": {}}
    jobs: list[dict] = []
    job = step = None
    in_jobs = in_steps = False
    job_id_at = key_at = item_at = None
    index = 0
    while index < len(lines):
        line, indent = lines[index], _indent(lines[index])
        index += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if indent == 0:
            in_jobs, job, step, in_steps = line.startswith("jobs:"), None, None, False
        elif in_jobs and indent == (job_id_at or indent) and re.match(r"^\s*[\w-]+:\s*$", line):
            job_id_at, key_at, item_at, step, in_steps = indent, None, None, None, False
            job = {"env": {}, "steps": []}
            jobs.append(job)
            continue
        elif job is not None and key_at is None:
            key_at = indent
        item = re.match(r"^\s*-\s+(\S.*)$", line)
        if item and in_steps and indent >= key_at and item_at in (None, indent):
            item_at, step = indent, {"env": {}}
            job["steps"].append(step)
            line, indent = " " * (indent + 2) + item.group(1), indent + 2
        if indent == 0:
            owner = top
        elif job is not None and indent == key_at and not item:
            owner, step = job, None
            in_steps = line.strip().startswith("steps:")
        elif step is not None and indent == item_at + 2:
            owner = step
        else:
            continue  # nested inside another key (with:, strategy:, services:, ...)
        key = re.match(r"^\s*([\w.-]+)\s*:\s*(.*?)\s*$", line)
        if not key:
            continue
        name, value = key.group(1), key.group(2)
        if name in ("env", "defaults") and not value:
            children, index = mapping(lines, index, indent)
            if name == "env":
                owner["env"] = children
            else:  # defaults.run.working-directory and defaults.run.shell
                owner.update({k: v for k, v in children.items() if k in ("working-directory", "shell")})
        elif name == "runs-on" and owner is job:
            children, index = _block(lines, index, indent)
            owner["runs-on"] = value or " ".join(text for _, text in children)
        elif name in ("if", "shell") or (name == "working-directory" and owner is not top) \
                or (name == "name" and owner is step):
            owner[name] = value if name in ("if", "shell") else (scalar(value) or value)
        elif name == "run" and owner is step:
            if value[:1] in ("|", ">"):
                step["folded"] = value.startswith(">")
                step["body"], index = _block(lines, index, indent)
            elif value:
                decoded = scalar(value)
                step["undecoded"] = decoded is None
                step["body"] = [(index, decoded if decoded is not None else value)]
    return top, jobs


def _platform_bound(runs_on: str) -> bool:
    """A literal `runs-on` naming no Ubuntu runner (Windows, macOS, self-hosted labels)."""
    return bool(runs_on) and "${{" not in runs_on and "ubuntu" not in runs_on.lower()


def workflow_commands(root: Path, read) -> list[dict]:
    """Every `run:` command of GitHub Actions workflows, with the context it runs in."""
    found = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        rel = path.relative_to(root).as_posix()
        lines = read(root, rel) or []
        on_pr = on_pull_request(lines)
        top, jobs = _parse(lines)
        for job in jobs:
            for step in job["steps"]:
                folder = step.get("working-directory") or job.get("working-directory") \
                    or top.get("working-directory") or ""
                env = {**top["env"], **job["env"], **step["env"]}
                condition = step.get("if") or job.get("if") or ""
                # A named shell (bash -eo pipefail, pwsh, python) or a non-Ubuntu runner changes
                # what a command means; flow_dod.py runs it with the local default shell.
                foreign = step.get("shell") or job.get("shell") or top.get("shell") \
                    or _platform_bound(job.get("runs-on", ""))
                for number, command, script in block_commands(step.get("body", []), step.get("folded", False)):
                    unknown = script or step.get("undecoded") or "${{" in folder or None in env.values() \
                        or any("${{" in value for value in env.values() if value) or condition or foreign
                    found.append({"command": command, "step": step.get("name", ""), "source": f"{rel}:{number}",
                                  "directory": folder, "env": env, "condition": condition,
                                  "on_pull_request": on_pr, "kind": "ci-only" if unknown else kind(command)})
    return found
