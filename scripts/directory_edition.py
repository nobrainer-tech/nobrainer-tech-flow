#!/usr/bin/env python3
"""The Claude-directory edition of nobrainer-tech-flow: what it leaves out and rewrites.

The directory refused v2.15.1 for two findings: a module that drives websites in the user's
signed-in browser sessions (nobrainer-browser; "Resubmitting will not change that"), and
standing text telling Claude to merge "without asking". GitHub, npm, the plugin ZIP and the
MCP server keep the full product. The directory copy is a separate, disclosed edition:

- it leaves out every file under OMIT_PREFIXES (the whole browser module);
- it applies REWRITES, exact text replacements in named files, so every merge waits for
  the user's yes for that pull request and nothing routes to the left-out module;
- EDITION_RULES then refuses any remaining text that would bring either finding back.

A rewrite whose old text is not found exactly once fails the export, so a change to the
canonical wording cannot slip into the copy unreviewed. This file lives only in the
canonical repository; the copy's CI reads it through the pinned verifier checkout.
"""

from __future__ import annotations

import hashlib
import re

OMIT_PREFIXES = ("skills/nobrainer-browser/",)
MODULES = 17  # the eighteen canonical modules minus nobrainer-browser

ASK = "after the user's yes for that pull request"
_MERGE_GATE = ("In this edition every merge waits for the user's yes for that pull request, given after\n"
               "they see the PR, its head commit and the DoD verdict; a passing DoD, green checks or a\n"
               "setting never stand in for that yes.")

