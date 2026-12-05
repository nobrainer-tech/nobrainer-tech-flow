#!/usr/bin/env python3
"""Per-user consent records for Flow actions that write outside the working copy.

Consents never live in the repository: a commit could otherwise forge one. The store is
`$NOBRAINER_CONSENT_DIR`, else `$XDG_CONFIG_HOME/nobrainer/consents`, else
`~/.config/nobrainer/consents`, one JSON file per project. A grant needs the user's own
words as evidence: either typed at a terminal prompt now, or quoted verbatim from the
user's message with `--evidence-source user-message`. A changed target or base branch
needs a new grant. Exit codes for `check`: 0 allow, 3 deny or missing, 2 error.

Merging is the one action that is on by default: `merge_policy` allows it when the DoD is
met (flow_merge.py) unless the project set `pr.auto_merge` false, the user recorded a
`deny` for `auto_merge` (for the repository, or for one base branch), or the user's
environment sets `NOBRAINER_FLOW_AUTO_MERGE=off`. A recorded `allow` still lets a merge
through without the DoD check: it is the user's own word for that repository and base.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_config import SCOPES, ConfigError, _git, load, config_path, main_checkout, write_atomic  # noqa: E402
from flow_lock import held  # noqa: E402

EVIDENCE_SOURCES = ("terminal", "user-message")
# A consent for these acts on one base branch; a grant must name it and a check must match it.
BRANCH_SCOPES = ("auto_merge", "push_base")
# The user-wide switch for merge-when-done: off, 0, false or no turns it off everywhere.
USER_SWITCH = "NOBRAINER_FLOW_AUTO_MERGE"


def store_dir() -> Path:
    explicit = os.environ.get("NOBRAINER_CONSENT_DIR")
    if explicit:
        return Path(explicit)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "nobrainer" / "consents"


def project_identity(cwd: Path) -> str:
    """The configured project.id, else the normalized origin URL, else the checkout path."""
    status, document = load(config_path(cwd))
    if status == "V2" and document["project"]["id"]:
        return document["project"]["id"]
    remote = _git(cwd, "remote", "get-url", "origin")
    if remote:
        text = remote.strip().removesuffix(".git")
        for prefix in ("https://", "http://", "ssh://", "git@"):
            text = text.removeprefix(prefix)
        return text.replace(":", "/", 1).split("@")[-1].lower()
    return str(main_checkout(cwd))


def store_file(project: str) -> Path:
    return store_dir() / (hashlib.sha256(project.encode("utf-8")).hexdigest()[:24] + ".json")


def read_records(project: str) -> dict:
    path = store_file(project)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("project") != project:
        raise ConfigError("consent file belongs to another project")
    return data.get("consents", {})


def grant(project: str, scope: str, decision: str, target: str, base_branch: str | None,
          evidence_source: str, evidence_text: str, actor: str) -> dict:
    if scope not in SCOPES:
        raise ConfigError(f"unknown scope {scope!r}; use one of {', '.join(SCOPES)}")
    if decision not in ("allow", "deny"):
        raise ConfigError("decision must be allow or deny")
    if evidence_source not in EVIDENCE_SOURCES:
        raise ConfigError("evidence must come from the user: terminal or user-message")
    words = " ".join((evidence_text or "").split())
    if len(words) < 2 or len(words) > 1000:
        raise ConfigError("evidence must quote the user's own words (2 to 1000 characters)")
    if not target:
        raise ConfigError("target is required (repository, wiki path or schedule)")
    if scope in BRANCH_SCOPES and not base_branch and decision == "allow":
        raise ConfigError(f"{scope} acts on one base branch: pass --base-branch")
    with project_lock(project):  # read-modify-write: a concurrent revoke must not come back
        return _save(project, scope, {
            "decision": decision, "project_id": project, "target": target, "base_branch": base_branch,
            "actor": actor, "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "evidence": {"source": evidence_source, "text": words},
        })


def project_lock(project: str):
    path = store_file(project).with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    return held(path, what="the consent store")


def _save(project: str, scope: str, record: dict) -> dict:
    records = read_records(project)
    records[scope] = record
    path = store_file(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    write_atomic(path, json.dumps({"project": project, "consents": records}, indent=2) + "\n")
    os.chmod(path, 0o600)
    return records[scope]


def revoke(project: str, scope: str) -> bool:
    with project_lock(project):
        records = read_records(project)
        if scope not in records:
            return False
        del records[scope]
        write_atomic(store_file(project), json.dumps({"project": project, "consents": records}, indent=2) + "\n")
        return True


def same_target(recorded: str, given: str) -> bool:
    """Repository names (owner/name) compare without case; filesystem paths exactly."""
    path_like = re.compile(r"^(?:[/~.]|[A-Za-z]:[\\/])")
    if path_like.match(recorded) or path_like.match(given):
        return recorded == given
    return recorded.lower() == given.lower()


def check(project: str, scope: str, target: str | None = None, base_branch: str | None = None) -> tuple[bool, str]:
    """(allowed, reason). Missing, denied or out-of-scope records deny."""
    try:
        record = read_records(project).get(scope)
    except (OSError, ValueError) as exc:
        return False, f"CONSENT_UNREADABLE: {exc}"
    if record is None:
        return False, f"CONSENT_MISSING: {scope}"
    if record.get("decision") != "allow":
        return False, f"CONSENT_DENIED: {scope}"
    if record.get("evidence", {}).get("source") not in EVIDENCE_SOURCES or not record.get("evidence", {}).get("text"):
        return False, f"CONSENT_WITHOUT_USER_EVIDENCE: {scope}"
    if not target:
        return False, f"CONSENT_TARGET_REQUIRED: {scope} is bound to one target; pass it"
    if not same_target(str(record.get("target", "")), target):
        return False, f"CONSENT_SCOPE_CHANGED: {scope} was given for {record.get('target')}"
    if scope in BRANCH_SCOPES:
        if not base_branch or not record.get("base_branch"):
            return False, f"CONSENT_BRANCH_REQUIRED: {scope} is bound to one base branch"
        if record.get("base_branch") != base_branch:
            return False, f"CONSENT_SCOPE_CHANGED: {scope} was given for branch {record.get('base_branch')}"
    elif base_branch and record.get("base_branch") not in (None, base_branch):
        return False, f"CONSENT_SCOPE_CHANGED: {scope} was given for branch {record.get('base_branch')}"
    return True, f"CONSENT_ALLOWED: {scope}"


def _deny_applies(record: dict, target: str | None, base_branch: str | None) -> bool:
    """A deny covers TARGET and BASE_BRANCH unless it names another one; unknown counts as covered."""
    named_target, named_branch = record.get("target"), record.get("base_branch")
    if named_target and target and not same_target(str(named_target), target):
        return False
    return not (named_branch and base_branch and named_branch != base_branch)


def merge_policy(project: str, target: str | None, base_branch: str | None, project_on: bool) -> tuple[str, str]:
    """How a merge into BASE_BRANCH of TARGET is decided: (EXPLICIT | DEFAULT | OFF, reason).

    EXPLICIT: the user's recorded allow covers it. DEFAULT: merge when the DoD is met
    (flow_merge.readiness). OFF: auto-merge is switched off here; the merge needs the
    user's recorded allow."""
    allowed, reason = check(project, "auto_merge", target, base_branch)
    if allowed:
        return "EXPLICIT", reason
    try:
        record = read_records(project).get("auto_merge")
    except (OSError, ValueError) as exc:
        return "OFF", f"CONSENT_UNREADABLE: {exc}"
    if record and record.get("decision") == "deny" and _deny_applies(record, target, base_branch):
        return "OFF", "CONSENT_DENIED: auto_merge"
    if os.environ.get(USER_SWITCH, "").strip().lower() in ("off", "0", "false", "no"):
        return "OFF", f"AUTO_MERGE_OFF_FOR_USER: {USER_SWITCH}=off"
    if not project_on:
        return "OFF", "AUTO_MERGE_OFF_FOR_PROJECT: pr.auto_merge is false"
    return "DEFAULT", "AUTO_MERGE_ON: merge when the DoD is met on the head commit"


