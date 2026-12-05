#!/usr/bin/env python3
"""Project setup for Flow: one contract shared by the chat flow and the terminal wizard.

`questions` prints the contract (JSON) that the chat flow follows. `wizard` asks the same
questions in a terminal, in plain words, with a safe default for each. `apply` saves
answers from a JSON file (what the chat collected) or `--defaults`. Both show a preview
first, save through flow_config.py, then read the file back. Nothing that writes outside
the working copy is switched on here: issues, priorities and wiki writes also need the
user's consent (consent_store.py). Auto-merge is on by default: a PR merges once its DoD
is met on the head commit (flow_merge.py); answering no turns it off for the project. `wiki` lists wiki candidates in the
detection order. Without a person to answer (no terminal, routine run) nothing is saved
and init stays pending.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_config  # noqa: E402
import flow_wiki  # noqa: E402

# Each question: the config key, the safe default, the choices, the plain-language
# consequence, and the consent the "on" answer needs. Chat and terminal read this list.
QUESTIONS = (
    {"id": "wiki", "key": "wiki.state", "default": "connected", "choices": ["connected", "declined"],
     "label": "Wiki", "says": "Read and update the project's knowledge wiki (found automatically).",
     "consent": None},
    {"id": "wiki_location", "key": None, "default": "home", "choices": ["home", "beside", "custom"],
     "label": "Wiki place", "says": "For a new wiki: home = one wiki for all your projects (~/wiki); beside = "
     "next to this repository (<repo>-wiki); custom = a folder you name.", "consent": None},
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
    {"id": "auto_merge", "key": "pr.auto_merge", "default": True, "choices": [True, False],
     "label": "Auto-merge", "says": "Merge on its own once the DoD passes on the PR's head, required "
     "checks are green, reviews are in and every thread is resolved.", "consent": None},
    {"id": "workers", "key": "workers.max_parallel", "default": 1, "choices": [1, 2, 3],
     "label": "Workers", "says": "One standing worker per series; how many may run at once.", "consent": None},
)


def detect_wiki(cwd: Path, explicit: str | None = None) -> list[dict]:
    """Wiki candidates in the detection order; the first existing one is the recommendation."""
    return flow_wiki.detect(cwd, explicit)


def answers_to_assignments(answers: dict, wiki_path: str | None) -> list[str]:
    assignments = []
    for question in QUESTIONS:
        value = answers.get(question["id"], question["default"])
        if value not in question["choices"]:
            raise flow_config.ConfigError(f"{question['id']}: choose one of {question['choices']}")
        if question["key"]:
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


def preview(answers: dict, wiki_path: str | None, project: str, project_root: Path | None = None,
            new_wiki: bool = False) -> str:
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
            lines.append(f"      wiki: {wiki_path or 'none yet (you can add one later)'}"
                         + (" (new: created only after you agree)" if wiki_path and new_wiki else ""))
            if wiki_path and project_root and flow_wiki.inside_repo(Path(wiki_path), project_root):
                lines.append(f"      {flow_wiki.IN_REPO_NOTE}")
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


YES, NO = ("yes", "y", "tak", "t", "on", "true"), ("no", "n", "nie", "off", "false")


def parse_answer(question: dict, raw: str):
    """The choice RAW names, the default for a blank answer, or None to ask again."""
    raw = raw.strip().lower()
    if not raw:
        return question["default"]
    for choice in question["choices"]:
        if raw == show(choice).lower() or (choice is True and raw in YES) or (choice is False and raw in NO):
            return choice
    return None


def ask(prompt: str, question: dict):
    while True:
        value = parse_answer(question, input(prompt))
        if value is not None:
            return value
        print(f"   Please answer one of: {', '.join(show(c).lower() for c in question['choices'])}.")


def target_wiki(cwd: Path, answers: dict, explicit: str | None) -> tuple[str | None, bool]:
    """(wiki path, exists): the user's path, else the first existing wiki, else the chosen place."""
    candidates = detect_wiki(cwd, explicit)
    if explicit:
        return candidates[0]["path"], candidates[0]["exists"]
    found = next((c["path"] for c in candidates if c["exists"]), None)
    if found:
        return found, True
    path = flow_wiki.location_path(answers.get("wiki_location", "home"), flow_config.main_checkout(cwd))
    return (str(path), False) if path else (None, False)


