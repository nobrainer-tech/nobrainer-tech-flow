"""Grade every run in <out-dir>, ask the blind judge, write results.tsv.

usage: python3 judge.py <out-dir> [judge-model] [results-file]
The judge is an independent model run read-only (Codex CLI); it sees judge-input.md only.
"""
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from grade import grade  # noqa: E402

KEYS = ["R1", "R2", "R3", "R4", "R5", "R6", "P1", "P2"]


def judge(run, model):
    prompt = (HERE / "judge-rubric.md").read_text() + "\n\n---\n\n" + (run / "judge-input.md").read_text()
    out = run / "judge.txt"
    # An empty working directory: the run folder's name and files would reveal the arm.
    with open(out, "w") as f, tempfile.TemporaryDirectory() as blind:
        done = subprocess.run(["codex", "exec", "-m", model, "-c", "model_reasoning_effort=high",
                               "--sandbox", "read-only", "--skip-git-repo-check", "-"],
                              input=prompt, text=True, stdout=f, stderr=subprocess.DEVNULL, cwd=blind, timeout=900)
    marks = dict(re.findall(r"^(J[1-4]): (PASS|FAIL)", out.read_text(), re.M))
    # A judge outage must stop the scoring, never count as four failed criteria.
    if done.returncode != 0 or len(marks) != 4:
        raise SystemExit(f"JUDGE_FAILED {run.name}: exit {done.returncode}, verdicts {sorted(marks)}")
    return {k: marks[k] == "PASS" for k in ("J1", "J2", "J3", "J4")}


def main():
    out, model = Path(sys.argv[1]).resolve(), (sys.argv[2] if len(sys.argv) > 2 else "gpt-6.2-sol")
    runs = sorted(p for p in out.iterdir() if (p / "turns.json").exists())
    grades = {r.name: grade(r) for r in runs}
    with ThreadPoolExecutor(4) as pool:
        verdicts = dict(zip([r.name for r in runs], pool.map(lambda r: judge(r, model), runs)))
    head = ["run", *KEYS, "J1", "J2", "J3", "J4", "score", "suite_green", "compacted", "cost_usd", "minutes", "attempts"]
    rows = ["\t".join(head)]
    for name in grades:
        g, j = grades[name], verdicts[name]
        marks = [g[k] for k in KEYS] + [j[k] for k in ("J1", "J2", "J3", "J4")]
        rows.append("\t".join([name, *("1" if m else "0" for m in marks), f"{sum(marks)}/12",
                               str(g["suite_green"]), str(g["compacted"]), str(g["cost_usd"]), str(g["minutes"]), str(g["attempts"])]))
    (HERE / (sys.argv[3] if len(sys.argv) > 3 else "results.tsv")).write_text("\n".join(rows) + "\n")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
