#!/usr/bin/env python3
"""Deterministic gates that flow_guard.py's PreToolUse and SessionStart hooks call.

- Commit guard: `git commit` is denied when the staged change adds a file under
  `.nobrainer/`, a log file or an environment file, or when the commit would add a line
  that looks like a credential (with `-a` or pathspecs, the unstaged changes count too).
  Already tracked files are the project's choice and pass.
- Merge gate, only in a project with a v2 `.nobrainer/flow.json`: `gh pr merge` passes
  when the PR's DoD is met on its head commit (flow_merge.py: DoD `PASS` for that commit,
  green required checks, reviews in, threads resolved), or when the user's recorded
  `auto_merge` consent covers the PR's own base and repository. With auto-merge switched
  off (consent_store.merge_policy) only the recorded consent lets it through.
- Consent gate, in the same projects: `gh issue create` needs `issues`, a push to the base
  branch needs `push_base`, and deleting a remote branch, a repository or an unmerged
  local branch needs `delete`. A push is checked against the branches it would write
  (flow_targets.py); an unresolved push is denied only when `project.base_branch` is set.
  Consents come from the user's store (consent_store.py), never from the repository.
- Compaction state: one line with the branch, the commit, the tracker and the DoD
  verdict for this commit, re-injected after compaction.

Like flow_guard.py this reads command text: `sh -c`, variables or aliases can hide a
command. Every function fails open (returns None) on input it cannot read.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_targets  # noqa: E402
NEW_FILE_BLOCKED = (
    (re.compile(r"(^|/)\.nobrainer/"), "Flow working state (.nobrainer/) stays out of Git"),
    (re.compile(r"\.log$"), "log files stay out of Git"),
    (re.compile(r"(^|/)\.env(\.(?!example$|sample$|template$)[^/]+)?$"), "environment files hold secrets"),
)
GATED = (
    (re.compile(r"^gh\s+(?:--\S+=\S+\s+|-\S+\s+\S+\s+)*pr\s+merge\b"), "auto_merge"),
    (re.compile(r"^gh\s+(?:--\S+=\S+\s+|-\S+\s+\S+\s+)*issue\s+create\b"), "issues"),
    (re.compile(r"^gh\s+(?:--\S+=\S+\s+|-\S+\s+\S+\s+)*repo\s+delete\b"), "delete"),
    (re.compile(r"^git\s+(?:-\S+\s+\S+\s+)*push\b.*(?:\s--delete\b|\s-d\b|\s:\S+)"), "delete"),
    (re.compile(r"^git\s+(?:-\S+\s+\S+\s+)*branch\s+(?:.*\s)?-D\b"), "delete"),
)


def _run(cwd: str | None, *args: str) -> str | None:
    try:
        done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def segments(command: str) -> list[str]:
    return flow_targets.segments(command)


def commit_guard(command: str, cwd: str | None) -> str | None:
    """A deny reason when a `git commit` would add blocked files or credentials."""
    commits = [part for part in segments(command) if re.match(r"^git\s+(?:-\S+\s+\S+\s+)*commit\b", part)]
    if not commits:
        return None
    added = _run(cwd, "git", "diff", "--cached", "--name-only", "--diff-filter=A")
    if added is None:
        return None
    # `-a` and pathspecs commit working-tree changes the index does not hold yet.
    extra = []
    for part in commits:
        every, paths = flow_targets.commit_scope(part)
        if every or paths:
            extra.append(["--", *paths] if paths else [])
    reasons = []
    for name in added.splitlines():
        for pattern, why in NEW_FILE_BLOCKED:
            if pattern.search(name):
                reasons.append(f"{name}: {why}")
                break
    diff = _run(cwd, "git", "diff", "--cached", "--unified=0", "--no-color") or ""
    for spec in extra:
        diff += _run(cwd, "git", "diff", "HEAD", "--unified=0", "--no-color", *spec) or ""
    try:
        from flow_guard import CREDENTIALS  # noqa: PLC0415 - one list of credential shapes
    except ImportError:
        CREDENTIALS = ()
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++") and any(p.search(line) for p in CREDENTIALS):
            reasons.append("a line this commit would add looks like a credential")
            break
    if not reasons:
        return None
    return ("Flow commit guard: " + "; ".join(reasons[:5]) + ". Unstage it (git restore --staged <path>), "
            "keep working state in .nobrainer/ and secrets in the credential store, then commit again.")


def _base_branch(cwd: str | None, document: dict) -> str:
    configured = document["project"]["base_branch"]
    if configured:
        return configured
    head = _run(cwd, "git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return head.strip().removeprefix("origin/") if head else "main"


def _push_to_base(part: str, cwd: str | None, base: str, base_configured: bool) -> bool:
    """True when this push writes the base branch, or cannot be resolved while the project
    names a protected base. An unresolved push in a project without one stays allowed."""
    try:
        words = shlex.split(part)
    except ValueError:
        return False
    if words[:1] != ["git"] or "push" not in words:
        return False
    branches = flow_targets.push_branches(part, cwd, base)
    if branches is None:
        return base_configured
    return base in branches


def repo_of(command_part: str, cwd: str | None) -> str | None:
    """The target of a gh command, using gh itself for checkout defaults."""
    assigned, command_part = flow_targets.env_prefix(command_part)
    try:
        words = shlex.split(command_part)
    except ValueError:
        return None
    if words[:1] == ["git"]:
        remote = _run(cwd, "git", "remote", "get-url", "origin")
        return _normalize_remote(remote) if remote else None
    host = assigned.get("GH_HOST", os.environ.get("GH_HOST", "")) or "github.com"
    if "repo" in words and words[words.index("repo") + 1:words.index("repo") + 2] == ["delete"]:
        named = [w for w in words[words.index("delete") + 1:] if not w.startswith("-")]
        if named:
            return flow_targets.github_target(named[0], host)
    for index, word in enumerate(words):
        if word in ("-R", "--repo") and index + 1 < len(words):
            return flow_targets.github_target(words[index + 1], host)
        if word.startswith("--repo="):
            return flow_targets.github_target(word.split("=", 1)[1], host)
    env_repo = assigned.get("GH_REPO", os.environ.get("GH_REPO"))
    if env_repo:
        return flow_targets.github_target(env_repo, host)
    if "GH_HOST" in assigned or "GH_REPO" in assigned:
        return None  # make a shell-local selection explicit with --repo
    resolved = _run(cwd, "gh", "repo", "view", "--json", "url", "--jq", ".url")
    if resolved:
        return flow_targets.github_target(resolved)
    return None


def _normalize_remote(url: str) -> str | None:
    parts = url.strip().removesuffix(".git").replace(":", "/").split("/")
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 else None


def push_destination(command_part: str, cwd: str | None) -> str | None:
    """`owner/name` a `git push` writes to: its positional remote's push URL, else origin's."""
    try:
        words = shlex.split(command_part)
    except ValueError:
        return None
    rest = [w for w in words[words.index("push") + 1:] if not w.startswith("-")] if "push" in words else []
    remote = rest[0] if rest else "origin"
    if "/" in remote or ":" in remote:  # a URL or path given directly
        return _normalize_remote(remote)
    options = words[1:words.index("push")] if words[:1] == ["git"] and "push" in words else []
    url = _run(cwd, "git", *options, "remote", "get-url", "--push", remote)  # the command's own -c/-C apply
    return _normalize_remote(url) if url else None


def consent_gate(command: str, cwd: str | None) -> str | None:
    """A deny reason when a gated action lacks the user's recorded consent."""
    try:
        import consent_store  # noqa: PLC0415
        from flow_config import config_path, load  # noqa: PLC0415
    except ImportError:
        return None
    folder = Path(cwd) if cwd else Path.cwd()
    status, document = load(config_path(folder))
    if status != "V2":
        return None  # Flow config v2 not set up here: the gate stays out of the way.
    base = _base_branch(cwd, document)
    needed = []
    for part in segments(command):
        for pattern, scope in GATED:
            if pattern.search(flow_targets.env_prefix(part)[1]):
                if scope == "auto_merge":  # the PR's own base and repository, not the configured ones
                    denied = merge_gate(part, cwd, document, folder)
                    if denied:
                        return denied
                    continue
                target = (push_destination(part, cwd) if part.startswith("git") and " push" in part
                          else repo_of(part, cwd))
                needed.append((scope, target, base))
        if _push_to_base(part, cwd, base, bool(document["project"]["base_branch"])):
            needed.append(("push_base", push_destination(part, cwd), base))
    if not needed:
        return None
    project = consent_store.project_identity(folder)
    for scope, target, branch in dict.fromkeys(needed):
        bound = scope in consent_store.BRANCH_SCOPES
        allowed, reason = consent_store.check(project, scope, target=target, base_branch=branch if bound else None)
        if not allowed:
            if not target:
                return f"Flow consent gate: {reason} for {project}. Resolve the command's destination explicitly."
            return (f"Flow consent gate: {reason} for {project}. Ask the user once; if they agree, record "
                    f"their words with consent_store.py grant --scope {scope} --target {target or '<repo>'} "
                    f"{'--base-branch ' + branch + ' ' if bound else ''}"
                    "--evidence-source user-message --evidence-text '<their words>', then retry. "
                    "Meanwhile continue other work.")
    return None