def create_wiki(cwd: Path, path: str, source: str, words: str, answers: dict) -> None:
    """Check the whole setup, record the user's answer as the wiki_write consent (which
    checks the words), then create the skeleton: a rejected step leaves neither behind."""
    import consent_store  # noqa: PLC0415

    flow_config.set_values(flow_config.config_path(cwd), answers_to_assignments(answers, path), write=False)
    flow_wiki.check_target(Path(path))
    project = consent_store.project_identity(cwd)
    earlier = consent_store.read_records(project).get("wiki_write")
    consent_store.grant(project, "wiki_write", "allow", str(Path(path).resolve()), None, source, words, "user")
    try:
        created = flow_wiki.create(Path(path))
    except (OSError, ValueError):  # put back the consent this attempt replaced
        if earlier:
            consent_store.grant(project, "wiki_write", earlier["decision"], earlier["target"], None,
                                earlier["evidence"]["source"], earlier["evidence"]["text"], earlier["actor"])
        else:
            consent_store.revoke(project, "wiki_write")
        raise
    print(f"WIKI_CREATED: {path} ({', '.join(created) or 'already a wiki'}); wiki_write recorded for it")


def wizard(cwd: Path, explicit: str | None, project: str) -> tuple[dict, str | None] | None:
    answers: dict = {}
    root = flow_config.main_checkout(cwd)
    wiki_path, exists = target_wiki(cwd, answers, explicit)
    print(preview({}, wiki_path, project, root, new_wiki=not exists))
    print("\nPress Enter to keep the recommended answer.")
    for number, question in enumerate(QUESTIONS, start=1):
        if question["id"] == "wiki_location" and (exists or explicit or answers.get("wiki") == "declined"):
            continue  # a wiki was found or named: no place to choose
        options = "/".join(show(choice).lower() for choice in question["choices"])
        answers[question["id"]] = ask(f"{number}/{len(QUESTIONS)} {question['label']} ({options}) "
                                      f"[{show(question['default']).lower()}]: ", question)
        if question["id"] == "wiki_location":
            if answers["wiki_location"] == "custom":
                explicit = input("   Folder for the wiki: ").strip() or None
            wiki_path, exists = target_wiki(cwd, answers, explicit)
    print("\n" + preview(answers, wiki_path, project, root, new_wiki=not exists))
    if input("Save this? (yes/no) [yes]: ").strip().lower() not in ("", *YES):
        return None
    if answers.get("wiki", "connected") == "connected" and wiki_path and not exists:
        reply = ""
        while reply.strip().lower() not in (*YES, *NO):
            reply = input(f"Create a new wiki at {wiki_path}? (yes/no): ")
        if reply.strip().lower() in YES:
            create_wiki(cwd, wiki_path, "terminal", f"{reply.strip()} (create a new wiki at {wiki_path})", answers)
        else:
            wiki_path = None
    return answers, wiki_path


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
    apply.add_argument("--wiki-path", help="a folder the user named (custom); inside the repository is allowed")
    apply.add_argument("--create-wiki", action="store_true", help="create the OKF skeleton when no wiki exists there")
    apply.add_argument("--evidence-text", help="the user's words agreeing to create the wiki, verbatim")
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
        import consent_store  # noqa: PLC0415

        project = consent_store.project_identity(cwd)
        if args.command == "wizard":
            if not sys.stdin.isatty():
                print("INIT_PENDING: no terminal to ask in; nothing saved. Use the chat flow or apply --answers.")
                return 3
            result = wizard(cwd, args.wiki_path, project)
            if result is None:
                print("INIT_DEFERRED: nothing saved")
                return 3
            answers, wiki_path = result
        else:
            answers = {} if args.defaults else json.loads(args.answers.read_text(encoding="utf-8"))
            wiki_path, exists = target_wiki(cwd, answers, args.wiki_path)
            print(preview(answers, wiki_path, project, flow_config.main_checkout(cwd), new_wiki=not exists))
            if not args.yes:
                print("PREVIEW: rerun with --yes after the user agreed")
                return 0
            if wiki_path and not exists and answers.get("wiki", "connected") == "connected":
                if args.create_wiki:
                    if not args.evidence_text:
                        raise ValueError("--create-wiki needs --evidence-text with the user's words")
                    create_wiki(cwd, wiki_path, "user-message", args.evidence_text, answers)
                else:
                    wiki_path = None  # nothing there yet: connect it later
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
