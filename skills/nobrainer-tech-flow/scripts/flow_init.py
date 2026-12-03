#!/usr/bin/env python3
"""Project setup for Flow: one contract shared by the chat flow and the terminal wizard.

`questions` prints the contract (JSON) that the chat flow follows. `wizard` asks the same
questions in a terminal, in plain words, with a safe default for each. `apply` saves
answers from a JSON file (what the chat collected) or `--defaults`. Both show a preview
first, save through flow_config.py, then read the file back. Nothing that writes outside
the working copy is switched on here: issues, priorities, auto-merge and wiki writes
also need the user's consent (consent_store.py). `wiki` lists wiki candidates in the
detection order. Without a person to answer (no terminal, routine run) nothing is saved
and init stays pending.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_config  # noqa: E402

# Each question: the config key, the safe default, the choices, the plain-language
# consequence, and the consent the "on" answer needs. Chat and terminal read this list.
QUESTIONS = (
    {"id": "wiki", "key": "wiki.state", "default": "connected", "choices": ["connected", "declined"],
     "label": "Wiki", "says": "Read and update the project's knowledge wiki (found automatically).",
     "consent": None},
    {"id": "tidy", "key": "wiki.tidy.mode", "default": "audit", "choices": ["off", "audit", "mechanical"],
     "label": "Wiki tidy", "says": "Every 48 hours: check the wiki; 'mechanical' also fixes list formats.",
     "consent": {"mechanical": "wiki_write"}},
    {"id": "tracker", "key": "tracker.mode", "default": "files", "choices": ["files", "issues", "off"],
     "label": "Tasks", "says": "Where the task list lives: local files kept out of Git, GitHub issues, or nowhere.",
     "consent": {"issues": "issues"}},
    {"id": "priorities", "key": "tracker.priorities", "default": False, "choices": [False, True],
     "label": "Priorities", "says": "P0-P3 labels on issues (only with issues).", "consent": {True: "priorities"}},
    {"id": "pr_open", "key": "pr.open", "default": "ask", "choices": ["ask", "allowed", "off"],
     "label": "Pull requests", "says": "Open a pull request per change: ask each time, always, or never.",
     "consent": {"allowed": "open_pr"}},
    {"id": "auto_merge", "key": "pr.auto_merge", "default": False, "choices": [False, True],
     "label": "Auto-merge", "says": "Merge on its own after DoD, CI, reviews and resolved threads.",
     "consent": {True: "auto_merge"}},
    {"id": "workers", "key": "workers.max_parallel", "default": 1, "choices": [1, 2, 3],
     "label": "Workers", "says": "One standing worker per series; how many may run at once.", "consent": None},
)


def detect_wiki(cwd: Path, explicit: str | None = None) -> list[dict]:
    """Wiki candidates in the detection order; the first existing one is the recommendation."""
    candidates: list[tuple[str, Path]] = []
    if explicit:
        candidates.append(("user path", (cwd / Path(explicit).expanduser()).resolve()))
    status, document = flow_config.load(flow_config.config_path(cwd))
    if status == "V2" and document["wiki"]["path"]:
        saved = Path(document["wiki"]["path"]).expanduser()
        candidates.append(("saved wiki.path", (flow_config.main_checkout(cwd) / saved).resolve()))
    checkout = flow_config.main_checkout(cwd)
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = checkout / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r"`([^`\n]+?)/WIKI\.md`|Knowledge root: `([^`\n]+)`", text):
                found = Path(match.group(1) or match.group(2)).expanduser()
                candidates.append((f"project instructions ({name})", (checkout / found).resolve()))
    for relative in ("", "docs/wiki", "wiki"):
        folder = checkout / relative if relative else checkout
        if (folder / "WIKI.md").is_file() or (relative and (folder / "index.md").is_file()):
            candidates.append((f"repository {relative or 'root'}", folder))
    for root in filter(None, os.environ.get("NOBRAINER_WIKI_ROOTS", "").split(os.pathsep)):
        candidates.append(("configured root", Path(root).expanduser().resolve()))
    found, seen = [], set()
    for source, path in candidates:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        exists = path.is_dir() and ((path / "WIKI.md").is_file() or (path / "index.md").is_file())
        found.append({"source": source, "path": str(path), "exists": exists})
    return found


def answers_to_assignments(answers: dict, wiki_path: str | None) -> list[str]:
    assignments = []
    for question in QUESTIONS:
        value = answers.get(question["id"], question["default"])
        if value not in question["choices"]:
            raise flow_config.ConfigError(f"{question['id']}: choose one of {question['choices']}")
        assignments.append(f"{question['key']}={json.dumps(value)}")
    if answers.get("wiki", "connected") == "connected":
        assignments.append(f"wiki.path={json.dumps(wiki_path)}")
        if wiki_path is None:
            assignments.append('wiki.state="pending"')
    if answers.get("tracker", "files") != "issues" and answers.get("priorities"):
        raise flow_config.ConfigError("priorities need the issues tracker")
    assignments.append('init.state="ready"')
    return assignments


def needed_consents(answers: dict) -> list[str]:
    needed = []
    for question in QUESTIONS:
        value = answers.get(question["id"], question["default"])
        scope = (question["consent"] or {}).get(value)
        if scope:
            needed.append(scope)
    return needed


def show(value) -> str:
    return "ON" if value is True else "OFF" if value is False else str(value).upper()


def preview(answers: dict, wiki_path: str | None, project: str) -> str:
    rule = "+" + "-" * 66 + "+"
    lines = [rule, f"| {'NoBrainer.Tech Flow - project setup':<45}{'config v2':>19} |",
             f"| {project[:64]:<64} |", rule]
    for number, question in enumerate(QUESTIONS, start=1):
        value = answers.get(question["id"], question["default"])
        scope = (question["consent"] or {}).get(value)
        note = "needs your consent" if scope else ("recommended" if value == question["default"] else "")
        lines.append(f" {number}/{len(QUESTIONS)}  {question['label']:<13} [{show(value):<10}] {note}")
        lines.append(f"      {question['says']}")
        if question["id"] == "wiki":
            lines.append(f"      found: {wiki_path or 'none yet (you can add one later)'}")
    context = flow_config.DEFAULT["context"]
    lines.append(f" Context: {context['safety_window_tokens'] // 1000}k window, up to "
                 f"{context['large_task_window_tokens'] // 1000}k for a large task (set at launch);")
    lines.append(f"      compact at a task boundary above {context['compact_after_task_tokens'] // 1000}k.")
    lines.append(" Change any answer later with flow_config.py set.")
    return "\n".join(lines)


def save(cwd: Path, answers: dict, wiki_path: str | None) -> dict:
    path = flow_config.config_path(cwd)
    flow_config.set_values(path, answers_to_assignments(answers, wiki_path))
    flow_config.exclude_state(cwd)
    status, document = flow_config.load(path)  # read back
    if status != "V2" or document["init"]["state"] != "ready":
        raise flow_config.ConfigError("read-back failed: the saved file is not a ready v2 config")
    return document


def wizard(cwd: Path, wiki_path: str | None, project: str) -> dict | None:
    answers = {}
    print(preview({}, wiki_path, project))
    print("\nPress Enter to keep the recommended answer.")
    for number, question in enumerate(QUESTIONS, start=1):
        options = "/".join(show(choice).lower() for choice in question["choices"])
        raw = input(f"{number}/{len(QUESTIONS)} {question['label']} ({options}) [{show(question['default']).lower()}]: ")
        raw = raw.strip().lower()
        match = [c for c in question["choices"] if show(c).lower() == raw]
        answers[question["id"]] = match[0] if match else question["default"]
    print("\n" + preview(answers, wiki_path, project))
    if input("Save this? (yes/no) [yes]: ").strip().lower() not in ("", "y", "yes", "tak", "t"):
        return None
    return answers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("questions", help="print the shared contract as JSON")
    wiki = sub.add_parser("wiki", help="list wiki candidates in detection order")
    wiki.add_argument("--path")
    sub.add_parser("status", help="say whether init is needed")
    wiz = sub.add_parser("wizard", help="ask in the terminal")
    wiz.add_argument("--wiki-path")
    apply = sub.add_parser("apply", help="save answers collected in chat")
    source = apply.add_mutually_exclusive_group(required=True)
    source.add_argument("--answers", type=Path)
    source.add_argument("--defaults", action="store_true")
    apply.add_argument("--wiki-path")
    apply.add_argument("--yes", action="store_true", help="save without the preview pause (the user already agreed)")
    args = parser.parse_args(argv)
    cwd = args.cwd
    try:
        if args.command == "questions":
            print(json.dumps({"questions": QUESTIONS}, indent=2))
            return 0
        if args.command == "wiki":
            print(json.dumps(detect_wiki(cwd, args.path), indent=2))
            return 0
        if args.command == "status":
            status, document = flow_config.load(flow_config.config_path(cwd))
            state = document["init"]["state"] if status == "V2" else {"MISSING": "missing", "V1": "v1"}.get(status, "invalid")
            print(f"INIT_{'NEEDED' if state in ('missing', 'v1', 'pending') else state.upper()}: {state}")
            return 0
        candidates = detect_wiki(cwd, getattr(args, "wiki_path", None))
        wiki_path = next((c["path"] for c in candidates if c["exists"]), None)
        import consent_store  # noqa: PLC0415

        project = consent_store.project_identity(cwd)
        if args.command == "wizard":
            if not sys.stdin.isatty():
                print("INIT_PENDING: no terminal to ask in; nothing saved. Use the chat flow or apply --answers.")
                return 3
            answers = wizard(cwd, wiki_path, project)
            if answers is None:
                print("INIT_DEFERRED: nothing saved")
                return 3
        else:
            answers = {} if args.defaults else json.loads(args.answers.read_text(encoding="utf-8"))
            print(preview(answers, wiki_path, project))
            if not args.yes:
                print("PREVIEW: rerun with --yes after the user agreed")
                return 0
        document = save(cwd, answers, wiki_path)
        print(f"INIT_SAVED: {flow_config.config_path(cwd)} (read back: init {document['init']['state']})")
        for scope in needed_consents(answers):
            print(f"CONSENT_NEEDED: {scope} - record the user's yes with consent_store.py grant --scope {scope}")
        return 0
    except (flow_config.ConfigError, OSError, ValueError) as exc:
        print(f"INIT_NOT_SAVED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