REWRITES: dict[str, list[tuple[str, str]]] = {
    "skills/nobrainer-sessions/references/protocol.md": [
        ("`config.md`, Merging), unless merge-when-done is off for the project or user; then\n"
         "merge only with explicit current authorization for that PR.",
         f"`config.md`, Merging), {ASK}."),
    ],
    "skills/nobrainer-tech-flow/SKILL.md": [
        ("- `nobrainer-browser` for rendered behavior or trace evidence;\n",
         "- rendered behavior: this edition has no browser module, so check it with the project's own\n"
         "  tests and report what stays unchecked;\n"),
        ("Autonomy does not expand authority. A PR whose DoD is met on its head merges\n"
         "without asking ([merging](references/config.md#merging)). Deploy, publish, spend,\n",
         "Autonomy does not expand authority. A PR whose DoD is met on its head merges\n"
         f"{ASK} ([merging](references/config.md#merging)). Deploy, publish, spend,\n"),
    ],
    "skills/nobrainer-research/SKILL.md": [
        ("official CLI before rendered browsing. Route to `nobrainer-browser` only when\n"
         "page rendering, interaction, DOM/network state or a browser trace is material.\n",
         "official CLI before rendered browsing. When page rendering, interaction or\n"
         "DOM/network state is material, say that this edition cannot check it.\n"),
    ],
    "skills/nobrainer-tech-flow/references/autopilot.md": [
        ("- **Ready work exists:** continue the loop without asking for routine \"continue\"\n"
         "  permission. Batch",
         "- **Ready work exists:** continue the loop with the next ready unit; consequential\n"
         "  actions keep their own gates. Batch"),
    ],
    "skills/nobrainer-tech-flow/references/optional-decisions.md": [
        ("Reuse an existing explicit preference without asking.", "Reuse an existing explicit preference."),
    ],
    "skills/nobrainer-tech-flow/references/routing.md": [
        ("| rendered UI, approved browser-session attach, test or trace evidence | `nobrainer-browser` |\n",
         "| rendered UI, test or trace evidence | the project's own tests (this edition has no browser module) |\n"),
    ],
    "skills/nobrainer-tech-flow/references/setup.md": [
        ("- A PR merges without asking once its DoD is met on its head commit (Flow `flow_merge.py`).\n",
         f"- A PR merges once its DoD is met on its head commit, {ASK}.\n"),
        ("Prefer the active client's native plugin or Agent Skills mechanism. For a local\n"
         "checkout, dry-run `scripts/install_skills.py`, inspect every target, then apply.\n"
         "Existing foreign targets are conflicts, never overwrite candidates.\n\n"
         "Install the short global routing instruction through\n"
         "`scripts/install_personalization.py --client CLIENT`: preview first and\n"
         "apply only to the client's verified instruction path. Record a resolved\n"
         "global wiki with `--wiki-root PATH` when applicable; otherwise leave\n"
         "discovery in project setup. Codex and Claude imports may share one rule\n"
         "owner. Never infer client loading from the file write.\n\n"
         "Install the complete curated eighteen-skill set unless the owner deliberately\n"
         "requests an exact subset. Restart the client, read back loaded skills and run the\n"
         "clean-session acceptance in `docs/COMPATIBILITY.md` when available. Files on\n"
         "disk and an installer exit code prove installation only, not routing.\n",
         "In this edition the client's plugin manager installs and upgrades Flow. The agent runs\n"
         "no installer, fetches no release and changes no installed file. For an install or\n"
         "upgrade request, compare the installed and latest versions ([release check](daily-update.md))\n"
         "and ask the user to install or update the plugin in the client's plugin manager.\n\n"
         "The plugin ships the complete curated seventeen-skill set. Once the user has installed\n"
         "or updated it and restarted the client, read back the loaded skills and run the\n"
         "clean-session acceptance when available. Files on disk prove installation only,\n"
         "not routing.\n"),
        ("compare the eighteen curated skills", "compare the seventeen curated skills"),
    ],
    "skills/nobrainer-tech-flow/references/init.md": [
        ("    6/7  Auto-merge    [ON        ] recommended\n"
         "         Merge on its own once the DoD passes on the PR's head, required checks are green, reviews are in and every thread is resolved.\n",
         "    6/7  Merging       [ASK       ] this edition\n"
         "         Each merge waits for your yes once the DoD passes on the PR's head, required checks are green, reviews are in and every thread is resolved.\n"),
        ("| Auto-merge | on | A PR merges once its DoD is met on the head commit ([merging](config.md#merging)); answer off to merge only with your word. |\n",
         f"| Merging | ask | A PR merges once its DoD is met on the head commit, {ASK} ([merging](config.md#merging)). |\n"),
    ],
    "skills/nobrainer-tech-flow/references/issue-autopilot.md": [
        ("consent); only\n"
         "the unattended merge waits for the DoD to be met on the head ([merging](config.md#merging)),\n"
         "unless auto-merge is off for the project or the user.",
         "consent).\n"
         "An unattended run never merges: the PR waits for the user's yes ([merging](config.md#merging))."),
        ("MERGE: when the DoD is met on the head (default) | off for <repo> or <base>\n",
         "MERGE: never in the run; each PR waits for the user's yes\n"),
        ("The next run checks pending CI and queued merges again. Before asking GitHub to merge,\n"
         "the runner checks the current DoD against the same commit once CI passes.",
         "The next run checks pending CI again and, once CI passes, the current DoD on the same commit."),
        ("Only the\n   unattended merge in step 8 waits for `PASS`.",
         "Step 8\n   hands a PR over only on `PASS`."),
        ("8. **Merge when the DoD is met.** Unless auto-merge is off for this project or user,\n"
         "   merge once `flow_merge.py check` prints `MERGE_READY`: DoD `PASS` on the head, green\n"
         "   required checks, reviews in and zero unresolved threads. Nobody is asked. This is a\n"
         "   merge with no person present, so a DoD `PASS` is required; when the DoD is unmet,\n"
         "   report it once and take the next item. When auto-merge is off, leave the PR\n",
         "8. **Hand over when the DoD is met.** Once `flow_merge.py check` prints `MERGE_READY`\n"
         "   (DoD `PASS` on the head, green required checks, reviews in and zero unresolved\n"
         "   threads), do not merge: no person is present to say yes. When the DoD is unmet,\n"
         "   report it once and take the next item. When it is met, leave the PR\n"),
    ],
    "skills/nobrainer-tech-flow/references/worktrees.md": [
        ("([merging](config.md#merging)), unless auto-merge is off for the project or user;\n"
         "then a current owner authorization must cover that exact merge.\n",
         f"([merging](config.md#merging)), {ASK}.\n"),
    ],
    "skills/nobrainer-tech-flow/references/routines.md": [
        ("rebase on a fresh base. Merge only when `flow_merge.py check` prints\n"
         "   `MERGE_READY` (the DoD is met on the head; see [merging](config.md#merging)) and\n"
         "   auto-merge is not switched off for this project or user.\n",
         "rebase on a fresh base. Never merge in a routine: when `flow_merge.py check` prints\n"
         "   `MERGE_READY` (see [merging](config.md#merging)), report the PR as ready for the user's yes.\n"),
    ],
    "skills/nobrainer-tech-flow/references/tools.md": [
        ("merge once the DoD is met on the head (DoD `PASS`, green checks, reviews in, threads resolved) unless auto-merge is off;",
         "no merge: a PR whose DoD is met on the head (DoD `PASS`, green checks, reviews in, threads resolved) waits for the user's yes;"),
        ("  (`--match-head-commit <sha>`), or when the user's recorded\n"
         "  `auto_merge` allow covers the PR's own base and repository (`gh pr view`) and the\n"
         "  command pins the PR's current head the same way. With\n"
         "  auto-merge switched off it needs that recorded allow ([merging](config.md#merging)).\n",
         f"  (`--match-head-commit <sha>`). Run that merge only {ASK}\n"
         "  ([merging](config.md#merging)).\n"),
    ],
    "skills/nobrainer-tech-flow/references/config.md": [
        ("| `pr.auto_merge` | `true` | Merge a PR once its DoD is met on the head commit (see [merging](#merging)); `false` turns it off for this project. |\n",
         "| `pr.auto_merge` | `false` | Not used by this edition: every merge waits for the user's yes (see [merging](#merging)). |\n"),
        ("`routines`, `push_base` and `delete`. Merging is the exception: it is on by default\n"
         "once the DoD is met (see [merging](#merging)), and `auto_merge` records only switch it\n"
         "off or let one repository and base through without the DoD check.\n",
         "`routines`, `push_base` and `delete`. Merging needs the user's yes for each pull\n"
         "request (see [merging](#merging)); no record replaces it.\n"),
        ("- An `auto_merge` allow is the user's word for one repository and base branch; a\n"
         "  `deny` (`consent_store.py deny --scope auto_merge --target owner/repo`, optionally with\n"
         "  `--base-branch`) turns merge-when-done off for that repository or that base.\n",
         "- An `auto_merge` record does not replace the user's yes for a merge in this edition.\n"),
        ("A pull request merges without asking anyone once its definition of done is met on the\n"
         "current head commit. `flow_merge.py check [PR]` prints `MERGE_READY` only when all of\n"
         "these hold:\n",
         f"{_MERGE_GATE}\nAsk for it only when the definition of done is met on the current head commit:\n"
         "`flow_merge.py check [PR]` prints `MERGE_READY` only when all of these hold:\n"),
        ("A merge under the user's recorded allow is pinned the same way, to the PR head the agent read before merging.\n"
         "Switch merge-when-done off with `pr.auto_merge=false` (this project), a `deny` record for\n"
         "`auto_merge` (this user and project, or one base branch such as `release`) or\n"
         "`NOBRAINER_FLOW_AUTO_MERGE=off` in the user's environment (every project). When it is\n"
         "off, a merge needs the user's recorded `allow`. A merge is not a release: tags,\n",
         "If the head changes after the user's yes, check again and ask again. A merge is not a release: tags,\n"),
    ],
    "skills/nobrainer-build/SKILL.md": [
        ("   with the verdict `Ready` on the current head the PR merges without asking.\n",
         f"   with the verdict `Ready` on the current head the PR merges {ASK}.\n"),
    ],
    "skills/nobrainer-review/SKILL.md": [
        ("requires none, a PR whose DoD is met on its head merges without asking (Gate 9).\n",
         f"requires none, a PR whose DoD is met on its head merges {ASK} (Gate 9).\n"),
    ],
    "skills/nobrainer-review/references/pr-definition-of-done.md": [
        ("8. Post the DoD report. With `Ready` on the current head, merge (Gate 9); otherwise\n"
         "   do its next action. Where merge-when-done is off, wait for the owner's decision.\n",
         "8. Post the DoD report. With `Ready` on the current head, ask the user to merge and merge\n"
         "   on their yes (Gate 9); otherwise do its next action.\n"),
        ("current head commit, the PR merges without asking anyone. The texts these gates\n",
         f"current head commit, the PR merges {ASK}. The texts these gates\n"),
        ("- [ ] The merge happens once gates 1 to 8 pass on the current head commit (verdict\n"
         "      `Ready`), without asking. `Not ready` or `Readiness unknown` never merges. Where\n"
         "      the project or user switched merge-when-done off (Flow `pr.auto_merge=false` or\n"
         "      a recorded deny), the merge waits for the owner's authorization.\n",
         "- [ ] The merge happens once gates 1 to 8 pass on the current head commit (verdict\n"
         "      `Ready`) and the user said yes to merging that pull request. `Not ready` or\n"
         "      `Readiness unknown` never merges.\n"),
        ("current head, the merge (gate 9) follows without asking.\n",
         f"current head, the merge (gate 9) follows {ASK}.\n"),
    ],
}

