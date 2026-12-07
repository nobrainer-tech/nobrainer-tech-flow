#!/usr/bin/env python3
"""Write down a team's process from what its repository shows.

Without --write it only prints a preview of the process document and its SHA-256, and
changes nothing. With --write PATH --expect-sha SHA it writes exactly the approved
preview (a different rendering is refused), then reads the file back. Every rule names
its source and a mark: found, inferred or missing. Missing parts become questions, never
invented rules. Its "Definition of done" items use the `$ command` form that Flow's
flow_dod.py runs. Rules: ../references/process.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import process_ci  # noqa: E402
import process_sources as sources  # noqa: E402

FLAGS = re.compile(r"\s(-v|--verbose|-q|--quiet)(?=\s|$)")


def norm(command: str) -> str:
    text = " ".join(command.replace("npm run test", "npm test").split())
    text = re.sub(r"^python(?=\s)", "python3", text)
    return FLAGS.sub("", f" {text} ").strip()


def collect(root: Path, use_remote: bool) -> dict:
    facts = sources.local(root)
    facts["remote"] = sources.remote(root) if use_remote else {"error": "--remote was not used"}
    return facts


def checks(facts: dict) -> list[dict]:
    """Commands a change must pass: CI checks on pull requests, else documented ones."""
    seen, out = set(), []
    ci = [c for c in facts["workflows"] if c["on_pull_request"] and c["kind"] == "check"]
    documented = [c for c in facts["contributing_commands"] + facts["instruction_commands"]
                  + facts["package_scripts"] + facts["make_targets"] if c["kind"] == "check"]
    for item in ci or documented:
        key = (item.get("directory", ""), str(sorted((item.get("env") or {}).items())), norm(item["command"]))
        if key not in seen:
            seen.add(key)
            out.append({**item, "mark": "found" if ci else "inferred"})
    return out


def contradictions(facts: dict) -> list[str]:
    """Test commands a document names that CI on pull requests does not always run."""
    pr_ci = [c for c in facts["workflows"] if c["on_pull_request"]]
    if not pr_ci:
        return []  # no CI on pull requests: the documented commands are the only source
    tests = [c for c in pr_ci if process_ci.TEST.search(c["command"])]
    scripts = {norm(s["command"]): norm(s["runs"]) for s in facts["package_scripts"]}  # root package.json

    def commands(items: list[dict]) -> set[str]:
        # A document's command runs at the root; a CI step in a subdirectory is another command.
        out = {norm(part) for c in items if not c.get("directory")
               for part in re.split(r"&&|;", c["command"]) if part.strip()}
        return out | {scripts[c] for c in out if c in scripts}

    always = commands([c for c in tests if not c["condition"]])
    conditional = [c for c in tests if c["condition"]]
    where = ", ".join(f"`{c['source']}`" for c in (tests or pr_ci)[:3])
    runs = f"runs other test commands ({where})" if tests else f"runs no test command ({where})"
    found = []
    for item in facts["contributing_commands"] + facts["instruction_commands"]:
        name = norm(item["command"])
        if not process_ci.TEST.search(item["command"]) or name in always:
            continue
        guarded = [c for c in conditional if name in commands([c])]
        if guarded:
            found.append(f"`{item['source']}` names `{item['command']}`, but CI runs it only when "
                         f"`{guarded[0]['condition']}` (`{guarded[0]['source']}`), which may skip pull "
                         "requests. Is it required on every pull request?")
        else:
            found.append(f"`{item['source']}` names `{item['command']}`, but CI on pull requests {runs}. "
                         "Which one is the team's rule?")
    return found


def local_command(item: dict) -> str:
    """The command as CI runs it: its environment and working directory first."""
    prefix = ""
    if item.get("env"):
        prefix += "export " + " ".join(f"{k}={shlex.quote(v)}" for k, v in item["env"].items()) + " && "
    if item.get("directory"):
        prefix += f"cd {shlex.quote(item['directory'])} && "
    return prefix + item["command"]


def render(facts: dict, today: str) -> str:
    rem, questions = facts["remote"], []
    lines = ["# Team process", "",
             f"Written on {today} by nobrainer-context (process mode) from what this repository shows.",
             "Every rule names its source. Marks: **found** (read in that source), **inferred**",
             "(derived from several sources), **missing** (a question for the team, never a guessed rule).",
             "", "## Definition of done", ""]
    done = checks(facts)
    for item in done:
        # A backtick in a label would open a span flow_dod.py could take for the command.
        label = (item.get("step") or item["command"]).replace("`", "'")
        command = local_command(item)
        lines.append(f"- [ ] {label}: `$ {command}` ({item['mark']}: `{item['source']}`)")
    if facts["pr_template"]:
        lines.append(f"- [ ] The pull request template is filled in (found: `{facts['pr_template']}`)")
    if not done:
        questions.append("Which commands must pass before a change is merged? No CI check or documented "
                         "test command was found.")
    lines += ["", "## Required checks", ""]
    protection = rem.get("protection")
    if protection and protection["required_checks"]:
        names = ", ".join(f"`{c}`" for c in protection["required_checks"])
        lines.append(f"- Required status checks: {names} (found: {protection['source']})")
    else:
        why = rem.get("protection_error") or rem.get("error", "")
        questions.append(f"Which CI checks are required before merge? Branch protection is not set or not readable ({why}).")
        lines.append("- Required status checks: missing (see questions)")
    workflows = sorted({c["source"].rsplit(":", 1)[0] for c in facts["workflows"] if c["on_pull_request"]})
    for path in workflows:
        lines.append(f"- CI on pull requests: `{path}` (found)")
    labels = {"ci-only": "Runs only in CI", "other": "Also runs on pull requests, not read as a check"}
    for item in facts["workflows"]:
        if item["on_pull_request"] and item["kind"] in labels:
            lines.append(f"- {labels[item['kind']]}: `{item['command']}` (found: `{item['source']}`)")
    lines += ["", "## Review rule", ""]
    if protection:
        lines.append(f"- Approving reviews required: {protection['required_approvals']}"
                     f"{', code owners must approve' if protection['code_owner_reviews'] else ''}"
                     f" (found: {protection['source']})")
    if facts["codeowners"]:
        lines.append(f"- Code owners are named in `{facts['codeowners']}` (found)")
    merged = rem.get("merged")
    if merged:
        links = " ".join(merged["links"])
        lines.append(f"- Recent practice: median {merged['median_reviews']:g} review(s) per merged pull request, "
                     f"{merged['unreviewed']} of the last {merged['count']} merged without a GitHub review "
                     f"(inferred: {links})")
    if not (protection or facts["codeowners"] or merged):
        questions.append("Who reviews a change, and how many approvals does it need?")
        lines.append("- Missing (see questions)")
    lines += ["", "## Branch and merge rule", ""]
    branch = rem.get("default_branch")
    if branch:
        lines.append(f"- Default branch: `{branch}` (found: settings of {rem['repository']})")
    if protection and protection["pull_requests_required"]:
        lines.append(f"- Changes reach `{branch}` only through pull requests (found: {protection['source']})")
    elif merged:
        lines.append(f"- Changes reach `{branch}` through pull requests: {merged['count']} merged into it "
                     f"recently (inferred: {' '.join(merged['links'])})")
    else:
        questions.append("How does a change reach the main branch: branch naming, pull request, merge method?")
        lines.append("- How changes reach the main branch: missing (see questions)")
    if merged:
        lines.append(f"- Typical size: median {merged['median_changed_lines']:g} changed lines per merged "
                     f"pull request (inferred: last {merged['count']})")
    if facts["contributing"]:
        lines.append(f"- Contribution rules: `{facts['contributing']}` (found)")
    lines += ["", "## Test levels", ""]
    for level in facts["test_levels"]:
        lines.append(f"- {level['level']}: `{level['source']}` (found)")
    if not facts["test_levels"]:
        questions.append("Which test levels does the team keep (unit, integration, end-to-end), and where?")
        lines.append("- Missing (see questions)")
    lines += ["", "## Contradictions", ""]
    lines += [f"- {text}" for text in contradictions(facts)] or ["- None found."]
    lines += ["", "## Questions for the team", ""]
    lines += [f"{n}. {text}" for n, text in enumerate(questions, 1)] or ["None."]
    if not done and not facts["test_levels"]:
        lines += ["", "## Proposal (not found in this repository)", "",
                  "A minimal starting process for the team to accept, change or reject. It is not a rule",
                  "until the team says so.", "",
                  "- Every change goes through a pull request with one reviewer.",
                  "- Add one test command and run it in CI on every pull request.",
                  "- Write the definition of done here once that command exists."]
    return "\n".join(lines) + "\n"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write(root: Path, target: str, text: str, expect: str, replace: bool) -> int:
    path = (root / target).resolve()
    if root not in path.parents:
        print(f"REFUSED: {target} is outside the repository", file=sys.stderr)
        return 2
    if sha(text) != expect:
        print(f"REFUSED: the preview changed (now {sha(text)}); show the new preview and ask again",
              file=sys.stderr)
        return 2
    if path.exists() and not replace:
        print(f"REFUSED: {target} exists; pass --replace only when the owner approved replacing it",
              file=sys.stderr)
        return 2
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))  # exact bytes: no newline translation on Windows
    back = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"WROTE: {target}\nREADBACK: {'MATCH' if back == expect else 'MISMATCH'} {back}")
    return 0 if back == expect else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="repository root (default: current directory)")
    parser.add_argument("--remote", action="store_true", help="also read branch protection and merged PRs with gh")
    parser.add_argument("--json", action="store_true", help="print the collected facts instead of the document")
    parser.add_argument("--date", default=date.today().isoformat(), help="date written in the document")
    parser.add_argument("--write", metavar="PATH", help="write the approved preview to PATH in the repository")
    parser.add_argument("--expect-sha", help="SHA-256 of the approved preview (required with --write)")
    parser.add_argument("--replace", action="store_true", help="allow replacing an existing file")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    facts = collect(root, args.remote)
    if args.json:
        print(json.dumps(facts, indent=2))
        return 0
    text = render(facts, args.date)
    if args.write:
        if not args.expect_sha:
            parser.error("--write needs --expect-sha from the approved preview")
        return write(root, args.write, text, args.expect_sha, args.replace)
    sys.stdout.write(text)
    print(f"PREVIEW_SHA256: {sha(text)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
