"""What a shell command acts on, for the gates in flow_gates.py: no network, no writes.

- `segments`: the simple commands of a command line, split on unquoted `;`, `&`, `|`
  and newlines; a quoted example is text, not a command. Command substitutions
  (`$(...)`, backticks) outside single quotes run, so they count as commands too.
- `commit_scope`: what a `git commit` takes besides the index: `-a` takes every
  tracked change, pathspecs (with or without `-i`/`-o`) take those paths.
- `push_branches`: the remote branches a `git push` writes, resolved the way Git does
  from the refspecs, `remote.<name>.push`, `push.default` and the upstream; None when
  it cannot be told locally.
- `pr_base`: the actual base branch and repository of the pull request `gh pr merge`
  names, read with `gh pr view`; None when GitHub cannot be asked.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess

COMMIT_VALUE_FLAGS = {"-m", "-F", "-c", "-C", "-t", "--message", "--file", "--author", "--date", "--template",
                      "--reuse-message", "--reedit-message", "--fixup", "--squash", "--cleanup", "--trailer",
                      "--pathspec-from-file"}


def run(cwd: str | None, *args: str, timeout: float = 5) -> str | None:
    try:
        done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _closing(text: str, start: int) -> int:
    """Index of the `)` that closes the `$(` whose body starts at START (len(text) if none)."""
    depth, quote, index = 1, None, start
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return len(text)


def segments(command: str) -> list[str]:
    """Simple commands, split on unquoted `;`, `&`, `|` and newlines, the way the shell
    reads quotes: text in single quotes and comments runs nothing; `$(...)` and
    backticks run outside single quotes (inside double quotes too) and are split again."""
    text = command.replace("\\\n", " ")
    parts, current, inner, quote, index = [], [], [], None, 0
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'" and index + 1 < len(text):
            current.append(text[index:index + 2])
            index += 2
            continue
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "$" and text[index + 1:index + 2] == "(":
            close = _closing(text, index + 2)
            inner += segments(text[index + 2:close])
            current.append(text[index:close + 1])
            index = close + 1
            continue
        elif char == "`":
            close = text.find("`", index + 1)
            close = len(text) if close < 0 else close
            inner += segments(text[index + 1:close])
            current.append(text[index:close + 1])
            index = close + 1
            continue
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and (not current or current[-1][-1:].isspace()):
            newline = text.find("\n", index)
            index = len(text) if newline < 0 else newline  # a comment runs nothing
            continue
        elif char in ";&|\n":
            parts.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()] + inner


def env_prefix(part: str) -> tuple[dict[str, str], str]:
    """Leading `NAME=value` assignments (optionally after `env`) and the command after them."""
    match = re.match(r"^\s*(?:env\s+)?((?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*)", part)
    assigned = dict(word.split("=", 1) for word in match.group(1).split()) if match else {}
    return assigned, part[match.end():] if match else part


def words_after(part: str, verb: str) -> list[str] | None:
    try:
        words = shlex.split(part)
    except ValueError:
        return None
    return words[words.index(verb) + 1:] if verb in words else None


def commit_scope(part: str) -> tuple[bool, list[str]]:
    """(all tracked changes, pathspecs) a `git commit` takes from the working tree."""
    rest = words_after(part, "commit") or []
    every, paths, skip = False, [], False
    for index, word in enumerate(rest):
        if skip:
            skip = False
            continue
        if word == "--":
            paths += rest[index + 1:]
            break
        if word in ("-a", "--all"):
            every = True
        elif word in COMMIT_VALUE_FLAGS:
            skip = True
        elif re.match(r"^-[A-Za-z]", word):  # a bundle such as -am or -qmtext
            for position, flag in enumerate(word[1:], start=1):
                every |= flag == "a"
                if flag == "S":  # -S[<keyid>]: the rest is the key, never more flags
                    break
                if flag in "mFCct":  # takes a value: the rest of the bundle, else the next word
                    skip = position == len(word) - 1
                    break
        elif not word.startswith("-"):
            paths.append(word)
    return every, paths


def git_config(cwd: str | None, key: str) -> str | None:
    value = run(cwd, "git", "config", "--get", key)
    return value.strip() if value and value.strip() else None


def push_branches(part: str, cwd: str | None, base: str) -> list[str] | None:
    """Remote branch names this push writes; None when unknown without the network."""
    rest = words_after(part, "push")
    if rest is None:
        return None
    flags = [word for word in rest if word.startswith("-")]
    positional = [word for word in rest if not word.startswith("-")]
    if any(flag in ("--all", "--mirror", "--branches") for flag in flags):
        return [base]  # every branch, so the base too
    current = (run(cwd, "git", "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    if positional[1:]:
        names = []
        for ref in positional[1:]:
            if ref in (":", "+:"):
                return None  # matching branches
            destination = ref.lstrip("+").split(":")[-1].removeprefix("refs/heads/")
            names.append(current if destination in ("HEAD", "@") else destination)
        return names
    if current in ("", "HEAD"):
        return []  # detached without a refspec: Git refuses
    remote = positional[0] if positional else (git_config(cwd, f"branch.{current}.pushRemote")
                                               or git_config(cwd, "remote.pushDefault")
                                               or git_config(cwd, f"branch.{current}.remote") or "origin")
    if run(cwd, "git", "config", "--get-all", f"remote.{remote}.push"):
        return None  # configured push refspecs: not resolved here
    mode = git_config(cwd, "push.default") or "simple"
    upstream = (git_config(cwd, f"branch.{current}.merge") or "").removeprefix("refs/heads/") or None
    upstream_remote = git_config(cwd, f"branch.{current}.remote")
    if mode == "nothing":
        return []
    if mode == "current":
        return [current]
    if mode in ("upstream", "tracking"):
        return [upstream] if upstream else []
    if mode == "simple":
        return [upstream] if upstream and upstream_remote == remote else [current]
    return None  # matching


def pr_base(part: str, cwd: str | None) -> tuple[str, str] | None:
    """(base branch, owner/name) of the PR that `gh pr merge` names, or None. The
    repository comes from `-R`/`--repo` anywhere in the command, else `GH_REPO`."""
    assigned, part = env_prefix(part)
    try:
        words = shlex.split(part)
    except ValueError:
        return None
    after = words.index("merge") + 1 if "merge" in words else len(words)
    selector, repository, skip = [], [], False
    for index, word in enumerate(words):
        if skip:
            skip = False
            continue
        if word in ("-R", "--repo") and index + 1 < len(words):
            repository, skip = [word, words[index + 1]], True
        elif word.startswith("--repo="):
            repository = [word]
        elif word in ("-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email",
                      "--match-head-commit"):
            skip = True
        elif index >= after and not word.startswith("-") and not selector:
            selector = [word]
    if not repository and assigned.get("GH_REPO"):
        repository = ["-R", assigned["GH_REPO"]]
    raw = run(cwd, "gh", "pr", "view", *selector, *repository, "--json", "baseRefName,url", timeout=8)
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return None
    match = re.match(r"https?://[^/]+/([^/]+/[^/]+)/pull/\d+", (data or {}).get("url", ""))
    if not data or not data.get("baseRefName") or not match:
        return None
    return data["baseRefName"], match.group(1).lower()