def merge_gate(part: str, cwd: str | None, document: dict, folder: Path) -> str | None:
    """A deny reason when `gh pr merge` may not run now; None when the DoD is met or the
    user's recorded consent covers this PR's repository and base."""
    import consent_store  # noqa: PLC0415
    import flow_merge  # noqa: PLC0415

    project = consent_store.project_identity(folder)
    facts = flow_targets.pr_view(part, cwd, flow_merge.FIELDS)
    if not facts:
        return ("Flow merge gate (auto_merge): the pull request or its base could not be read from GitHub "
                f"for {project}. Name the PR and its repository (-R owner/name), then retry.")
    target, branch = facts["target"], facts["baseRefName"]
    policy, reason = consent_store.merge_policy(project, target, branch, document["pr"]["auto_merge"])
    head = facts.get("headRefOid") or ""
    if policy == "EXPLICIT":  # a standing allow skips the DoD check; the merge still names the head it read
        pinned = pinned_head(part)
        if not pinned or (head and pinned != head):  # GitHub enforces the pin; an unread head accepts any pin
            return (f"Flow merge gate (auto_merge): the user's allow covers this merge; pin it to the head you read "
                    f"with --match-head-commit {head or '<the PR head SHA>'} so a later push cannot merge unseen.")
        return None
    if policy == "OFF":
        return (f"Flow merge gate (auto_merge): {reason} for {project}. Auto-merge is off here, so ask the "
                "user once; if they agree, record their words with consent_store.py grant --scope auto_merge "
                f"--target {target} --base-branch {branch} --evidence-source user-message --evidence-text '<their words>', then "
                "retry. Meanwhile continue other work.")
    blockers = flow_merge.readiness(folder, facts)
    if blockers:
        return ("Flow merge gate (auto_merge): MERGE_NOT_READY: " + "; ".join(blockers)
                + ". Fix these and merge again; once they pass nobody needs to be asked.")
    if pinned_head(part) != head:  # a push after this check must not ride on its verdict
        return (f"Flow merge gate (auto_merge): the DoD is met on {head[:12]}; pin the merge to that commit "
                f"with --match-head-commit {head} so a later push cannot merge unchecked.")
    return None