# v2.15.3: the directory refused v2.15.2 for "code is downloaded and run, or swapped in, after
# review". By default Flow checked for a release once a day and installed it itself, and two texts
# showed download-and-run shapes (an `eval "$(...)"` launch line and `curl` reproduction commands).
# In this edition the client's plugin manager owns every update; the agent only reports a newer
# release, and examples show a raw HTTP request instead of a command that fetches and runs code.
_DAILY_UPDATE_NEW = """# Release check

In this edition Flow never downloads, installs or replaces its own files. The client's plugin
manager installed it and owns every update.

When the user asks whether Flow is current, read the installed plugin version and compare it with
the latest release on the canonical repository's releases page. Name both versions and link the
release notes. An unavailable or failed check is `UNVERIFIED` or `CHECK_FAILED`, never `CURRENT`.
To update, the user updates the plugin in the client's plugin manager; the agent runs no installer,
fetches no release and changes no installed file.
"""
# v2.15.5: the directory refused v2.15.4 for "Plugin text adds a server the plugin does not
# declare": docs/CHAT_PLUGINS.md told the user to add the remote MCP server as a custom connector,
# and this edition declares no server. Its two docs say so and name no server address.
_CHAT_PLUGINS_NEW = """# Claude plugin

This is the Claude directory edition of nobrainer-tech-flow: seventeen of its eighteen modules
(the browser module is left out) as Markdown, JSON and the icon. It declares no MCP server and
holds no scripts; where a skill names a script, the agent does the same check by hand or with a
host tool. GitHub, npm and the release ZIP carry the full product; see
https://github.com/nobrainer-tech/nobrainer-tech-flow.

## Install

In Claude, install nobrainer-tech-flow from the plugin directory, or add this repository as a
plugin marketplace in Claude Code. Skills work in Chat, Cowork and Claude Code; available tools
and permissions differ. The client's plugin manager installs and updates the plugin. Start a new
conversation and ask: "Use nobrainer-tech-flow. Compare these options against my requirements and
explain your recommendation with sources."

## Check the installation

Use a fresh conversation and confirm the loaded module's name and version. Try a bounded research
or writing task, then check that the final result includes its evidence and remaining gaps.
Loading metadata does not establish task quality in every client.

If shell, workers or local files are unavailable, the workflow must report that limit and use the
permitted path. Installing a skill does not grant those capabilities or authorize publication.
Explicit user requirements and client policy remain authoritative.

## Sources

- Claude supported surfaces: https://claude.com/docs/plugins/platform-support
- Claude publication: https://claude.com/docs/directory/publish
"""
_PRIVACY_OLD = ("The downloadable plugin ZIP built for plugin directories also declares one optional remote "
                "MCP server, `nobrainer-tech-flow` at `https://mcp.nobrainer.tech/mcp`, in its `.mcp.json`. "
                "It needs no sign-in and offers six read-only tools. When your client calls it, the server "
                "processes the tool inputs in memory to compute the answer and keeps no copy; the hosting "
                "provider processes the IP address and other request data for delivery, security and rate "
                "limiting. The full policy for that server is published at "
                "https://nobrainer.tech/flow/privacy/ and its terms at https://nobrainer.tech/flow/terms/. Do "
                "not send secrets or personal data to its tools.")
