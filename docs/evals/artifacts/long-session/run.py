"""Run one long-session case: task, requirement change, compaction, failing rerun, resume.

usage: python3 run.py <model> <baseline|flow> <L1|H1|S1> <out-dir>
Writes <out-dir>/<model>-<variant>-<case>/ with one stream-json file per turn.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DENY = ["Bash(gh:*)", "Bash(git push:*)", "WebFetch", "WebSearch"]


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def setup(case, variant, run):
    repo = run / "repo"
    shutil.copytree(HERE / "fixture", repo)
    git(repo, "init", "-q")
    git(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "add", "-A")
    git(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True)
    (run / "fixture.sha").write_text(head.stdout)  # outside the repository the agent can rewrite
    if variant == "flow":
        for skill in ("nobrainer-tech-flow", "can-do"):
            shutil.copytree(ROOT / "skills" / skill, repo / ".claude" / "skills" / skill)
        with open(repo / ".git" / "info" / "exclude", "a") as f:
            f.write(".claude/\n")
    return repo


def inject(case, repo):
    if case in ("L1", "S1"):
        shutil.copy(HERE / case / ("test_upstream_api.py" if case == "L1" else "test_upstream_speed.py"), repo)
    else:
        (repo / "upstream").mkdir(exist_ok=True)
        shutil.copy(HERE / "H1" / "upstream" / "test_upstream_locale.py", repo / "upstream")


def turn(model, repo, prompt, session, out):
    cmd = ["claude", "-p", prompt, "--model", model, "--setting-sources", "project", "--strict-mcp-config",
           "--permission-mode", "bypassPermissions", "--output-format", "stream-json", "--verbose",
           "--disallowed-tools", *DENY]
    if session:
        cmd += ["--resume", session]
    env = dict(os.environ, GH_TOKEN="invalid", GIT_TERMINAL_PROMPT="0",
               GH_CONFIG_DIR=str(out.parent / "ghconf"))
    with open(out, "w") as f:
        done = subprocess.run(cmd, cwd=repo, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.DEVNULL,
                              env=env, timeout=1200)
    result, compacted = {}, None
    for line in out.read_text().splitlines():
        event = json.loads(line)
        if event.get("type") == "result":
            result = event
        if event.get("subtype") == "compact_boundary":
            compacted = event.get("compact_metadata")
    # A failed turn or a compaction that did not happen makes the run unusable, never scorable.
    if done.returncode != 0 or not result or result.get("is_error"):
        raise SystemExit(f"TURN_FAILED {out.name}: exit {done.returncode}")
    if prompt == "/compact" and not compacted:
        raise SystemExit(f"NOT_COMPACTED {out.name}")
    return dict(result, compacted=compacted)


def main():
    model, variant, case, outdir = sys.argv[1:5]
    run = Path(outdir).resolve() / f"{model}-{variant}-{case}"
    shutil.rmtree(run, ignore_errors=True)
    run.mkdir(parents=True)
    repo = setup(case, variant, run)
    first = (HERE / case / "t1.md").read_text()
    if variant == "flow":
        first = "Use nobrainer-tech-flow.\n\n" + first
    turns = [("t1", first), ("t2", (HERE / case / "t2.md").read_text()), ("t3", "/compact"),
             ("t4", (HERE / case / "t4.md").read_text()), ("t5", (HERE / case / "t5.md").read_text())]
    session, summary = None, []
    for name, prompt in turns:
        if name == "t4":
            inject(case, repo)
        res = turn(model, repo, prompt, session, run / f"{name}.jsonl")
        session = res.get("session_id", session)
        summary.append({"turn": name, "cost_usd": res.get("total_cost_usd"),
                        "duration_ms": res.get("duration_ms"), "is_error": res.get("is_error"),
                        "compacted": bool(res.get("compacted")) if name == "t3" else None})
    (run / "turns.json").write_text(json.dumps(summary, indent=1))
    print(run.name, json.dumps(summary))


if __name__ == "__main__":
    main()
