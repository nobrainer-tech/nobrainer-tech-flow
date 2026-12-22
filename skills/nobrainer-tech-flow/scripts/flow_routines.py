#!/usr/bin/env python3
"""Set up the PR-review and issue-review routines for one repository, once per kind.

`plan` (the default, writes nothing) shows what would be installed and what already
exists; `apply` installs only NEW routines, needs the user's recorded `routines`
consent for this repository, and reads every write back. Targets:

- `github`: a GitHub Actions workflow in `.github/workflows/`, triggered by pull-request
  or issue events with a daily fallback; commit it through a PR. With `--agent`, it
  also runs Claude Code or Codex when the named secret is set; Flow never stores it.
- `claude-code`, `codex`: a crontab line that runs `routine_run.py` with that tool
  headless (the CLIs have no scheduler of their own), under hard caps.
- `cron`: a crontab line for any other tool: the deterministic checks only.

A routine kind an installed role pack registers (`flow_packs.py`) installs only for
`claude-code` or `codex`, as a commented-out crontab line: it stays off until the user
removes the leading `#`.

One routine per repository and kind, whatever the target: an existing one (a workflow
or crontab line carrying `flow-routine: <kind>`, or any file already at the workflow's
path) is kept, never doubled or replaced.
Exit codes: 0 done, 2 error or failed readback, 3 consent missing.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_packs  # noqa: E402
import routine_templates as templates  # noqa: E402


def flow_version() -> str:
    return (HERE.parent / "VERSION").read_text(encoding="utf-8").strip()


def crontab_command() -> str:
    return os.environ.get("FLOW_CRONTAB", "crontab")


def read_crontab() -> list[str]:
    """The user's crontab lines; empty when there is none or no `crontab` program."""
    try:
        done = subprocess.run([crontab_command(), "-l"], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return []
    if done.returncode != 0:
        if "no crontab" in done.stderr.lower():
            return []
        raise RuntimeError(done.stderr.strip() or "crontab -l failed")
    return done.stdout.splitlines()


def write_crontab(lines: list[str]) -> None:
    text = "\n".join(lines) + "\n"
    done = subprocess.run([crontab_command(), "-"], input=text, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or "crontab - failed")


def pack_kinds(repo: Path | None = None) -> dict[str, Path]:
    """Routine kinds the installed role packs register (`flow_packs.py list`), each with the
    folder that holds its pack."""
    return {entry["kind"]: Path(pack["path"]).parent for pack in flow_packs.discover(repo)[0]
            for entry in pack["routines"]}


def existing(repo: Path, project: str) -> list[dict]:
    """Every Flow routine already set up for this repository: workflows and crontab lines."""
    found, kinds = [], (*templates.KINDS, *pack_kinds(repo))
    folder = repo / ".github" / "workflows"
    for path in sorted(folder.glob("*.y*ml")) if folder.is_dir() else ():
        text = path.read_text(encoding="utf-8", errors="replace")
        for kind in kinds:
            if f"{templates.MARKER} {kind}" in text or path == templates.workflow_path(repo, kind):
                found.append({"kind": kind, "target": "github", "location": str(path), "content": text})
    for line in read_crontab():
        for kind in kinds:
            if line.rstrip().endswith(f"{templates.MARKER} {kind} {project}"):
                agent = next((a for a in ("claude-code", "codex") if f"--agent {a}" in line), "cron")
                found.append({"kind": kind, "target": agent, "location": "crontab", "content": line})
    return found


def comments_allowed(project: str) -> bool:
    """A workflow may comment only when the `issues` consent is recorded at install."""
    return consent_store.check(project, "issues", project)[0]


def desired(kind: str, target: str, agent: str, repo: Path, project: str) -> tuple[str, str]:
    """(location, content) of the routine to install."""
    if target == "github":
        path = templates.workflow_path(repo, kind)
        return str(path), templates.workflow(kind, flow_version(), agent, comments_allowed(project))
    log = flow_config.state_dir(repo) / "routines" / f"{kind}.log"
    runner_agent = target if target in ("claude-code", "codex") else "none"
    return "crontab", templates.cron_line(kind, project, repo, runner_agent, HERE / "routine_run.py", log,
                                          pack_kinds(repo).get(kind))


def plan(cwd: Path, target: str, kinds: list[str], agent: str) -> dict:
    repo = flow_config.main_checkout(cwd)
    project = consent_store.project_identity(cwd)
    status, document = flow_config.load(flow_config.config_path(cwd))
    tracker = document["tracker"]["mode"] if status == "V2" else "files"
    have = existing(repo, project)  # every target: one routine per repository and kind
    entries = []
    for kind in kinds:
        entry = {"kind": kind, "target": target,
                 "notes": templates.describe(target, agent, target == "github" and comments_allowed(project))}
        if kind not in templates.KINDS and target not in ("claude-code", "codex"):
            entry.update(state="SKIPPED", reason="a role pack's routine runs an agent where the pack is installed: "
                                                 "use --target claude-code or codex")
        elif kind == "issue-review" and tracker != "issues":
            entry.update(state="SKIPPED", reason=f"tracker.mode is {tracker}; issue review needs issues")
        elif target == "github" and not project.startswith("github.com/"):
            entry.update(state="SKIPPED", reason="origin is not a GitHub repository")
        else:
            location, content = desired(kind, target, agent, repo, project)
            entry.update(location=location, content=content)
            same = [item for item in have if item["kind"] == kind]
            if not same:
                entry["state"] = "NEW"
            elif any(item["target"] == target and item["content"] == content for item in same):
                entry["state"] = "EXISTS"
            elif any(item["target"] == target for item in same):
                entry.update(state="EXISTS_DIFFERENT", reason="kept as it is; edit or delete it, then apply again")
            else:
                other = same[0]
                entry.update(state="EXISTS_ELSEWHERE",
                             reason=f"one routine per repository and kind: {other['target']} at {other['location']}")
        entries.append(entry)
    return {"project": project, "repo": str(repo), "log_dir": str(flow_config.state_dir(repo) / "routines"),
            "routines": entries}


def apply(result: dict) -> list[str]:
    """Install the NEW entries and read them back. Returns problems (empty when all read back)."""
    new = [entry for entry in result["routines"] if entry["state"] == "NEW"]
    cron = [entry["content"] for entry in new if entry["location"] == "crontab"]
    for entry in new:
        if entry["location"] != "crontab":
            path = Path(entry["location"])
            if path.exists():  # appeared since the plan: never replaced
                entry.update(state="EXISTS_DIFFERENT", reason="the file appeared after the plan; kept as it is")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            flow_config.write_atomic(path, entry["content"])
    if cron:
        Path(result["log_dir"]).mkdir(parents=True, exist_ok=True)
        write_crontab(read_crontab() + cron)
    problems = []
    current = read_crontab() if cron else []
    for entry in new:
        if entry["state"] != "NEW":
            continue
        if entry["location"] == "crontab":
            ok = entry["content"] in current
        else:
            path = Path(entry["location"])
            ok = path.is_file() and path.read_text(encoding="utf-8") == entry["content"]
        entry["state"] = "APPLIED" if ok else "READBACK_FAILED"
        if not ok:
            problems.append(f"{entry['kind']}: {entry['location']} does not hold what was written")
    return problems


def render(result: dict, show: bool) -> str:
    lines = [f"PROJECT: {result['project']}"]
    for entry in result["routines"]:
        where = entry.get("location", "-")
        lines.append(f"ROUTINE {entry['kind']} -> {entry['target']}: {entry['state']} ({where})")
        if entry.get("reason"):
            lines.append(f"  {entry['reason']}")
        lines.extend(f"  note: {note}" for note in entry["notes"])
        if show and entry["state"] == "NEW":
            lines.extend("  | " + line for line in entry["content"].splitlines())
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command")
    for name in ("plan", "apply"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--target", choices=templates.TARGETS, default="github")
        cmd.add_argument("--kind", default="all", help="pr-review, issue-review, a role pack's kind, or all")
        cmd.add_argument("--agent", choices=templates.AGENTS, default="none",
                         help="github only: also run this agent when its secret is set")
        cmd.add_argument("--show", action="store_true", help="print what NEW routines would contain")
        cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command is None:  # no subcommand: the dry run
        args = parser.parse_args([*(argv if argv is not None else sys.argv[1:]), "plan"])
    known = [*templates.KINDS, *pack_kinds(args.cwd)]
    if args.kind != "all" and args.kind not in known:
        parser.error(f"--kind must be one of {', '.join(known)} or all")
    kinds = known if args.kind == "all" else [args.kind]
    agent = args.agent if args.target == "github" else "none"
    try:
        result = plan(args.cwd, args.target, kinds, agent)
        if args.command == "apply" and any(entry["state"] == "NEW" for entry in result["routines"]):
            allowed, reason = consent_store.check(result["project"], "routines", result["project"])
            if not allowed:
                print(f"{reason}\nNothing was installed. Ask the user once; record their words with "
                      f"consent_store.py grant --scope routines --target {result['project']} "
                      "--evidence-source user-message --evidence-text \"<their words>\"", file=sys.stderr)
                return 3
            problems = apply(result)
            if problems:
                print(render(result, False))
                print("READBACK_FAILED: " + "; ".join(problems), file=sys.stderr)
                return 2
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(render(result, args.show))
            if args.command == "plan":
                print("DRY_RUN: nothing was written; run apply to install the NEW routines")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ROUTINES_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
