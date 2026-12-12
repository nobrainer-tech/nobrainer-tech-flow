"""What the PR-review and issue-review routines install, per tool. Used by flow_routines.py.

Every artifact carries the marker `flow-routine: <kind>` (and, in a crontab, the project),
which is how Flow finds an existing routine and keeps one per repository and kind.
Nothing here holds a secret: a workflow names the secret it reads, the user sets it.
"""

from __future__ import annotations

import shlex
from pathlib import Path

KINDS = ("pr-review", "issue-review")
TARGETS = ("github", "claude-code", "codex", "cron")
AGENTS = ("none", "claude-code", "codex")
MARKER = "flow-routine:"
# Daily safety net at an odd minute; events do the real work where the target has them.
DAILY = {"pr-review": "17 6 * * *", "issue-review": "47 6 * * *"}
PACK_DAILY = "37 7 * * *"  # a role pack's routine, installed commented out
SECRETS = {"claude-code": "ANTHROPIC_API_KEY", "codex": "OPENAI_API_KEY"}
PACKAGES = {"claude-code": "@anthropic-ai/claude-code", "codex": "@openai/codex"}
EVENTS = {
    "pr-review": ("  pull_request:\n    types: [opened, synchronize, reopened, ready_for_review]\n"
                  "  pull_request_review:\n    types: [submitted]\n"),
    "issue-review": "  issues:\n    types: [opened, edited, reopened, labeled]\n",
}
ITEM = {"pr-review": ("--pr", "github.event.pull_request.number"),
        "issue-review": ("--issue", "github.event.issue.number")}


def workflow_path(repo: Path, kind: str) -> Path:
    return repo / ".github" / "workflows" / f"flow-{kind}.yml"


def workflow(kind: str, version: str, agent: str, comments: bool = False) -> str:
    """A GitHub Actions workflow: event-triggered, a daily fallback, Flow pinned to VERSION.
    COMMENTS is set only when the `issues` consent was recorded at install; without it the
    workflow reads and reports, and asks GitHub for no write permission on issues or PRs."""
    flag, expression = ITEM[kind]
    write = "write" if agent != "none" else "read"
    talk = "write" if comments else "read"
    lines = [
        f"# {MARKER} {kind} (NoBrainer.Tech Flow {version}; written by flow_routines.py apply)",
        "# Edit freely; delete this file to remove the routine. It stores no secret.",
        f"name: Flow {kind.replace('-', ' ')}",
        "on:",
        EVENTS[kind].rstrip("\n"),
        "  schedule:",
        f"    - cron: \"{DAILY[kind]}\"",
        "  workflow_dispatch:",
        "permissions:",
        f"  contents: {write}",
        f"  pull-requests: {talk}",
        f"  issues: {talk}",
        "concurrency:",
        f"  group: flow-{kind}-${{{{ github.repository }}}}",  # event and daily runs: one at a time
        "  cancel-in-progress: false",
        "jobs:",
        "  review:",
        "    runs-on: ubuntu-latest",
        "    timeout-minutes: 45",
        "    env:",
        "      GH_TOKEN: ${{ github.token }}",
        f"      ITEM: ${{{{ {expression} }}}}",
        "      FLOW_READ_ONLY: ${{ github.event.pull_request.head.repo.full_name != '' && "
        "github.event.pull_request.head.repo.full_name != github.repository }}  # a fork's event: no writes",
    ]
    if agent != "none":
        secret = SECRETS[agent]
        lines.append(f"      {secret}: ${{{{ secrets.{secret} }}}}  # set it in the repository's Actions secrets")
    lines += [
        "    steps:",
        "      - uses: actions/checkout@v4",
        "        with:",
        "          fetch-depth: 0",
        "      - name: Fetch Flow",
        f"        run: git clone --depth 1 --branch v{version} "
        "https://github.com/nobrainer-tech/nobrainer-tech-flow \"$RUNNER_TEMP/flow\"",
    ]
    command = (f"python3 \"$RUNNER_TEMP/flow/skills/nobrainer-tech-flow/scripts/routine_run.py\" {kind} "
               + ("--comment --comment-consent-at-install " if comments else "") + f"${{ITEM:+{flag} \"$ITEM\"}}")
    if agent != "none":
        lines += [
            f"      - name: Install {agent}",
            f"        if: env.{SECRETS[agent]} != ''",
            f"        run: npm install -g {PACKAGES[agent]}",
        ]
        command += f" ${{{SECRETS[agent]}:+--agent {agent}}}"
    lines += [f"      - name: Run the {kind} routine", "        run: |", f"          {command}", ""]
    return "\n".join(lines)


def cron_line(kind: str, project: str, repo: Path, agent: str, runner: Path, log: Path,
              packs: Path | None = None) -> str:
    """One crontab line, tagged with the project and kind so a second install finds it.
    PACKS, for a role pack's routine, is the folder that holds the pack, so the run finds it."""
    command = ["cd", str(repo), "&&", *(["env", f"NOBRAINER_FLOW_PACK_PATH={packs}"] if packs else []),
               "python3", str(runner), kind]
    if agent != "none":
        command += ["--agent", agent]
    quoted = " ".join(part if part == "&&" else shlex.quote(part) for part in command)
    line = f"{DAILY.get(kind, PACK_DAILY)} {quoted} >> {shlex.quote(str(log))} 2>&1 # {MARKER} {kind} {project}"
    return line if kind in DAILY else "# " + line  # a pack routine starts disabled: remove the leading # to run it


def describe(target: str, agent: str, comments: bool = False) -> list[str]:
    """Plain notes the plan prints for TARGET."""
    if target == "github":
        notes = ["triggered by events, with a daily run as the fallback; commit the file through a PR"]
        if not comments:
            notes.append("no comments: record the `issues` consent, then apply again to let it comment")
        if agent != "none":
            notes.append(f"SECRET_NEEDED: {SECRETS[agent]} in the repository's Actions secrets "
                         "(Flow never stores it); without it only the deterministic checks run")
        return notes
    notes = ["daily from this machine's crontab; the machine must be on"]
    if target in ("claude-code", "codex"):
        notes.append(f"runs {target} headless with the caps in routine_run.py and your existing login; "
                     "the app's own scheduler (scheduled tasks, automations) can run the same prompt instead")
    return notes
