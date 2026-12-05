"""What a shell command acts on, for the gates in flow_gates.py: no network, no writes.

- `segments`: the simple commands of a command line, split on unquoted `;`, `&`, `|`
  and newlines; a quoted example, a comment or a quoted here-document is text, not a
  command. Command substitutions (`$(...)`, backticks) outside single quotes run, so
  they count as commands too. Malformed text is also split plainly (fail closed).
- `commit_scope`: what a `git commit` takes besides the index: `-a` takes every
  tracked change, pathspecs (with or without `-i`/`-o`) take those paths.
- `push_branches`: the remote branches a `git push` writes, resolved the way Git does
  from the refspecs, `remote.<name>.push`, `push.default` and the upstream; None when
  it cannot be told locally.
- `pr_view`, `pr_base`: the pull request `gh pr merge` names (its actual base branch,
  repository and any other fields), read with `gh pr view`; None when GitHub cannot be asked.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from urllib.parse import urlsplit

COMMIT_VALUE_FLAGS = {"-m", "-F", "-c", "-C", "-t", "--message", "--file", "--author", "--date", "--template",
                      "--reuse-message", "--reedit-message", "--fixup", "--squash", "--cleanup", "--trailer",
                      "--pathspec-from-file"}


def run(cwd: str | None, *args: str, timeout: float = 5) -> str | None:
    try:
        done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


# Shell forms the scanner does not model exactly: ANSI-C and locale quotes, parameter and
# arithmetic expansions (quotes inside start a new context), any here-document (delimiters
# take many forms), `case` patterns and backslash escapes. For these the gates also split the
# command plainly on every separator, so a misread can only ask for more consent.
UNMODELLED = re.compile(r"\$['\"{]|\$\(\(|<<|\bcase\b|\\")
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def _here_documents(text: str, index: int, pending: list) -> tuple[int, list[str], bool]:
    """Skip the bodies of PENDING here-documents from INDEX; an unquoted delimiter lets
    `$(...)` and backticks in the body run. (index after, their commands, closed)."""
    found = []
    for delimiter, tabs, quoted in pending:
        body = []
        while True:
            if index >= len(text):
                return len(text), found + ([] if quoted else _substitutions("\n".join(body))), False
            end = text.find("\n", index)
            end = len(text) if end < 0 else end
            line = text[index:end]
            index = end + 1
            if (line.lstrip("\t") if tabs else line) == delimiter:
                break
            body.append(line)
        if not quoted:  # the whole body at once: a substitution may span lines
            found += _substitutions("\n".join(body))
    return index, found, True


def _substitutions(text: str) -> list[str]:
    found, index = [], 0
    while index < len(text):
        if text.startswith("$(", index):
            parts, inner, index, _ = _scan(text, index + 2, True)
            found += [part.strip() for part in parts if part.strip()] + inner
        elif text[index] == "`" and text.find("`", index + 1) > 0:
            close = text.find("`", index + 1)
            found += segments(text[index + 1:close])
            index = close + 1
        else:
            index += 1
    return found


def _scan(text: str, index: int, nested: bool) -> tuple[list[str], list[str], int, bool]:
    """Split TEXT from INDEX the way the shell reads it: quotes, comments, here-documents,
    `$(...)` and backticks (outside single quotes). NESTED stops at the closing `)`.
    Returns (simple commands, commands inside substitutions, index after, well formed)."""
    parts, current, inner, quote, depth, pending = [], [], [], None, 0, []
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'" and index + 1 < len(text):
            current.append(text[index:index + 2])
            index += 2
            continue
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "$" and text[index + 1:index + 2] == "(":
            sub, sub_inner, end, ok = _scan(text, index + 2, True)
            inner += [part.strip() for part in sub if part.strip()] + sub_inner
            if not ok:
                return parts + ["".join(current)], inner, len(text), False
            current.append(text[index:end])
            index = end
            continue
        elif char == "`":
            close = text.find("`", index + 1)
            if close < 0:
                return parts + ["".join(current)], inner, len(text), False
            inner += segments(text[index + 1:close])
            current.append(text[index:close + 1])
            index = close + 1
            continue
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and (not current or current[-1] in (" ", "\t")):  # not after an escaped space
            newline = text.find("\n", index)
            index = len(text) if newline < 0 else newline  # a comment runs nothing
            continue
        elif char == "<" and text.startswith("<<", index) and not text.startswith("<<<", index) \
                and HEREDOC.match(text, index):
            match = HEREDOC.match(text, index)
            pending.append((match.group(3), match.group(1) == "-", bool(match.group(2))))
            current.append(match.group(0))
            index = match.end()
            continue
        elif nested and char == "(":
            depth += 1
        elif nested and char == ")":
            if depth == 0:
                return parts + ["".join(current)], inner, index + 1, True
            depth -= 1
        elif char in ";&|\n":
            parts.append("".join(current))
            current = []
            index += 1
            if char == "\n" and pending:
                index, found, ok = _here_documents(text, index, pending)
                inner += found
                pending = []
                if not ok:
                    return parts, inner, len(text), False
            continue
        current.append(char)
        index += 1
    parts.append("".join(current))
    return parts, inner, index, quote is None and not nested and not pending


def segments(command: str) -> list[str]:
    """Simple commands, split on unquoted `;`, `&`, `|` and newlines, the way the shell
    reads them (`_scan`). When the text is not well formed (an open quote, substitution
    or here-document) or uses a form the scanner does not model (`UNMODELLED`), a plain
    split on every separator is added: the gates fail closed."""
    text = command.replace("\\\n", " ")
    parts, inner, _, ok = _scan(text, 0, False)
    found = [part.strip() for part in parts if part.strip()] + inner
    if not ok or UNMODELLED.search(text):  # forms this scanner does not model: fail closed
        found += [part.strip() for part in re.split(r"[;&|\n]", text) if part.strip()]
    return found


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
                if flag in "Su":  # -S[<keyid>], -u[<mode>]: the rest is a value, never more flags
                    break
                if flag in "mFCct":  # takes a value: the rest of the bundle, else the next word
                    skip = position == len(word) - 1
                    break
        elif not word.startswith("-"):
            paths.append(word)
    return every, paths


def git_config(cwd: str | None, key: str, options: tuple[str, ...] = ()) -> str | None:
    value = run(cwd, "git", *options, "config", "--get", key)
    return value.strip() if value and value.strip() else None


def push_branches(part: str, cwd: str | None, base: str) -> list[str] | None:
    """Remote branch names this push writes; None when unknown without the network. The
    command's own Git options (`-c key=value`, `-C dir`, ...) apply to every lookup."""
    try:
        words = shlex.split(env_prefix(part)[1])
    except ValueError:
        return None
    if words[:1] != ["git"] or "push" not in words:
        return None
    options = tuple(words[1:words.index("push")])
    rest = words[words.index("push") + 1:]
    flags = [word for word in rest if word.startswith("-")]
    positional = [word for word in rest if not word.startswith("-")]
    if any(flag in ("--all", "--mirror", "--branches") for flag in flags):
        return [base]  # every branch, so the base too
    current = (run(cwd, "git", *options, "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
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
    remote = positional[0] if positional else (git_config(cwd, f"branch.{current}.pushRemote", options)
                                               or git_config(cwd, "remote.pushDefault", options)
                                               or git_config(cwd, f"branch.{current}.remote", options) or "origin")
    if run(cwd, "git", *options, "config", "--get-all", f"remote.{remote}.push"):
        return None  # configured push refspecs: not resolved here
    mode = git_config(cwd, "push.default", options) or "simple"
    upstream = (git_config(cwd, f"branch.{current}.merge", options) or "").removeprefix("refs/heads/") or None
    upstream_remote = git_config(cwd, f"branch.{current}.remote", options)
    if mode == "nothing":
        return []
    if mode == "current":
        return [current]
    if mode in ("upstream", "tracking"):
        auto = (run(cwd, "git", *options, "config", "--type=bool", "--get", "push.autoSetupRemote") or "").strip()
        return [upstream] if upstream else [current] if auto == "true" else []  # autoSetupRemote: -u
    if mode == "simple":
        return [upstream] if upstream and upstream_remote == remote else [current]
    return None  # matching


def github_target(value: str, host: str = "github.com") -> str | None:
    """Canonical consent target, including the host for GitHub Enterprise."""
    host = host.strip().lower()
    value = value.strip().rstrip("/").removesuffix(".git").lower()
    if "://" in value:
        try:
            parsed = urlsplit(value)
            host, value = parsed.hostname or "", parsed.path.lstrip("/")
        except ValueError:
            return None
    parts = value.split("/")
    if len(parts) == 3:
        host, *parts = parts
    if len(parts) != 2 or not all(re.fullmatch(r"[a-z0-9._-]+", part) for part in (host, *parts)):
        return None
    return "/".join(parts if host == "github.com" else [host, *parts])


def pr_view(part: str, cwd: str | None, fields: str = "baseRefName,url") -> dict | None:
    """FIELDS of the PR that `gh pr merge` names, plus `target` (owner/name), or None. The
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
    if not repository:
        env_repo = assigned.get("GH_REPO", os.environ.get("GH_REPO"))
        if env_repo:
            repository = ["-R", env_repo]
        elif "GH_HOST" in assigned or "GH_REPO" in assigned:
            return None
    if repository and assigned.get("GH_HOST"):
        value = repository[-1].removeprefix("--repo=")
        if value.count("/") == 1:
            repository = ["-R", f"{assigned['GH_HOST']}/{value}"]
    raw = run(cwd, "gh", "pr", "view", *selector, *repository, "--json", fields, timeout=8)
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    match = re.fullmatch(r"(https?://[^/]+/[^/]+/[^/]+)/pull/\d+", data.get("url", ""))
    target = github_target(match.group(1)) if match else None
    if not data.get("baseRefName") or not target:
        return None
    return {**data, "target": target}


def pr_base(part: str, cwd: str | None) -> tuple[str, str] | None:
    """(base branch, owner/name) of the PR that `gh pr merge` names, or None."""
    data = pr_view(part, cwd)
    return (data["baseRefName"], data["target"]) if data else None
