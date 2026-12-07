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


def workflow_commands(root: Path, read) -> list[dict]:
    """Every `run:` command of GitHub Actions workflows, with the context it runs in."""
    found = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        rel = path.relative_to(root).as_posix()
        lines = read(root, rel) or []
        on_pr = on_pull_request(lines)
        top = {"dir": "", "env": {}}
        job: dict = dict(top)
        step: dict = {}
        in_jobs = in_steps = False

        def flush() -> None:
            folder = step.get("dir") or job["dir"]
            env = {**top["env"], **job["env"], **step.get("env", {})}
            condition = step.get("if") or job.get("if")
            for number, command, script in block_commands(step.get("body", []), step.get("folded", False)):
                unknown = script or step.get("undecoded") or "${{" in folder or None in env.values() \
                    or any("${{" in value for value in env.values() if value) or condition
                found.append({"command": command, "step": step.get("name", ""), "source": f"{rel}:{number}",
                              "directory": folder, "env": env, "condition": condition or "",
                              "on_pull_request": on_pr, "kind": "ci-only" if unknown else kind(command)})

        index = 0
        while index < len(lines):
            line, indent = lines[index], _indent(lines[index])
            index += 1
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if indent == 0:
                in_jobs = line.startswith("jobs:")
            if in_jobs and re.match(r"^  [\w-]+:\s*$", line):
                flush()
                step, in_steps = {}, False
                job = {"dir": top["dir"], "env": {}}
                continue
            owner = top if indent == 0 else (step if in_steps else job)
            if re.match(r"^\s*defaults:\s*$", line):
                defaults, index = mapping(lines, index, indent)
                if defaults.get("working-directory"):
                    (top if indent == 0 else job)["dir"] = defaults["working-directory"]
                continue
            if re.match(r"^\s*env:\s*$", line):
                owner["env"], index = mapping(lines, index, indent)
                continue
            if re.match(r"^\s*steps:\s*$", line):
                in_steps = True
                continue
            if re.match(r"^\s*-\s", line) and in_steps:
                flush()
                step = {}
            key = re.match(r"^\s*-?\s*(name|if|working-directory|run):\s*(.*?)\s*$", line)
            if not key:
                continue
            name, value = key.group(1), key.group(2)
            if name == "name":
                step["name"] = scalar(value) or value
            elif name == "if":
                owner["if"] = value
            elif name == "working-directory":
                owner["dir"] = scalar(value) or value
            elif value[:1] in ("|", ">"):
                body, column = step.setdefault("body", []), line.index("run:")
                step["folded"] = value.startswith(">")
                while index < len(lines) and (not lines[index].strip() or _indent(lines[index]) > column):
                    if lines[index].strip():
                        body.append((index + 1, lines[index].strip()))
                    index += 1
            elif value:
                decoded = scalar(value)
                step["undecoded"] = decoded is None
                step.setdefault("body", []).append((index, decoded if decoded is not None else value))
        flush()
    return found