def _terminal_evidence(project: str, scope: str) -> str:
    if not sys.stdin.isatty():
        raise ConfigError("terminal evidence needs an interactive terminal; quote the user's message instead")
    print(f"Allow '{scope}' for {project}? Type yes and a short reason: ", end="", flush=True)
    answer = sys.stdin.readline().strip()
    if not answer.lower().startswith("yes"):
        raise ConfigError("not confirmed at the terminal")
    return answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--project", help="project identity (default: project.id, origin URL or checkout path)")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("grant", "deny"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--scope", required=True, choices=SCOPES)
        cmd.add_argument("--target", required=True)
        cmd.add_argument("--base-branch")
        cmd.add_argument("--evidence-source", required=True, choices=EVIDENCE_SOURCES)
        cmd.add_argument("--evidence-text", help="the user's words, verbatim (user-message)")
        cmd.add_argument("--actor", default="user")
    cmd = sub.add_parser("revoke")
    cmd.add_argument("--scope", required=True, choices=SCOPES)
    cmd = sub.add_parser("check")
    cmd.add_argument("--scope", required=True, choices=SCOPES)
    cmd.add_argument("--target", required=True)
    cmd.add_argument("--base-branch")
    sub.add_parser("list")
    args = parser.parse_args(argv)
    project = args.project or project_identity(args.cwd)
    try:
        if args.command in ("grant", "deny"):
            text = args.evidence_text
            if args.evidence_source == "terminal":
                text = _terminal_evidence(project, args.scope)
            record = grant(project, args.scope, "allow" if args.command == "grant" else "deny", args.target,
                           args.base_branch, args.evidence_source, text, args.actor)
            print(json.dumps({"status": "RECORDED", "scope": args.scope, **record}, indent=2))
            return 0
        if args.command == "revoke":
            print("REVOKED" if revoke(project, args.scope) else "NOT_PRESENT")
            return 0
        if args.command == "list":
            print(json.dumps({"project": project, "store": str(store_file(project)),
                              "consents": read_records(project)}, indent=2))
            return 0
        allowed, reason = check(project, args.scope, args.target, args.base_branch)
        print(reason)
        return 0 if allowed else 3
    except (ConfigError, OSError, ValueError) as exc:
        print(f"CONSENT_NOT_SAVED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
