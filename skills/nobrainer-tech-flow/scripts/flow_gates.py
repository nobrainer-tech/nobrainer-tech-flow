#!/usr/bin/env python3
"""Deterministic gates that flow_guard.py's PreToolUse and SessionStart hooks call.

- Commit guard: `git commit` is denied when the staged change adds a file under
  `.nobrainer/`, a log file or an environment file, or adds a line that looks like a
  credential. Already tracked files are the project's choice and pass.
- Consent gate, only in a project with a v2 `.nobrainer/flow.json`: `gh pr merge` needs
  the `auto_merge` consent, `gh issue create` needs `issues`, a push to the base branch
  needs `push_base`, and deleting a remote branch, a repository or an unmerged local
  branch needs `delete`. Consents come from the user's store (consent_store.py), never
  from the repository.
- Compaction state: one line with the branch, the commit, the tracker and the DoD
  verdict for this commit, re-injected after compaction.

Like flow_guard.py this reads command text: `sh -c`, variables or aliases can hide a
command. Every function fails open (returns None) on input it cannot read.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SEGMENT = re.compile(r"[;&|\n]")
NEW_FILE_BLOCKED = (
    (re.compile(r"(^|/)\.nobrainer/"), "Flow working state (.nobrainer/) stays out of Git"),
    (re.compile(r"\.log$"), "log files stay out of Git"),
    (re.compile(r"(^|/)\.env(\.(?!example$|sample$|template$)[^/]+)?$"), "environment files hold secrets"),
)
GATED = (
    (re.compile(r"^gh\s+(?:-\S+\s+\S+\s+)*pr\s+merge\b"), "auto_merge"),
    (re.compile(r"^gh\s+(?:-\S+\s+\S+\s+)*issue\s+create\b"), "issues"),
    (re.compile(r"^gh\s+(?:-\S+\s+\S+\s+)*repo\s+delete\b"), "delete"),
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
    return [part.strip() for part in SEGMENT.split(command.replace("\\\n", " ")) if part.strip()]


def commit_guard(command: str, cwd: str | None) -> str | None:
    """A deny reason when a `git commit` would add blocked files or credentials."""
    if not any(re.match(r"^git\s+(?:-\S+\s+\S+\s+)*commit\b", part) for part in segments(command)):
        return None
    added = _run(cwd, "git", "diff", "--cached", "--name-only", "--diff-filter=A")
    if added is None:
        return None
    reasons = []
    for name in added.splitlines():
        for pattern, why in NEW_FILE_BLOCKED:
            if pattern.search(name):
                reasons.append(f"{name}: {why}")
                break
    diff = _run(cwd, "git", "diff", "--cached", "--unified=0", "--no-color") or ""
    try:
        from flow_guard import CREDENTIALS  # noqa: PLC0415 - one list of credential shapes
    except ImportError:
        CREDENTIALS = ()
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++") and any(p.search(line) for p in CREDENTIALS):
            reasons.append("a staged line looks like a credential")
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


def _push_to_base(part: str, cwd: str | None, base: str) -> bool:
    try:
        words = shlex.split(part)
    except ValueError:
        return False
    if words[:1] != ["git"] or "push" not in words:
        return False
    rest = [w for w in words[words.index("push") + 1:] if not w.startswith("-")]
    current = (_run(cwd, "git", "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    if len(rest) >= 2:
        destinations = []
        for ref in rest[1:]:
            destination = ref.lstrip("+").split(":")[-1].removeprefix("refs/heads/")
            # HEAD (or @) as the destination means the current branch.
            destinations.append(current if destination in ("HEAD", "@") else destination)
        return base in destinations
    return current == base


def repo_of(command_part: str, cwd: str | None) -> str | None:
    """`owner/name` a gh command acts on: its --repo/-R value, else the origin remote's."""
    try:
        words = shlex.split(command_part)
    except ValueError:
        words = command_part.split()
    if words[:3] == ["gh", "repo", "delete"] or (len(words) > 3 and words[0] == "gh" and "repo" in words
                                                   and words[words.index("repo") + 1:words.index("repo") + 2] == ["delete"]):
        named = [w for w in words[words.index("delete") + 1:] if not w.startswith("-")]
        if named:  # gh repo delete <owner/name> names its target positionally
            return named[0].lower().removesuffix(".git").split("github.com/")[-1]
    for index, word in enumerate(words):
        if word in ("-R", "--repo") and index + 1 < len(words):
            return words[index + 1].lower().removesuffix(".git").split("github.com/")[-1]
        if word.startswith("--repo="):
            return word.split("=", 1)[1].lower().removesuffix(".git").split("github.com/")[-1]
    remote = _run(cwd, "git", "remote", "get-url", "origin")
    if not remote:
        return None
    parts = remote.strip().removesuffix(".git").replace(":", "/").split("/")
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 else None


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
    url = _run(cwd, "git", "remote", "get-url", "--push", remote)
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
            if pattern.search(part):
                target = push_destination(part, cwd) if part.startswith("git") and " push" in part else repo_of(part, cwd)
                needed.append((scope, target))
        if _push_to_base(part, cwd, base):
            needed.append(("push_base", push_destination(part, cwd)))
    if not needed:
        return None
    project = consent_store.project_identity(folder)
    for scope, target in dict.fromkeys(needed):
        allowed, reason = consent_store.check(project, scope, target=target,
                                              base_branch=base if scope in consent_store.BRANCH_SCOPES else None)
        if not allowed:
            return (f"Flow consent gate: {reason} for {project}. Ask the user once; if they agree, record "
                    f"their words with consent_store.py grant --scope {scope} --target {target or '<repo>'} "
                    f"{'--base-branch ' + base + ' ' if scope in consent_store.BRANCH_SCOPES else ''}"
                    "--evidence-source user-message --evidence-text '<their words>', then retry. "
                    "Meanwhile continue other work.")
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

    due, reason = wiki_tidy.is_due(root, tidy["interval_hours"])
    if not due:
        return None
    mode = tidy["mode"]
    wiki_target = str(root.resolve())
    if mode == "mechanical" and not consent_store.check(consent_store.project_identity(folder), "wiki_write",
                                                        target=wiki_target)[0]:
        mode = "audit"
    subprocess.Popen([sys.executable, str(script), "run", str(root), "--mode", mode],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return (f"Flow: wiki tidy started in the background ({mode}; {reason}). The report will be in "
            ".okf/tidy-report.json of the wiki; act only on what it names.")