def pinned_head(part: str) -> str | None:
    """The SHA `gh pr merge --match-head-commit` names in PART, if any."""
    try:
        words = shlex.split(part)
    except ValueError:
        return None
    for index, word in enumerate(words):
        if word.startswith("--match-head-commit="):
            return word.split("=", 1)[1]
        if word == "--match-head-commit" and index + 1 < len(words):
            return words[index + 1]
    return None


def compact_state(cwd: str | None) -> str | None:
    """One safe line about the current task state, or None outside a v2 project."""
    try:
        from flow_config import config_path, load, state_dir  # noqa: PLC0415
    except ImportError:
        return None
    folder = Path(cwd) if cwd else Path.cwd()
    status, document = load(config_path(folder))
    if status != "V2":
        return None
    safe = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")
    branch = (_run(cwd, "git", "rev-parse", "--abbrev-ref", "HEAD") or "?").strip()
    branch = branch if safe.match(branch) else "(name not shown)"
    head = (_run(cwd, "git", "rev-parse", "HEAD") or "").strip()
    verdicts = []
    dod = state_dir(folder) / "dod"
    if head and dod.is_dir():
        for path in sorted(dod.glob(f"*-{head}.json"))[:3]:
            key = path.name[: -len(f"-{head}.json")]
            try:
                import json  # noqa: PLC0415

                verdict = json.loads(path.read_text(encoding="utf-8")).get("verdict", "?")
            except (OSError, ValueError):
                continue
            if safe.match(key) and safe.match(str(verdict)):
                verdicts.append(f"{key} {verdict}")
    return (f"Flow state: branch {branch} at {head[:12] or '?'}; tracker {document['tracker']['mode']}; "
            f"DoD for this commit: {', '.join(verdicts) or 'none recorded'}. "
            "Re-read the tracker entry before continuing.")


def wiki_tidy_start(cwd: str | None) -> str | None:
    """Start the 48-hour wiki tidy in the background when it is due; one line, or None.

    Only in a v2 project whose wiki is connected and whose tidy mode is not off. The
    mechanical mode needs the user's wiki_write consent; without it the run is an audit.
    """
    try:
        import consent_store  # noqa: PLC0415
        from flow_config import config_path, load  # noqa: PLC0415
    except ImportError:
        return None
    folder = Path(cwd) if cwd else Path.cwd()
    status, document = load(config_path(folder))
    if status != "V2" or document["wiki"]["state"] != "connected" or not document["wiki"]["path"]:
        return None
    tidy = document["wiki"]["tidy"]
    if tidy["mode"] == "off":
        return None
    root = Path(document["wiki"]["path"]).expanduser()
    script = Path(__file__).resolve().parents[2] / "nobrainer-wiki" / "scripts" / "wiki_tidy.py"
    if not root.is_dir() or not script.is_file():
        return None
    sys.path.insert(0, str(script.parent))
    import wiki_tidy  # noqa: PLC0415

    state = wiki_tidy.default_state(root)  # one local state per wiki, shared by every project and runner
    due, reason = wiki_tidy.is_due(root, tidy["interval_hours"], state)
    if not due:
        return None
    mode = tidy["mode"]
    wiki_target = str(root.resolve())
    if mode == "mechanical" and not consent_store.check(consent_store.project_identity(folder), "wiki_write",
                                                        target=wiki_target)[0]:
        mode = "audit"
    subprocess.Popen([sys.executable, str(script), "run", str(root), "--mode", mode, "--state", str(state),
                      "--interval-hours", str(tidy["interval_hours"])],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return (f"Flow: wiki tidy started in the background ({mode}; {reason}). The report will be in "
            f"{state / 'tidy-report.json'}; act only on what it names.")
