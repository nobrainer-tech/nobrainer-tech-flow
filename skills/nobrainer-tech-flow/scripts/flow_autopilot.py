#!/usr/bin/env python3
"""Work the issue queue unattended: pick, branch, run the agent headless, push, check the DoD.

`run` is a dry run until `--execute`: it shows the next item, the worktree, the branch
and the exact agent command, and writes nothing. With `--execute`, per item:

1. `flow_queue.py next` picks and claims it; 2. a fresh worktree `.claude/worktrees/
   autopilot-<id>` on `autopilot/<id>` from the fetched `origin/<base>` (or resumed).
3. The host CLI runs headless in it with hard caps: turns and budget where the CLI has
   them, a wall-clock timeout always, the project's launch window (`flow_launch.py`).
   The agent commits; the runner pushes, and only to `autopilot/<id>`.
4. The DoD is checked on the pushed head. A failed round goes back to the agent with
   the verdict; after `--max-rounds` (3) failed rounds the item is `BLOCKED`. A verdict
   only a person can settle (`NEEDS_MANUAL`, `UNTRUSTED`) ends the rounds: `NEEDS_REVIEW`.
5. With `pr.open` `allowed` and the `open_pr` consent, a PR (`Fixes #N`) is opened for
   pushed work whatever the verdict (it informs). An unattended merge needs all of:
   `pr.auto_merge`, the `auto_merge` consent for this repository and base, DoD `PASS`
   on the head and green checks; running checks are awaited `--checks-wait-minutes` and
   then rechecked on the next run (`CHECKS_PENDING`). Otherwise a person merges.
6. When the agent's output has a line `NEEDS_DECISION: <question>`, or a cap is hit,
   one notification is sent (`--notify` command, else stderr) and the next item starts.
   Labels (claim and outcome) need the `issues` consent.

State: `.nobrainer/autopilot/state.json` in the main checkout. Exit 0 when the run
finished, 2 when it could not run, 4 on an empty queue.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import autopilot_github as hub  # noqa: E402
import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_launch  # noqa: E402
import routine_run  # noqa: E402

WAITING = ("NEEDS_DECISION", "READY_TO_MERGE", "NEEDS_REVIEW", "MERGED", "CHECKS_PENDING")
FOR_A_PERSON = ("NEEDS_MANUAL", "UNTRUSTED")  # verdicts another round cannot change
DECISION = re.compile(r"^\s*NEEDS_DECISION:\s*(.+)$", re.M)


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)


def script(name: str, cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / name), "--cwd", str(cwd), *args], capture_output=True,
                          text=True, check=False)


class Runner:
    def __init__(self, repo: Path, args: argparse.Namespace) -> None:
        self.repo, self.args = repo, args
        status, document = flow_config.load(flow_config.config_path(repo))
        self.config = document if status == "V2" else flow_config.DEFAULT
        self.base = args.base or self.config["project"]["base_branch"] or "main"
        self.tracker = self.config["tracker"]["mode"]
        self.project = consent_store.project_identity(repo)
        self.state_path = flow_config.state_dir(repo) / "autopilot" / "state.json"
        self.state = json.loads(self.state_path.read_text(encoding="utf-8")) if self.state_path.exists() else {
            "items": {}, "notifications": []}

    def save(self) -> None:
        self.state["updated"] = now()
        flow_config.write_atomic(self.state_path, json.dumps(self.state, indent=2) + "\n")

    def item(self, item_id: str) -> dict:
        return self.state["items"].setdefault(item_id, {"rounds": 0, "state": "NEW"})

    def notify(self, item_id: str, text: str) -> None:
        """One notification per item and gate; never repeated."""
        key = f"{item_id}:{text[:80]}"
        if key in self.state["notifications"]:
            return
        self.state["notifications"].append(key)
        message = f"Flow autopilot #{item_id}: {text}"[:300]
        if self.args.notify:
            subprocess.run([*shlex.split(self.args.notify), message], capture_output=True, check=False)
        else:
            print(f"NOTIFY: {message}", file=sys.stderr)

    def pick(self, claim: bool) -> dict | None:
        args = ["next"] + ([] if claim else ["--no-claim"])
        if claim and self.tracker == "issues" and self.allowed("issues"):
            args += ["--claim-label", "in-progress"]
        done = script("flow_queue.py", self.repo, *args)
        if done.returncode != 0:
            return None
        return json.loads(done.stdout.strip().splitlines()[-1])

    def worktree(self, item_id: str) -> tuple[Path, str]:
        safe = re.sub(r"[^A-Za-z0-9._-]", "-", item_id)[:60]
        return self.repo / ".claude" / "worktrees" / f"autopilot-{safe}", f"autopilot/{safe}"

    def prepare(self, item_id: str) -> Path:
        path, branch = self.worktree(item_id)
        if path.exists():
            return path  # resume the item's own worktree
        git(self.repo, "fetch", "-q", "origin", self.base)
        made = git(self.repo, "worktree", "add", "-q", "-b", branch, str(path), f"origin/{self.base}")
        if made.returncode != 0:  # the branch exists from an earlier run: reuse it
            made = git(self.repo, "worktree", "add", "-q", str(path), branch)
        if made.returncode != 0:
            raise RuntimeError(f"worktree for {item_id}: {made.stderr.strip()[:200]}")
        return path

    def brief(self, picked: dict, feedback: str) -> str:
        source = f"issue #{picked['next']}" if picked["source"] == "issues" else f"task file {picked['next']}.md"
        _, branch = self.worktree(picked["next"])
        text = (f"Work on {source}: {picked['title']}. Read AGENTS.md first, then the item and its DoD. "
                f"Implement it in this worktree (branch {branch}), run the checks, and commit. Do not push, "
                "do not merge, do not change other branches. If a human decision is needed (money, a secret, "
                "publishing, a message to people, a legal or production call), stop and print one line "
                "'NEEDS_DECISION: <question with your recommendation>'.")
        return text + (f"\nThe previous round did not pass: {feedback}" if feedback else "")

    def command(self, prompt: str) -> tuple[list[str], dict]:
        caps = {"max_turns": self.args.max_turns, "max_budget_usd": self.args.max_budget_usd}
        base = routine_run.headless_command(self.args.tool, prompt, caps)
        window = flow_launch.plan(flow_launch.context_policy(self.repo), self.args.task_size)
        command, env, _ = flow_launch.command(window, base, dict(os.environ))
        return command, env

    def dod(self, path: Path, picked: dict) -> str:
        source = (["--issue", picked["next"]] if picked["source"] == "issues"
                  else ["--file", str(flow_config.state_dir(self.repo) / "tasks" / f"{picked['next']}.md")])
        return hub.dod_verdict(path, source)

    def push(self, path: Path, branch: str) -> bool:
        if git(path, "rev-list", "--count", f"origin/{self.base}..HEAD").stdout.strip() in ("", "0"):
            return False  # nothing new to push
        return git(path, "push", "-q", "origin", f"HEAD:refs/heads/{branch}").returncode == 0

    def allowed(self, scope: str) -> bool:
        repo = self.project.split("github.com/", 1)[-1]
        bound = self.base if scope in consent_store.BRANCH_SCOPES else None
        return consent_store.check(self.project, scope, target=repo, base_branch=bound)[0]

    def mark(self, picked: dict, state: str) -> None:
        """Show the outcome on the item: a label (with the issues consent) or the task file's STATUS."""
        hub.mark(self.repo, flow_config.state_dir(self.repo) / "tasks", picked, state,
                 picked["source"] == "issues" and self.allowed("issues"))

    def open_pr(self, picked: dict, entry: dict) -> None:
        """A PR for pushed work, whatever the verdict (it informs), when the project allows it."""
        if self.config["pr"]["open"] == "allowed" and self.allowed("open_pr") and not entry.get("pr"):
            entry["pr"] = hub.open_pr(self.repo, entry["branch"], self.base, picked["title"],
                                      f"Fixes #{picked['next']}\n\nOpened by Flow autopilot after {entry['rounds']} "
                                      f"round(s); DoD {entry['dod']} on {entry['head'][:12]}. A person decides.")

    def finish(self, picked: dict, entry: dict) -> None:
        """Open the PR; merge unattended only on PASS with consent and green checks."""
        item_id, branch = picked["next"], entry["branch"]
        self.open_pr(picked, entry)
        entry["state"] = "READY_TO_MERGE" if entry["dod"] == "PASS" else "NEEDS_REVIEW"
        if entry["dod"] == "PASS" and self.config["pr"]["auto_merge"] and self.allowed("auto_merge") and entry.get("pr"):
            checks = hub.checks(self.repo, branch, self.args.checks_wait_minutes)
            if checks == "PENDING":
                entry["state"] = "CHECKS_PENDING"  # the next run checks again
                return
            if checks == "PASS" and hub.merge(self.repo, branch, entry["head"]):
                entry["state"] = "MERGED"
                return
        self.mark(picked, entry["state"])
        self.notify(item_id, f"DoD {entry['dod']} on {entry['head'][:12]}; {entry['state'].lower().replace('_', ' ')}: "
                             f"{entry.get('pr') or branch}")

    def work(self, picked: dict) -> None:
        item_id = picked["next"]
        entry = self.item(item_id)
        path = self.prepare(item_id)
        _, branch = self.worktree(item_id)
        entry.update(branch=branch, worktree=str(path), state="WORKING", title=picked["title"],
                     source=picked["source"])
        feedback = entry.get("feedback", "")
        while entry["rounds"] < self.args.max_rounds:
            entry["rounds"] += 1
            self.save()
            command, env = self.command(self.brief(picked, feedback))
            try:
                done = subprocess.run(command, cwd=path, env=env, capture_output=True, text=True,
                                      timeout=self.args.timeout_minutes * 60, check=False)
                output = (done.stdout or "") + (done.stderr or "")
            except subprocess.TimeoutExpired:
                output, feedback = "", f"stopped at the {self.args.timeout_minutes}-minute cap"
                continue
            decision = DECISION.search(output)
            if decision:
                entry.update(state="NEEDS_DECISION", question=decision.group(1).strip()[:300])
                self.mark(picked, "NEEDS_DECISION")
                self.notify(item_id, f"needs a decision: {entry['question']}")
                return
            pushed = self.push(path, branch)
            entry["head"] = git(path, "rev-parse", "HEAD").stdout.strip()
            verdict = self.dod(path, picked) if pushed else "NOTHING_PUSHED"
            entry["dod"] = verdict
            if verdict == "PASS" or verdict in FOR_A_PERSON:
                self.finish(picked, entry)
                return
            feedback = f"DoD {verdict} on {entry['head'][:12]}; check it with flow_dod.py check and fix what is unmet."
            entry["feedback"] = feedback
        entry["state"] = "BLOCKED"
        if entry.get("dod") not in (None, "NOTHING_PUSHED"):
            self.open_pr(picked, entry)
        self.mark(picked, "BLOCKED")
        self.notify(item_id, f"stopped after {entry['rounds']} failed round(s); last: {feedback}")

    def run(self) -> int:
        if not self.args.execute:
            picked = self.pick(claim=False)
            if picked is None:
                print("QUEUE_EMPTY: nothing ready")
                return 4
            path, branch = self.worktree(picked["next"])
            command, _ = self.command(self.brief(picked, ""))
            print(f"DRY_RUN: next {picked['source']} item {picked['next']}: {picked['title']}")
            print(f"  worktree {path} on {branch} from origin/{self.base}")
            print(f"  agent: {' '.join(shlex.quote(part) for part in command[:2])} ... "
                  f"(caps: {self.args.max_turns} turns, ${self.args.max_budget_usd}, {self.args.timeout_minutes} min, "
                  f"{self.args.max_rounds} rounds)")
            print("  nothing was written; add --execute to run")
            return 0
        for item_id, entry in list(self.state["items"].items()):  # checks that were still running
            if entry.get("state") == "CHECKS_PENDING":
                self.finish({"next": item_id, "title": entry.get("title", ""), "source": entry.get("source")}, entry)
                print(f"ITEM {item_id}: {entry['state']} (checks rechecked)")
        handled = 0
        while handled < self.args.max_items:
            picked = self.pick(claim=True)
            if picked is None:
                break
            handled += 1
            if self.item(picked["next"])["state"] in WAITING:  # waits for a person; never redone
                print(f"ITEM {picked['next']}: still {self.item(picked['next'])['state']}")
                continue
            try:
                self.work(picked)
            except (OSError, RuntimeError) as exc:
                self.item(picked["next"]).update(state="ERROR", error=str(exc)[:300])
                self.notify(picked["next"], f"could not run: {exc}")
            self.save()
            entry = self.item(picked["next"])
            print(f"ITEM {picked['next']}: {entry['state']} (rounds {entry['rounds']}, DoD {entry.get('dod', '-')})")
        self.save()
        if not handled:
            print("QUEUE_EMPTY: nothing ready")
            return 4
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    go = sub.add_parser("run", help="dry run by default; --execute works the queue")
    go.add_argument("--execute", action="store_true")
    go.add_argument("--tool", choices=("claude-code", "codex"), default="claude-code")
    go.add_argument("--base", help="base branch (default: project.base_branch, else main)")
    go.add_argument("--max-items", type=int, default=5)
    go.add_argument("--max-rounds", type=int, default=3)
    go.add_argument("--max-turns", type=int, default=60)
    go.add_argument("--max-budget-usd", type=float, default=10.0)
    go.add_argument("--timeout-minutes", type=int, default=60)
    go.add_argument("--task-size", choices=("small", "large"), default="small")
    go.add_argument("--checks-wait-minutes", type=float, default=10.0)
    go.add_argument("--notify", help="command that gets one message argument, e.g. a phone or chat notifier")
    sub.add_parser("status", help="print the recorded state")
    args = parser.parse_args(argv)
    repo = flow_config.main_checkout(args.cwd)
    if args.command == "status":
        path = flow_config.state_dir(repo) / "autopilot" / "state.json"
        print(path.read_text(encoding="utf-8") if path.exists() else "NO_AUTOPILOT_STATE")
        return 0
    try:
        return Runner(repo, args).run()
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"AUTOPILOT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