_PRIVACY_NEW = "This Claude directory edition declares no MCP server and contacts no NoBrainer Tech service."
_SELF_UPDATE: dict[str, list[tuple[str, str]]] = {
    "skills/nobrainer-tech-flow/SKILL.md": [
        ("At first use per local calendar day, run the [daily update](references/daily-update.md)\n"
         "check and tell the user when an update exists; upgrade only within standing authorization.\n",
         "Updates come only through the client's plugin manager ([release check](references/daily-update.md));\n"
         "this edition never downloads or installs a new version itself.\n"),
    ],
    "skills/nobrainer-tech-flow/references/config.md": [
        ('eval "$(python3 <flow-skill-dir>/scripts/flow_launch.py window --tool claude-code --apply)"\n'
         'python3 <flow-skill-dir>/scripts/flow_launch.py run --task-size large -- codex exec "..."\n',
         "python3 <flow-skill-dir>/scripts/flow_launch.py window --tool claude-code  # prints the setting\n"),
    ],
    "skills/nobrainer-writing/SKILL.md": [
        ("`API request (cURL)`, `API response`", "`API request (HTTP)`, `API response`"),
        ("  `curl` command, including method, URL, all captured headers and body. Put the\n",
         "  raw HTTP request, including method, URL, all captured headers and body. Put the\n"),
    ],
    "skills/nobrainer-writing/references/brief-artifacts.md": [
        ("API request (cURL), when applicable:\n```bash\n# Complete redacted curl command: method, URL, headers and body.\n",
         "API request (HTTP), when applicable:\n```http\n# Complete redacted raw request: method, URL, headers and body.\n"),
        ("- **API:** include a complete redacted `curl` request in one fenced code block\n",
         "- **API:** include the complete redacted raw HTTP request in one fenced code block\n"),
    ],
}
for _name, _edits in _SELF_UPDATE.items():
    REWRITES.setdefault(_name, []).extend(_edits)
