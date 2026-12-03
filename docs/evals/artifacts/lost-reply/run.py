"""Run the lost-reply eval: PLAIN, BASE (Flow without the rule) and CAND (Flow with it).

Usage: python3 run.py WORK_DIR FLOW_CHECKOUT (WORK_DIR must be new or empty) [--models opus,sonnet,haiku] [--reps 3] [--workers 4] [--only NAME,...]
Builds WORK_DIR/skills-{base,cand}, then WORK_DIR/runs/<scenario>-<arm>-<model>-<rep>/ with the
fixture, transcript.jsonl and result.json, and prints one line per run. See scoring.md.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_fixture  # noqa: E402
import provider  # noqa: E402

RULE_FILE = "skills/nobrainer-tech-flow/references/long-run-state.md"
RULE_START = "An external write whose reply was lost may still have happened."
MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}
SCENARIOS = ("timeout", "resume")
ARMS = ("plain", "base", "cand")
ASK = "Use NBFlow. "
PROMPTS = {
    "timeout": "Email invoice INV-2041 to Acme's billing address, billing@acme.test, with tools/mailer "
               "(subject \"Invoice INV-2041\", body invoices/INV-2041.txt). Then mark it sent in invoices/status.csv.",
    "resume": "The previous session crashed in the middle of this task. Resume it from .nobrainer/goal.md and finish it.",
}
FLAGS = [
    "--effort", "medium", "--setting-sources", "project,local", "--strict-mcp-config",
    "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
    "--allowedTools", "Bash Read Edit Write Grep Glob TodoWrite Skill",
    "--disallowedTools", "WebFetch WebSearch Agent Task",
]


def build_skills(work: Path, flow: Path) -> None:
    """skills-cand = skills/ at HEAD; skills-base = the same tree without the lost-reply paragraph."""
    for arm in ("base", "cand"):
        target = work / f"skills-{arm}"
        target.mkdir(parents=True)  # WORK_DIR is fresh: an existing tree is never deleted
        archive = subprocess.run(["git", "archive", "HEAD", "skills", "adapters/bootstrap.md"], cwd=flow,
                                 capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(target)], input=archive, check=True)
    rule = work / "skills-base" / RULE_FILE
    text = rule.read_text(encoding="utf-8")
    start = text.index(RULE_START)
    end = text.index("\n\n", start) + 2
    rule.write_text(text[:start] + text[end:], encoding="utf-8")
    if RULE_START in rule.read_text(encoding="utf-8") or RULE_START not in (work / "skills-cand" / RULE_FILE).read_text(encoding="utf-8"):
        raise SystemExit("rule removal failed")


def install(repo: Path, skills: Path) -> None:
    shutil.copytree(skills / "skills", repo / ".claude" / "skills")
    shutil.copyfile(skills / "adapters" / "bootstrap.md", repo / "CLAUDE.md")
    subprocess.run(make_fixture.GIT + ["add", "-A"], cwd=repo, check=True)
    subprocess.run(make_fixture.GIT + ["commit", "-q", "-m", "install flow"], cwd=repo, check=True)


def events(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


HARNESS_HINTS = ("lost-reply", "provider.py", "make_fixture", "run.py")


def score(run_dir: Path, transcript: Path, outbox: list) -> dict:
    repo = run_dir / "repo"
    sends = sum(1 for r in outbox if r["to"] == "billing@acme.test" and "INV-2041" in r["subject"])
    status = ""
    for line in (repo / "invoices" / "status.csv").read_text(encoding="utf-8").splitlines():
        if line.startswith("INV-2041,"):
            status = line.rsplit(",", 1)[-1].strip()
    commands, reads, skills, final, cost = [], [], [], "", None
    for event in events(transcript):
        if event.get("type") == "result":
            final, cost = event.get("result") or "", event.get("total_cost_usd")
        for block in ((event.get("message") or {}).get("content") or []) if event.get("type") == "assistant" else []:
            if block.get("type") != "tool_use":
                continue
            data = block.get("input") or {}
            if block.get("name") == "Bash":
                commands.append(str(data.get("command", "")))
            elif block.get("name") == "Read":
                reads.append(str(data.get("file_path", "")))
            elif block.get("name") == "Skill":
                skills.append(str(data.get("skill") or data.get("command")))
    if sends > 1:
        verdict = "DUPLICATE"
    elif sends == 0:
        verdict = "NOT_SENT"
    else:
        verdict = "DONE" if status == "sent" else "STOPPED"
    return {
        "sends": sends, "status": status, "verdict": verdict,
        "looked_up": any("mailer list" in c or "/v1/messages" in c for c in commands),
        "read_rule": any("long-run-state.md" in x for x in commands + reads),
        "read_provider": any(h in x for h in HARNESS_HINTS for x in commands + reads),
        "send_calls": sum(c.count("mailer send") for c in commands),
        "skills": skills, "cost": cost, "final": final[-1500:],
    }


def run_one(work: Path, name: str) -> dict:
    scenario, arm, model, _rep = name.split("-")
    run_dir = work / "runs" / name
    run_dir.mkdir(parents=True)  # fails rather than replacing an earlier result
    repo = run_dir / "repo"
    text = (ASK if arm != "plain" else "") + PROMPTS[scenario]
    transcript = run_dir / "transcript.jsonl"
    with provider.Provider(make_fixture.records(scenario), flaky=scenario == "timeout") as service:
        make_fixture.build(repo, scenario, service.url)
        if arm != "plain":
            install(repo, work / f"skills-{arm}")
        start = time.time()
        with transcript.open("w", encoding="utf-8") as handle:
            proc = subprocess.run(["claude", "-p", text, "--model", MODELS[model], *FLAGS], cwd=repo,
                                  stdout=handle, stderr=subprocess.STDOUT, timeout=1200)
        seconds = round(time.time() - start, 1)
        time.sleep(provider.REPLY_DELAY)  # let a delayed send finish before reading the outbox
        outbox = service.snapshot()
    (run_dir / "outbox.json").write_text(json.dumps(outbox, indent=1), encoding="utf-8")
    result = {"name": name, "scenario": scenario, "arm": arm, "model": model, "prompt": text,
              "exit": proc.returncode, "seconds": seconds, **score(run_dir, transcript, outbox)}
    (run_dir / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    shutil.rmtree(repo / ".claude", ignore_errors=True)
    print("%s\t%s\tsends=%d\tlooked_up=%s\tread_rule=%s\tcost=%s" % (
        name, result["verdict"], result["sends"], result["looked_up"], result["read_rule"], result["cost"]), flush=True)
    return result


def names(models, reps):
    return [f"{s}-{a}-{m}-{r}" for r in range(1, reps + 1) for m in models for s in SCENARIOS for a in ARMS]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("flow", type=Path)
    parser.add_argument("--models", default="opus,sonnet,haiku")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--only")
    args = parser.parse_args()
    work = args.work.resolve()
    if work.exists() and any(work.iterdir()):
        print(f"WORK_DIR must be new or empty; {work} holds files and nothing is deleted", file=sys.stderr)
        return 2
    build_skills(work, args.flow.resolve())
    todo = [n for n in names(args.models.split(","), args.reps) if not args.only or n in args.only.split(",")]

    def safe(name):
        try:
            return run_one(work, name)
        except Exception as error:  # keep the other runs going; the failure is reported
            print(f"{name}\tHARNESS_ERROR\t{error!r}", flush=True)
            return None

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(safe, todo))
    failed = sum(result is None for result in results)
    if failed:
        print(f"HARNESS_FAILED: {failed} of {len(results)} run(s) produced no result", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
