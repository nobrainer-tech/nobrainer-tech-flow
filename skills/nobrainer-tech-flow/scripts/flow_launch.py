#!/usr/bin/env python3
"""Set the context window for the next agent run, before it starts.

Flow's policy (`context` in `.nobrainer/flow.json`, overridable per project): a
400k-token compaction window for ordinary tasks, up to 600k for a large task, and
compaction at a task boundary once the context is above about 200k. The window is a
launch setting. This helper prints it per tool, exports it for the next launch
(`window --apply`), or starts the tool with it (`run`). The agent never changes the
window of a session that is already running.

Standard library only. `TOOLS` below follows `adapters/<tool>/manifest.json`
("compaction"); a tool without a verified setting gets `UNKNOWN` and the
task-boundary rule.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_config  # noqa: E402

# How each tool takes a compaction window at launch. `env` wins over the tool's own
# settings where the tool documents that; `args` are inserted right after the program
# name. Keep in step with adapters/<tool>/manifest.json ("compaction").
TOOLS: dict[str, dict | None] = {
    "claude-code": {"program": "claude", "env": "CLAUDE_CODE_AUTO_COMPACT_WINDOW",
                    "args": ["--autocompact", "{tokens}"],
                    "note": "claude --autocompact <tokens> (at least 100k), or the environment variable"},
    "codex": {"program": "codex", "env": None, "args": ["-c", "model_auto_compact_token_limit={tokens}"],
              "note": "a token limit at which Codex compacts; the model's own window must be at least as large"},
    "opencode": None,
    "pi": None,
    "cursor": None,
    "gemini": None,
    "kimi": None,
    "copilot": None,
    "generic": None,
}
ALIASES = {"claude": "claude-code"}
SIZES = {"small": "safety_window_tokens", "large": "large_task_window_tokens"}
BOUNDARY_RULE = "compact at a task boundary"


class LaunchError(ValueError):
    """The configuration cannot be read or the request is not valid."""


def context_policy(cwd: Path, config: Path | None = None) -> dict:
    """The validated `context` section: the project's file, else Flow's defaults."""
    status, document = flow_config.load(config or flow_config.config_path(cwd))
    if status == "INVALID":
        raise LaunchError("the project's .nobrainer/flow.json is not valid; fix it or run flow_config.py show")
    if status == "V2":
        return dict(document["context"])
    return dict(flow_config.DEFAULT["context"])  # no file, or v1 without a context section


def tool_name(name: str) -> str:
    key = ALIASES.get(name, name)
    if key not in TOOLS:
        raise LaunchError(f"unknown tool {name!r}; known: {', '.join(TOOLS)}")
    return key


def tool_for_program(program: str) -> str | None:
    base = Path(program).name
    for key, entry in TOOLS.items():
        if entry and entry["program"] == base:
            return key
    return None


def plan(policy: dict, size: str) -> dict:
    """The window for SIZE and the per-tool settings that apply it."""
    if size not in SIZES:
        raise LaunchError(f"task size must be one of {', '.join(SIZES)}")
    tokens = policy[SIZES[size]]
    tools = {}
    for key, entry in TOOLS.items():
        if tokens is None:
            tools[key] = {"state": "HOST_DEFAULT"}
        elif entry is None:
            tools[key] = {"state": "UNKNOWN", "rule": BOUNDARY_RULE}
        else:
            tools[key] = {"state": "SET", "env": {entry["env"]: str(tokens)} if entry["env"] else {},
                          "args": [part.format(tokens=tokens) for part in entry["args"]], "note": entry["note"]}
    return {"task_size": size, "window_tokens": tokens, "source": f"context.{SIZES[size]}",
            "compact_at_boundary_above": policy["compact_after_task_tokens"], "tools": tools}


def render(result: dict) -> str:
    lines = [f"TASK_SIZE: {result['task_size']}",
             f"WINDOW_TOKENS: {result['window_tokens'] or 'HOST_DEFAULT'} ({result['source']})",
             f"COMPACT_AT_BOUNDARY_ABOVE: {result['compact_at_boundary_above'] or 'HOST_DEFAULT'}"]
    for key, entry in result["tools"].items():
        if entry["state"] != "SET":
            lines.append(f"{key}: {entry['state']}" + (f" ({entry['rule']})" if "rule" in entry else ""))
            continue
        program = TOOLS[key]["program"]
        ways = [f"{name}={value}" for name, value in entry["env"].items()]
        ways.append(" ".join([program, *map(shlex.quote, entry["args"])]))
        lines.append(f"{key}: {' | '.join(ways)}")
    return "\n".join(lines)


def exports(result: dict, tool: str) -> tuple[list[str], str | None]:
    """POSIX `export` lines for TOOL, or a note saying why there are none."""
    entry = result["tools"][tool]
    if entry["state"] != "SET":
        return [], f"{tool}: {entry['state']}; nothing to export ({BOUNDARY_RULE})"
    if not entry["env"]:
        return [], f"{tool}: takes the window as an argument; start it with flow_launch.py run -- {TOOLS[tool]['program']} ..."
    return [f"export {name}={shlex.quote(value)}" for name, value in entry["env"].items()], None


def command(result: dict, argv: list[str], environ: dict) -> tuple[list[str], dict, str]:
    """The command and environment that start ARGV with the planned window."""
    if not argv:
        raise LaunchError("give the command to start after --")
    tool = tool_for_program(argv[0])
    env = dict(environ)
    if tool is None:
        return argv, env, f"{Path(argv[0]).name}: no known window setting; {BOUNDARY_RULE}"
    entry = result["tools"][tool]
    if entry["state"] != "SET":
        return argv, env, f"{tool}: {entry['state']}"
    if entry["env"]:
        (name, value), = entry["env"].items()
        if name in env:  # the user's own setting wins over Flow's default
            return argv, env, f"{tool}: kept {name}={env[name]} from the environment"
        env[name] = value
        return argv, env, f"{tool}: {name}={value}"
    return [argv[0], *entry["args"], *argv[1:]], env, f"{tool}: {' '.join(entry['args'])}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="project directory (default: current)")
    parser.add_argument("--config", type=Path, help="config file (default: <main checkout>/.nobrainer/flow.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    window = sub.add_parser("window", help="print the window per tool; --apply prints export lines to eval")
    window.add_argument("--task-size", choices=tuple(SIZES), default="small")
    window.add_argument("--tool", help="one tool (claude-code, codex, opencode, pi, ...)")
    window.add_argument("--apply", action="store_true", help="print `export` lines for --tool, for eval")
    window.add_argument("--json", action="store_true")
    runner = sub.add_parser("run", help="start a tool with the window: run --task-size large -- claude -p ...")
    runner.add_argument("--task-size", choices=tuple(SIZES), default="small")
    runner.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        result = plan(context_policy(args.cwd, args.config), args.task_size)
        if args.command == "window":
            if args.apply:
                if not args.tool:
                    raise LaunchError("--apply needs --tool")
                lines, note = exports(result, tool_name(args.tool))
                if note:
                    print(note, file=sys.stderr)
                if lines and os.environ.get("CLAUDECODE"):
                    print("note: this applies to the next launch; the running session keeps its window",
                          file=sys.stderr)
                if lines:
                    print("\n".join(lines))
                return 0
            if args.tool:
                result["tools"] = {tool_name(args.tool): result["tools"][tool_name(args.tool)]}
            print(json.dumps(result, indent=2) if args.json else render(result))
            return 0
        rest = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        final, env, note = command(result, rest, dict(os.environ))
        print(f"FLOW_LAUNCH: {note}", file=sys.stderr)
        return subprocess.run(final, env=env, cwd=args.cwd, check=False).returncode  # in the project whose config set it
    except LaunchError as exc:
        print(f"LAUNCH_NOT_SET: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"LAUNCH_FAILED: {exc}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    raise SystemExit(main())
