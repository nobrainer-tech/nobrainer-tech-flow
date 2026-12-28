#!/usr/bin/env python3
"""Work the issue queue unattended: pick, branch, run the agent headless, push, check the DoD.

`run` is a dry run until `--execute` (it shows the next item and the agent command and
writes nothing). With `--execute`, per item (references/issue-autopilot.md, Runner):

1. `flow_queue.py next` picks and claims it; a fresh worktree `.claude/worktrees/
   autopilot-<id>` on `<prefix><id>` (`autopilot.branch_prefix`, default `autopilot/`)
   from the fetched `origin/<base>` (or resumed).
2. The host CLI runs headless there under caps (turns and budget where the CLI has
   them, a time cap that stops its whole process group, the launch window). The agent
   commits; the runner pushes, and only to `<prefix><id>`, never to the base branch.
3. The DoD is checked on the pushed head; failed rounds go back to the agent, and after
   `--max-rounds` the item is `BLOCKED` (later runs skip it). `NEEDS_MANUAL`/`UNTRUSTED` go to a person.
4. Pushed work gets a PR whatever the verdict (`pr.open` allowed, `open_pr` consent;
   `Fixes #N` only for issues). By default the runner merges when the DoD is met on the
   head: DoD `PASS`, green checks, reviews in and threads resolved (flow_merge.py), unless
   auto-merge is off for the project or the user (consent_store.merge_policy); running
   checks and merge queues are checked again on the next run.
5. `NEEDS_DECISION: <question>` or a cap: one notification, next item (labels: `issues` consent).

One area at a time: the queue also returns up to `--bundle` more ready items of the lead
item's area; they share its worktree, branch and PR (autopilot_bundle.py).

State: `.nobrainer/autopilot/state.json` in the main checkout. Exit 0 when the run
finished, 2 when it could not run, 4 on an empty queue.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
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
import autopilot_bundle as bundle  # noqa: E402
import autopilot_github as hub  # noqa: E402
import consent_store  # noqa: E402
import flow_config  # noqa: E402
import flow_launch  # noqa: E402
import flow_merge  # noqa: E402
import flow_queue  # noqa: E402
import flow_targets  # noqa: E402
from flow_lock import held  # noqa: E402
import routine_run  # noqa: E402
from autopilot_github import git  # noqa: E402

# Every run settles these first. AWAITING_REVIEW: the DoD passed and only GitHub still
# waits (a review, a thread, the merge state), so no agent runs again.
# CHECKS_FAILED: red checks are read again (a re-run or a fix can turn them green).
# NEEDS_SYNC: the base moved and git could not merge it: the agent resolves the conflict.
RECHECK = ("CHECKS_PENDING", "MERGE_QUEUED", "PR_FAILED", "AWAITING_REVIEW", "CHECKS_FAILED", "NEEDS_SYNC")
WAITING = ("NEEDS_DECISION", "AGENT_OPENED", "READY_TO_MERGE", "NEEDS_REVIEW", "MERGED", *RECHECK)
FOR_A_PERSON = ("NEEDS_MANUAL", "UNTRUSTED")  # verdicts another round cannot change
DECISION = re.compile(r"^\s*NEEDS_DECISION:\s*(.+)$", re.M)


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def script(name: str, cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / name), "--cwd", str(cwd), *args], capture_output=True, text=True)


class Runner:
    def __init__(self, repo: Path, args: argparse.Namespace) -> None:
        self.repo, self.args = repo, args
        status, document = flow_config.load(flow_config.config_path(repo))
        self.config = document if status == "V2" else flow_config.DEFAULT
        self.base = args.base or self.config["project"]["base_branch"] or "main"
        self.tracker = self.config["tracker"]["mode"]
        self.project = consent_store.project_identity(repo)
        self.destination = hub.origin_repo(repo)
        self.unbundled: set[str] = set()  # items the agent left out in this run wait for a later one
        self.held: set[str] = set()  # issues held this run; the label keeps them out of later runs
        self.state_path = flow_config.state_dir(repo) / "autopilot" / "state.json"
        self.state = json.loads(self.state_path.read_text(encoding="utf-8")) if self.state_path.exists() else {
            "items": {}, "notifications": []}

    def save(self) -> None:
        self.state["updated"] = now()
        flow_config.write_atomic(self.state_path, json.dumps(self.state, indent=2) + "\n")

    def item(self, item_id: str) -> dict:
        return self.state["items"].setdefault(item_id, {"rounds": 0, "state": "NEW"})

    def notify(self, item_id: str, text: str) -> None:  # one notification per item and gate, never repeated
        key = f"{item_id}:{text[:80]}"
        if key in self.state["notifications"]:
            return
        self.state["notifications"].append(key)
        message = f"Flow autopilot #{item_id}: {text}"[:300]
        if self.args.notify:
            subprocess.run([*shlex.split(self.args.notify), message], capture_output=True, check=False)
        else:
            print(f"NOTIFY: {message}", file=sys.stderr)

    def pick(self, claim: bool, seen: set[str] | None = None) -> dict | None:
        args = ["--cwd", str(self.repo), "next", "--bundle", str(self.args.bundle)] + ([] if claim else ["--no-claim"])
        if claim and self.tracker == "issues" and self.allowed("issues"):
            args += ["--claim-label", "in-progress"]
        output = io.StringIO()
        items = self.state["items"]
        excluded = (seen or set()) | self.unbundled | self.held | {
            item_id for item_id, entry in items.items()
            if entry["state"] in WAITING + ("CLAIM_RELEASE_PENDING", "BUNDLED")
            # a bundled item shares its lead's rounds
            or (entry["state"] == "BLOCKED"
                and items.get(entry.get("lead"), entry).get("rounds", 0) >= self.args.max_rounds)
        }
        with contextlib.redirect_stdout(output):
            code = flow_queue.main(args, before_claim=self.checkpoint_claim, exclude=excluded)
        lines = output.getvalue().splitlines()
        for line in lines:
            if line.startswith("WRITE_DOD_FIRST:"):
                print(line)
        if code == 4:  # the queue's own "nothing ready"
            return None
        if code != 0:
            raise RuntimeError("could not read the queue; see the queue error above")
        return json.loads(lines[-1])

    def hold_opened(self, item_id: str, since: str) -> None:
        """Issues opened while the agent worked came from it, not from a person: they wait
        for a person (label needs-decision, which the queue skips) instead of joining it."""
        for number in hub.issues_opened_since(self.repo, since):
            if number in self.state["items"] or number in self.held:
                continue
            self.held.add(number)
            if self.allowed("issues") and hub.hold_issue(self.repo, number):
                # The label holds it; removing the label queues it, so nothing is kept here.
                self.notify(number, f"opened while item {item_id} was worked on; labelled needs-decision "
                            "(remove the label to queue it)")
                continue
            self.item(number).update(state="AGENT_OPENED", title="", source="issues", by=item_id)
            self.notify(number, f"opened while item {item_id} was worked on; kept out of the queue (without "
                        "the issues consent it cannot be labelled: delete its entry in .nobrainer/autopilot/"
                        "state.json to queue it)")

    def checkpoint_claim(self, picked: dict, shared: bool) -> None:
        entry = self.item(picked["next"])
        entry.pop("lead", None)
        entry.update(state="WORKING", title=picked["title"], source=picked["source"], area=picked.get("area"),
                     pid=os.getpid(), shared_claim=shared, bundle=picked.get("bundle", []),
                     bundle_titles=picked.get("bundle_titles", {}))
        for member in picked.get("bundle", []):
            self.item(member).update(state="BUNDLED", lead=picked["next"], source=picked["source"],
                                     title=picked.get("bundle_titles", {}).get(member, ""), shared_claim=shared)
        self.save()

    def release(self, item_id: str, members: list[str] | None = None) -> bool:
        """Drop the claim on ITEM_ID and on the bundle members it still leads (or only on
        MEMBERS). A member whose release fails waits as CLAIM_RELEASE_PENDING and is retried
        on its own; the result is whether ITEM_ID's own claim (when asked for) was dropped."""
        if members is None:
            entry = self.item(item_id)
            members = [item_id, *(m for m in entry.get("bundle", []) if self.item(m).get("lead") == item_id)]
        ok = True
        for member in members:
            shared = self.item(member).get("shared_claim", self.tracker == "issues" and self.allowed("issues"))
            labels = ["--claim-label", "in-progress"] if shared else []
            result = script("flow_queue.py", self.repo, "release", member, *labels)
            failed = bool(result.returncode or "CLAIM_LABEL_KEPT:" in result.stderr)
            if failed:
                self.notify(member, result.stderr.strip()[:250] or "could not release the claim")
            if member == item_id:
                ok = not failed
                continue
            entry = self.item(member)
            entry.pop("lead", None)
            entry.update(state="CLAIM_RELEASE_PENDING" if failed else "RELEASED", bundle=[])
        return ok

    def worktree(self, item_id: str) -> tuple[Path, str]:
        safe = re.sub(r"[^A-Za-z0-9._-]", "-", item_id)[:60]
        if safe != item_id:  # changed by the cleanup: a suffix keeps distinct keys apart
            safe = f"{safe[:51]}-{hashlib.sha256(item_id.encode()).hexdigest()[:8]}"
        prefix = self.config["autopilot"]["branch_prefix"]  # the worktree name never changes
        return self.repo / ".claude" / "worktrees" / f"autopilot-{safe}", f"{prefix}{safe}"

    def brief(self, picked: dict, feedback: str) -> str:
        source = (f"issue #{picked['next']}" if picked["source"] == "issues"
                  else f"task file {picked['next']}.md at {self.task_file(picked['next'])}")
        _, branch = self.worktree(picked["next"])
        text = (f"Work on {source}: {picked['title']}. Read AGENTS.md first, then the item and its DoD. "
                f"Implement it in this worktree (branch {branch}), run the checks, and commit. Do not push, "
                "do not merge, do not change other branches. If a human decision is needed (money, a secret, "
                "publishing, a message to people, a legal or production call), stop and print one line "
                "'NEEDS_DECISION: <question with your recommendation>'. Do the same before any edit when the item "
                "names a commit it depends on and neither 'git merge-base --is-ancestor <commit> HEAD' nor the "
                "files show that change in this worktree. Do not open issues or pull requests: "
                "the queue holds only what a person put there; name follow-up work in one line "
                "'FOLLOW_UP: <what and why>' instead.") + bundle.brief(picked)
        return text + (f"\nThe previous round did not pass: {feedback}" if feedback else "")

    def command(self, prompt: str) -> tuple[list[str], dict]:
        caps = {"max_turns": self.args.max_turns, "max_budget_usd": self.args.max_budget_usd}
        base = routine_run.headless_command(self.args.tool, prompt, caps)
        window = flow_launch.plan(flow_launch.context_policy(self.repo), self.args.task_size)
        command, env, _ = flow_launch.command(window, base, dict(os.environ))
        return command, env

    def task_file(self, item_id: str) -> Path:  # in the main checkout, not in the agent's worktree
        return flow_config.state_dir(self.repo).resolve() / "tasks" / f"{item_id}.md"

    def dod(self, path: Path, picked: dict) -> str:
        """PASS only when every item of the bundle passes on this head."""
        return bundle.verdict([hub.dod_verdict(path, ["--issue", item] if picked["source"] == "issues"
                                               else ["--file", str(self.task_file(item))])
                               for item in bundle.members(picked)], FOR_A_PERSON)

    def allowed(self, scope: str, base: str | None = None) -> bool:
        target = flow_targets.github_target(self.destination) if self.destination else None
        bound = (base or self.base) if scope in consent_store.BRANCH_SCOPES else None
        return consent_store.check(self.project, scope, target=target, base_branch=bound)[0]

    def merge_on(self, base: str | None) -> bool:
        """Whether merge-when-done applies to the PR's own base (not --base)."""
        target = flow_targets.github_target(self.destination) if self.destination else None
        policy, _ = consent_store.merge_policy(self.project, target, base or self.base, self.config["pr"]["auto_merge"])
        return policy != "OFF"

    def mark(self, picked: dict, state: str, items: list[str] | None = None) -> None:
        """A label (issues consent) or the task file STATUS, for ITEMS (default: the whole bundle)."""
        labels_ok = picked["source"] == "issues" and self.allowed("issues")
        for item in bundle.members(picked) if items is None else items:
            hub.mark(self.repo, flow_config.state_dir(self.repo) / "tasks", {**picked, "next": item}, state, labels_ok)
            if item != picked["next"]:  # the lead's entry owns the work; members follow its state
                self.item(item).update(state=state, lead=picked["next"])

    def open_pr(self, picked: dict, entry: dict) -> None:
        """A PR for pushed work, whatever the verdict (it informs), when the project allows it."""
        if self.config["pr"]["open"] == "allowed" and self.allowed("open_pr") and not entry.get("pr"):
            entry["pr"] = hub.open_pr(self.repo, entry["branch"], self.base, bundle.title(picked),
                                      f"{bundle.links(picked)}\n\nOpened by Flow autopilot after {entry['rounds']} "
                                      f"round(s); DoD {entry['dod']} on {entry['head'][:12]}. A person decides.",
                                      entry["head"])
            self.save()

    def unlinked(self, picked: dict, facts: dict) -> list[str]:
        """Items of the bundle the PR no longer closes or names: GitHub would leave them open."""
        covered = flow_merge.covered_keys(facts)
        return [item for item, key in bundle.keys(picked).items() if key not in covered]

    def merged(self, picked: dict, entry: dict) -> None:
        """Record a merged PR: the items it closed are done; one it no longer names is not."""
        facts = flow_merge.pr_facts(self.repo, [entry["branch"]])
        if not facts:  # cannot tell which items it closed: the next run reads it again
            entry["state"] = "MERGE_QUEUED"
            return
        lost = self.unlinked(picked, facts)
        members = [item for item in lost if item != picked["next"]]
        if members:  # still open on GitHub: free them for a later run
            self.release(picked["next"], members)
            labels_ok = picked["source"] == "issues" and self.allowed("issues")
            for member in members:
                if not hub.unmark(self.repo, flow_config.state_dir(self.repo) / "tasks", {**picked, "next": member}, labels_ok):
                    self.notify(member, "released, but its review labels stayed: remove needs-review and ready-to-merge to queue it again")
            entry["bundle"] = [item for item in entry.get("bundle", []) if item not in members]
        done = [item for item in bundle.members(picked) if item not in lost]
        entry["state"] = "NEEDS_REVIEW" if picked["next"] in lost else "MERGED"
        self.mark(picked, "MERGED", done)
        if lost:
            self.notify(picked["next"], f"merged without closing {', '.join(lost)}: {entry.get('pr')}")

    def synced(self, picked: dict, entry: dict, base: str) -> bool:
        """Before the merge, take in what other merges put on the base, so parallel items do
        not each leave a person a conflict. False when the item waits: a clean update was
        pushed (its checks start again) or a conflict goes back to the agent."""
        path, _ = self.worktree(picked["next"])
        result = hub.sync_base(path, base)
        if result == "CURRENT" and git(path, "rev-parse", "HEAD").stdout.strip() != entry["head"]:
            result = "UPDATED"  # an earlier update was merged here but its push failed: push it now
        if result == "CURRENT":
            return True
        if result == "UPDATED" and hub.push_own_branch(path, base, entry["branch"]):
            entry["head"] = git(path, "rev-parse", "HEAD").stdout.strip()
            entry["dod"] = self.dod(path, picked)
            entry["state"] = "CHECKS_PENDING" if entry["dod"] == "PASS" else "NEEDS_REVIEW"
            if entry["state"] == "NEEDS_REVIEW":
                self.mark(picked, entry["state"])
                self.notify(picked["next"], f"DoD {entry['dod']} after taking in {base}: {entry.get('pr')}")
            return False
        if result == "CONFLICT":
            moved_to = git(path, "rev-parse", f"origin/{base}").stdout.strip()
            if entry.get("conflict_base") == moved_to:  # the agent had its round on this very base
                entry["state"] = "BLOCKED"
                self.mark(picked, "BLOCKED")
                self.notify(picked["next"], f"still conflicts with {base} after the agent's round: {entry.get('pr')}")
                return False
            entry["conflict_base"] = moved_to  # one agent round per new base conflict
            entry["state"] = "NEEDS_SYNC"
            entry["feedback"] = (f"origin/{base} moved and conflicts with this branch. Merge origin/{base} into it, "
                                 "keep the changes of both sides (append-only files such as a changelog or a "
                                 "list keep both lines), run the checks and commit the merge.")
            return False
        entry["state"] = "CHECKS_PENDING"  # could not fetch, merge or push: the next run tries again
        return False

    def finish(self, picked: dict, entry: dict) -> None:
        """Open the PR; merge unattended once the DoD is met on the head, unless auto-merge is off."""
        item_id, branch = picked["next"], entry["branch"]
        if not entry.get("pr") and self.config["pr"]["open"] == "allowed" and self.allowed("open_pr"):
            entry["state"] = "PR_FAILED"  # resume here if the server reply is lost
            self.save()
            self.open_pr(picked, entry)
            if not entry.get("pr"):
                return self.notify(item_id, f"could not open the PR for {branch}; the next run tries again")
        entry["state"] = "READY_TO_MERGE" if entry["dod"] == "PASS" else "NEEDS_REVIEW"
        pr = hub.pr_state(self.repo, branch) if entry.get("pr") else {}
        if pr.get("state") == "MERGED":  # a task file becomes DONE; an issue closes by its PR
            return self.merged(picked, entry)
        if entry["dod"] == "PASS" and pr.get("state") == "OPEN" and self.merge_on(pr.get("baseRefName")):
            if not self.synced(picked, entry, pr.get("baseRefName") or self.base):
                return None
            checks = hub.checks(self.repo, branch, self.args.checks_wait_minutes)
            if checks == "PENDING":
                entry["state"] = "CHECKS_PENDING"  # the next run checks again
                return
            if checks == "FAIL":
                entry["state"] = "CHECKS_FAILED"  # read again on the next run, never left behind
            if checks == "PASS":
                path, _ = self.worktree(item_id)
                # The issue or task file may have changed while checks were running.
                current = git(path, "rev-parse", "HEAD").stdout.strip()
                entry["dod"] = self.dod(path, picked) if current == entry["head"] else "STALE"
                facts = flow_merge.pr_facts(self.repo, [branch]) if entry["dod"] == "PASS" else None
                # The whole PR's readiness: every issue and task file it covers, not just this item.
                waiting = flow_merge.readiness(self.repo, facts) if facts else ["the PR could not be read"]
                lost = self.unlinked(picked, facts) if facts else []
                waiting += [f"the PR no longer closes or names {', '.join(lost)}"] if lost else []
                if entry["dod"] != "PASS":
                    entry["state"] = "NEEDS_REVIEW"
                elif waiting:  # reviews, threads, merge state or another item's DoD: each run checks again
                    entry["state"] = "AWAITING_REVIEW"
                    entry["waiting"] = "; ".join(waiting)[:300]
                elif hub.merge(self.repo, branch, entry["head"]):
                    if hub.pr_state(self.repo, branch).get("state") == "MERGED":
                        return self.merged(picked, entry)
                    entry["state"] = "MERGE_QUEUED"
                    return None
        self.mark(picked, entry["state"])
        notice = (f"DoD {entry['dod']} on {entry['head'][:12]}; {entry['state'].lower().replace('_', ' ')}: "
                  f"{entry.get('pr') or branch}" + (f" (waiting: {entry.pop('waiting')})" if entry.get("waiting") else ""))
        if notice != entry.get("notice"):  # a recheck that finds the same wait says nothing new
            entry["notice"] = notice
            self.notify(item_id, notice)

    def work(self, picked: dict) -> None:
        item_id = picked["next"]
        entry = self.item(item_id)
        path, branch = self.worktree(item_id)
        if branch == self.base:  # the runner pushes only its own branch, never the base
            raise RuntimeError(f"autopilot.branch_prefix makes item {item_id} push to the base branch {branch}")
        hub.prepare_worktree(self.repo, self.base, path, branch)
        entry.update(branch=branch, worktree=str(path), state="WORKING", title=picked["title"],
                     source=picked["source"], pid=os.getpid())

        def record_agent(pid: int) -> None:
            entry["agent_pid"] = pid
            self.save()

        feedback = entry.get("feedback", "")
        while entry["rounds"] < self.args.max_rounds:
            entry["rounds"] += 1
            self.save()
            command, env = self.command(self.brief(picked, feedback))
            started = now()
            code, output = routine_run.run_capped(command, path, env, self.args.timeout_minutes,
                                                  on_start=record_agent)
            entry.pop("agent_pid", None)
            if picked["source"] == "issues":
                self.hold_opened(item_id, started)
            if code is None:  # the whole process group was stopped at the cap
                output, feedback = "", f"stopped at the {self.args.timeout_minutes}-minute cap"
                continue
            gone = bundle.dropped(output, picked)
            if gone:  # the agent left these out: free them for a later run
                self.unbundled.update(gone)
                self.release(item_id, gone)
                picked = {**picked, "bundle": [item for item in picked["bundle"] if item not in gone]}
                entry["bundle"] = picked["bundle"]
            decision = DECISION.search(output)
            if decision:
                entry.update(state="NEEDS_DECISION", question=decision.group(1).strip()[:300])
                self.mark(picked, "NEEDS_DECISION")
                self.notify(item_id, f"needs a decision: {entry['question']}")
                return
            pushed = hub.push_own_branch(path, self.base, branch)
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
            print(f"DRY_RUN: next {picked['source']} item {picked['next']}: {picked['title']}\n"
                  f"  worktree {path} on {branch} from origin/{self.base}"
                  + (f"\n  bundled (area {picked.get('area')}): {', '.join(picked['bundle'])}" if picked.get("bundle") else ""))
            print(f"  agent: {' '.join(shlex.quote(part) for part in command[:2])} ... "
                  f"(caps: {self.args.max_turns} turns, ${self.args.max_budget_usd}, {self.args.timeout_minutes} min, "
                  f"{self.args.max_rounds} rounds)")
            print("  nothing was written; add --execute to run")
            return 0
        # This run holds the autopilot lock, so the runner that wrote a WORKING entry has
        # exited; a live process under its pid is another program. Only its agent can remain.
        for item_id, entry in self.state["items"].items():
            if entry.get("state") == "WORKING" and hub.alive(entry.get("agent_pid"), group=True):
                print(f"AUTOPILOT_BUSY: item {item_id} still has a running process")
                return 0
        reported, handled, seen = False, 0, set()
        # A snapshot: a conflict round can hold a new issue, which adds an entry.
        for item_id, entry in list(self.state["items"].items()):  # checks still running; cut-off runs
            if entry.get("lead") or entry.get("state") == "AGENT_OPENED":  # a lead's member; a person's call
                continue
            if entry.get("state") in RECHECK:
                picked = {"next": item_id, "title": entry.get("title", ""), "source": entry.get("source"),
                          "area": entry.get("area"), "bundle": entry.get("bundle", [])}
                if entry["state"] == "NEEDS_SYNC" and handled >= self.args.max_items:
                    print(f"ITEM {item_id}: NEEDS_SYNC (waits for a run with room under --max-items)")
                elif entry["state"] == "NEEDS_SYNC":  # one more agent round resolves the conflict
                    handled += 1  # agent work counts against the per-run item limit
                    # even when the item passed on its last round: the conflict is new work
                    entry["rounds"] = min(entry.get("rounds", 0), self.args.max_rounds - 1)
                    try:
                        self.work(picked)
                    except (OSError, RuntimeError) as exc:
                        self.notify(item_id, f"could not resolve the conflict: {exc}")
                    print(f"ITEM {item_id}: {entry['state']} (conflict with the base worked)")
                else:
                    self.finish(picked, entry)
                    print(f"ITEM {item_id}: {entry['state']} (checks rechecked)")
                reported = True
            elif entry.get("state") in ("WORKING", "CLAIM_RELEASE_PENDING"):
                entry["state"] = "INTERRUPTED" if self.release(item_id) else "CLAIM_RELEASE_PENDING"
            elif entry.get("state") == "NEEDS_DECISION":
                print(f"ITEM {item_id}: still NEEDS_DECISION")
                reported = True
        while handled < self.args.max_items:
            picked = self.pick(claim=True, seen=seen)
            if picked is None:
                break
            seen.add(picked["next"])
            handled += 1
            try:
                self.work(picked)
            except (OSError, RuntimeError) as exc:  # release the claim so a later run can retry
                state = "ERROR" if self.release(picked["next"]) else "CLAIM_RELEASE_PENDING"
                self.item(picked["next"]).update(state=state, error=str(exc)[:300])
                self.notify(picked["next"], f"could not run: {exc}")
            self.save()
            entry = self.item(picked["next"])
            reason = f" {entry.get('error', '')}" if entry["state"] == "ERROR" else ""
            print(f"ITEM {picked['next']}: {entry['state']} (rounds {entry['rounds']}, DoD {entry.get('dod', '-')}){reason}")
        self.save()
        if not handled and not reported:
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
    for flag, kind, default in (("--max-items", int, 5), ("--max-rounds", int, 3), ("--max-turns", int, 60),
                                ("--max-budget-usd", float, 10.0), ("--timeout-minutes", int, 60),
                                ("--checks-wait-minutes", float, 10.0)):
        go.add_argument(flag, type=kind, default=default)
    go.add_argument("--task-size", choices=("small", "large"), default="small")
    go.add_argument("--bundle", type=int, default=flow_queue.BUNDLE_DEFAULT,
                    help="also take up to N more ready items of the same area into one PR (0: off)")
    go.add_argument("--notify", help="command that gets one message argument, e.g. a phone or chat notifier")
    sub.add_parser("status", help="print the recorded state")
    args = parser.parse_args(argv)
    repo = flow_config.main_checkout(args.cwd)
    if args.command == "status":
        path = flow_config.state_dir(repo) / "autopilot" / "state.json"
        print(path.read_text(encoding="utf-8") if path.exists() else "NO_AUTOPILOT_STATE")
        return 0
    try:
        lock = held(flow_config.state_dir(repo) / "autopilot" / "lock", what="the autopilot lock")
        with lock if args.execute else contextlib.nullcontext():
            return run_locked(repo, args)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"AUTOPILOT_ERROR: {exc}", file=sys.stderr)
        return 2


def run_locked(repo: Path, args: argparse.Namespace) -> int:
    runner = Runner(repo, args)
    if runner.tracker == "issues" and not runner.destination:
        raise RuntimeError("could not resolve a GitHub repository from origin")
    previous = os.environ.get("GH_REPO")
    if runner.destination:
        # Bind every gh subprocess, including queue and DoD checks, to the consent target.
        os.environ["GH_REPO"] = runner.destination
    try:
        return runner.run()
    finally:
        if previous is None:
            os.environ.pop("GH_REPO", None)
        else:
            os.environ["GH_REPO"] = previous


if __name__ == "__main__":
    raise SystemExit(main())