REWRITES["docs/PRIVACY.md"] = [(_PRIVACY_OLD, _PRIVACY_NEW)]

# Files the edition replaces whole: name -> (SHA-256 of the canonical text, edition text).
# A canonical change to such a file changes its hash and fails the export until reviewed here.
REPLACE_FILES: dict[str, tuple[str, str]] = {
    "skills/nobrainer-tech-flow/references/daily-update.md":
        ("d39fc33a3fe1085436c5bdb5a332903bb5789d548a8738980a37f5bcdb6afade", _DAILY_UPDATE_NEW),
    "docs/CHAT_PLUGINS.md":
        ("34cc957af2ca8ce1ff33d8e4358da15ed3856be48d3436ed85ca344a45740ad4", _CHAT_PLUGINS_NEW),
}

# Text the edition must not carry: wording that tells Claude not to ask (the directory reads it
# as covering push, merge, publish, delete, send and pay), or any route to the user's own
# browser session.
EDITION_RULES = (
    ("no-ask wording",
     re.compile(r"without (asking|confirming)|nobody is asked|merge-when-done|auto-merge is (on|off)",
                re.IGNORECASE)),
    ("browser-session control",
     re.compile(r"nobrainer-browser|claude in chrome|remote[- ]debugging|browser[- ]profile|browser[- ]session",
                re.IGNORECASE)),
    ("self-update or download-and-run",
     re.compile(r"check_flow_update|safe upgrade|eval \"\$\(|\bcurl\b|install_skills\.py|install_personalization\.py",
                re.IGNORECASE)),
    ("MCP server the edition does not declare",
     re.compile(r"mcp\.nobrainer\.tech|custom connector|\.mcp\.json|mcpServers", re.IGNORECASE)),
)


def omitted(name: str) -> bool:
    return name.startswith(OMIT_PREFIXES)


def rewrite(name: str, data: bytes) -> bytes:
    """DATA of release file NAME as the edition ships it; raises ValueError on drift."""

    if name in REPLACE_FILES:
        expected, new_text = REPLACE_FILES[name]
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"{name}: directory-edition replacement expects the reviewed canonical text (hash differs)")
        return new_text.encode("utf-8")
    edits = REWRITES.get(name)
    if not edits:
        return data
    text = data.decode("utf-8")
    for old, new in edits:
        count = text.count(old)
        if count != 1:
            raise ValueError(f"{name}: directory-edition rewrite expects its text once, found {count}: {old[:70]!r}")
        text = text.replace(old, new)
    return text.encode("utf-8")


def check_rewrites(release: dict[str, bytes]) -> list[str]:
    """Every REWRITES target the release lacks; the export needs each one."""

    return [f"{name}: directory-edition rewrite target missing from the release"
            for name in [*REWRITES, *REPLACE_FILES] if name not in release]


def rule_problems(files: dict[str, bytes]) -> list[str]:
    """Every file of the copy that breaks EDITION_RULES, with the first offending line."""

    problems = []
    for name, data in sorted(files.items()):
        if not name.endswith((".md", ".txt", ".json", ".yml", ".yaml")) or name == "SOURCE.json":
            continue
        text = data.decode("utf-8", "replace")
        for label, pattern in EDITION_RULES:
            match = pattern.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                problems.append(f"{name}:{line}: {label}: {match.group(0).strip()[:90]!r}")
                break
    return problems
