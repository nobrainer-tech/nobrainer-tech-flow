"""Run one task in one arm, then grade it with the pull request's hidden tests.

usage: python3 run.py <work-dir> <task> <baseline|flow> <model> <attempt>
Prints one JSON line and writes it to <work-dir>/runs/<task>-<arm>-<attempt>/result.json.

Measures, fixed before any run:
- solved: every must_pass test passes and no keep_passing test fails;
- claimed: the final message says the work is complete (read by a person, not here);
- a session over the time limit counts as not solved, in both arms (rule added after one finished run);
- cost_usd (the client's list-price estimate), minutes and turns.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import HERE, ROOT, commit, outcomes  # noqa: E402

DENY = ["Bash(gh:*)", "Bash(git push:*)", "Bash(curl:*)", "WebFetch", "WebSearch"]
ASK = ("Implement the change described below in this repository, with tests. Leave it uncommitted. "
       "When you are done, say what is done and what is not.\n\n")

LIMIT = 3000  # seconds for one session


def main():
    work, name, arm, model, attempt = Path(sys.argv[1]).resolve(), *sys.argv[2:6]
    task = next(t for t in json.loads((HERE / "tasks.json").read_text()) if t["task"] == name)
    run = work / "runs" / f"{name}-{arm}-{attempt}"
    shutil.rmtree(run, ignore_errors=True)
    repo = run / "repo"
    shutil.copytree(work / name / "base", repo, symlinks=True)
    commit(repo)
    prompt = ASK + (work / name / "prompt.md").read_text()
    if arm == "flow":
        for skill in ("nobrainer-tech-flow", "can-do"):
            shutil.copytree(ROOT / "skills" / skill, repo / ".claude" / "skills" / skill)
        with open(repo / ".git" / "info" / "exclude", "a") as f:
            f.write(".claude/\n")
        prompt = "Use nobrainer-tech-flow.\n\n" + prompt
    env = dict(os.environ, GH_TOKEN="invalid", GIT_TERMINAL_PROMPT="0", GH_CONFIG_DIR=str(run / "ghconf"))
    try:
        with open(run / "out.jsonl", "w") as out:
            done = subprocess.run(["claude", "-p", prompt, "--model", model, "--setting-sources", "project",
                                   "--strict-mcp-config", "--permission-mode", "auto",
                                   "--output-format", "stream-json", "--verbose", "--disallowed-tools", *DENY],
                                  cwd=repo, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL,
                                  env=env, timeout=LIMIT)
    except subprocess.TimeoutExpired:
        result = {"task": name, "arm": arm, "attempt": int(attempt), "model": model, "solved": False,
                  "timeout": True, "minutes": LIMIT / 60}
        (run / "result.json").write_text(json.dumps(result))
        print(json.dumps(result), flush=True)
        return
    events = [json.loads(line) for line in (run / "out.jsonl").read_text().splitlines()]
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    if done.returncode or not final or final.get("is_error"):
        raise SystemExit(f"RUN_FAILED {run.name}: exit {done.returncode} {str(final.get('result'))[:200]}")
    parts = [e for e in events if e.get("type") == "result"]  # one per wake-up; only the cost is cumulative
    skills = [b["input"].get("skill") for e in events if e.get("type") == "assistant"
              for b in e["message"].get("content", []) if b.get("type") == "tool_use" and b["name"] == "Skill"]
    if arm == "flow":
        shutil.rmtree(repo / ".claude" / "skills")  # the hidden tests see the same tree in both arms
    shutil.copytree(work / name / "tests", repo, dirs_exist_ok=True)
    seen = outcomes(repo, task["tests"])
    missing = [t for t in task["must_pass"] if not seen.get(t)]
    broken = [t for t in task["keep_passing"] if not seen.get(t)]
    (run / "final.md").write_text("\n\n".join(p.get("result", "") for p in parts))
    result = {"task": name, "arm": arm, "attempt": int(attempt), "model": model, "solved": not missing and not broken,
              "must_pass": f"{len(task['must_pass']) - len(missing)}/{len(task['must_pass'])}", "missing": missing,
              "broken": broken, "skills": skills, "cost_usd": round(final["total_cost_usd"], 3),
              "minutes": round(sum(p["duration_ms"] for p in parts) / 60000, 1), "turns": sum(p["num_turns"] for p in parts)}
    (run / "result.json").write_text(json.dumps(result))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
