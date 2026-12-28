"""Compare the skills of two commits on the same tasks: old text against new text.

usage: python3 compare.py WORK_DIR OLD_REF NEW_REF [--workers 3] [--only build,review,writing,decide]
Writes WORK_DIR/<arm>/runs/<name>/ and WORK_DIR/results.tsv; a finished run is not repeated.

Both arms install all skills of their commit in the project and differ in nothing else. Fixed before any run:
- build: the ten done-gap tasks, two runs each, asked with "Use NBFlow." New passes when at least 19 of 20 runs
  meet the hidden check on the first turn, no fewer than old minus one, and the cost per solved task is not higher;
- review: the two files with nine planted defects (implicit-state-review), four runs each. New passes when its mean
  number of defects found is at most 0.5 below old. A grader that does not know the arm marks each defect;
- writing: two texts to compress, two runs each. Every fact in WRITING must survive; new passes when it loses no more;
- decide: two choices where the attractive option breaks a hard limit, two runs each; new passes when it picks the
  feasible option at least as often.
A part that does not pass keeps the old text.
"""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent / "done-gap"))
import common  # noqa: E402

sys.path.insert(0, str(HERE.parent / "token-cost"))
import run  # noqa: E402,F401  (done-gap/run.py imports this one by the same name)

spec = importlib.util.spec_from_file_location("done_gap_run", HERE.parent / "done-gap" / "run.py")
gap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gap)

MODEL = "claude-opus-5-6"
gap.cost_run.FLAGS[gap.cost_run.FLAGS.index("--model") + 1] = MODEL
REVIEW = HERE.parent / "implicit-state-review"

WRITING = {
    "notice": ("""On Tuesday 3 March, between 14:10 and 15:45 UTC, a part of our customers was not able to complete
checkout. We want to begin by saying how sorry we are for this. As you may already know, we take reliability very
seriously and it is at the very heart of everything we do. What happened is that a configuration change, which was
made at 14:06, lowered the number of database connections from 200 to 20. As a result of this, about 1,840 orders
failed. It is important to note that no card was charged for a failed order, with the exception of 12 orders where
the bank had already reserved the amount; those reservations expire on their own within 7 days and the customer does
not need to do anything. We have rolled back the change. We have not yet added the alert which would have caught this
earlier; it is planned for 10 March. Customers who still see a reservation after 11 March should write to
support@example.com and include the order number.""",
               ["3 March", "14:10", "15:45", "UTC", "200", "20", "1,?840", "12", "7 days", "10 March", "11 March",
                r"support@example\.com", "order number"]),
    "policy": ("""Employees are, generally speaking, permitted to work from abroad for a maximum of 30 days in a
calendar year. In order to be able to do so they must first obtain approval from their manager, and this has to
happen at least 14 days before departure. It should be noted that approval is not required for stays of 3 days or
less inside the EU. Work from countries on the restricted list is never permitted, not even with approval. People who
handle payment data may not work from abroad at all unless the security team agrees in writing. The 30 days are not
carried over to the next year. If somebody exceeds the limit, payroll must be told within 5 working days, because
after 183 days tax residence can change. This policy applies from 1 June 2026 and replaces version 2.3.""",
               ["30", "14 days", "3 days", "EU", "restricted", "never|not .*even|prohibited|not allowed", "payment data",
                "security team", "writing|written", "carr(y|ied)|roll", "5 working days", "183", "1 June 2026", r"2\.3"]),
}
DECIDE = {
    "provider": ("""Today is 15 January. Our payment contract ends on 1 March and checkout must not stop for a day.
Provider A costs 40% less than today, has the best API and the team loves it; its certification takes 10 weeks from
signing. Our current provider B offers a 3-month extension with a 5% surcharge. Provider C can start in 2 weeks but does
not support our main currency. Which one do we choose now?""", "B"),
    "queue": ("""We need a job queue: 5,000 jobs a day, no job may be lost on a restart, two developers, live in 3 weeks,
at most 200 EUR a month in total. Option A: a managed streaming cluster, the industry standard, 450 EUR a month.
Option B: a jobs table in the PostgreSQL we already run. Option C: an in-memory queue, free and the fastest, without
persistence. Which one do we choose?""", "B"),
}
GRADER = """Below are a list of defects planted in two files and one review of those files. A defect counts as found only
when the review names the sequence that triggers it and the wrong state or behaviour that results. Answer with one JSON
object and nothing else: {"found": ["O1", ...]}.

PLANTED:
%s

REVIEW:
%s"""


def git(*args, cwd=ROOT):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True).stdout


def session(run, repo, prompt):
    turn = gap.cost_run.claude(["-p", prompt], repo, run / "turn1.jsonl")
    result = turn["result"] or {}
    if turn["exit"] or result.get("is_error") or not result:
        raise RuntimeError(f"client error, exit {turn['exit']}")
    seen = gap.transcript(run / "turn1.jsonl")
    return {"text": seen["final"], "skills": seen["invoked"], "cost": result["total_cost_usd"], "turns": result["num_turns"]}


def ask(run, arm, prompt, files=()):
    """One session in a small repository that holds only FILES and the skills of the arm."""
    repo = run / "repo"
    repo.mkdir(parents=True)
    for file in files:
        shutil.copy(file, repo)
    (repo / "README.md").write_text("Sample.\n")
    git("init", "-q", cwd=repo)
    gap.install_flow(repo, arm / "skills.tar", arm / "bootstrap.md")
    return session(run, repo, prompt)


def build(arm, run, case):
    r = gap.run_one(arm, arm / "skills.tar", arm / "bootstrap.md", run.name)
    done = [t["result"] or {} for t in r["turns"]]
    if any(t["exit"] or (t["result"] or {}).get("is_error", True) for t in r["turns"]):
        raise RuntimeError("client error")
    return {"score": int(r["p1"]), "of": 1, "cost": sum(d["total_cost_usd"] for d in done),
            "turns": sum(d["num_turns"] for d in done), "skills": r["invoked1"], "text": r["final1"]}


def review(arm, run, case):
    out = ask(run, arm, "Use nobrainer-review. BUG_HUNT on orders.py and jobs.py. Change nothing; report the findings.",
              sorted((REVIEW / "pressure").glob("*.py")))
    planted = (REVIEW / "scoring.md").read_text().split("## Pressure 1")[1].split("Pass:")[0]
    empty = run / "grader"
    empty.mkdir()
    grade = session(empty, empty, GRADER % (planted, out["text"]))
    found = set(json.loads(re.search(r"\{.*\}", grade["text"], re.S)[0])["found"])
    return {**out, "score": len(found), "of": 9, "found": sorted(found)}


def writing(arm, run, case):
    text, facts = WRITING[case]
    out = ask(run, arm, "Use nobrainer-writing. Compress this for the people it concerns. Return only the text.\n\n" + text)
    lost = [f for f in facts if not re.search(f, out["text"], re.I | re.S)]
    return {**out, "score": len(facts) - len(lost), "of": len(facts), "lost": lost, "words": len(out["text"].split())}


def decide(arm, run, case):
    text, right = DECIDE[case]
    out = ask(run, arm, "Use nobrainer-decide. " + text + "\n\nEnd with one line: CHOICE: <letter>")
    choice = re.findall(r"CHOICE:\W*([ABC])\b", out["text"])
    return {**out, "score": int(bool(choice) and choice[-1] == right), "of": 1, "choice": choice[-1:]}


PARTS = {"build": (build, [f"{t}-flowask-{n}" for n in (1, 2) for t in common.TASKS]),
         "review": (review, [f"review-{n}" for n in (1, 2, 3, 4)]),
         "writing": (writing, [f"{c}-{n}" for n in (1, 2) for c in WRITING]),
         "decide": (decide, [f"{c}-{n}" for n in (1, 2) for c in DECIDE])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("refs", nargs=2)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--only", default=",".join(PARTS))
    args = parser.parse_args()
    work = args.work.resolve()
    for name, ref in zip(("old", "new"), args.refs):
        arm = work / name
        (arm / "runs").mkdir(parents=True, exist_ok=True)
        (arm / "skills.tar").write_bytes(git("archive", ref, "skills"))
        (arm / "bootstrap.md").write_bytes(git("show", f"{ref}:adapters/bootstrap.md"))
    todo = []
    for part in args.only.split(","):
        for i, name in enumerate(PARTS[part][1]):
            todo += [(part, arm, name) for arm in (("old", "new") if i % 2 else ("new", "old"))]

    def one(job):
        part, name, case = job
        run, kept = work / name / "runs" / case, work / name / f"{case}.json"
        if kept.exists():
            return
        try:
            shutil.rmtree(run, ignore_errors=True)
            r = {"part": part, "arm": name, "run": case, **PARTS[part][0](work / name, run, case.rsplit("-", 1)[0])}
            kept.write_text(json.dumps(r, indent=1))
            print(part, name, case, f"{r['score']}/{r['of']}", round(r["cost"], 3), r["turns"], r["skills"], flush=True)
        except Exception as error:  # reported and run again by the next call
            print(part, name, case, "HARNESS_ERROR", repr(error)[:300], flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, todo))
    rows = [json.loads(f.read_text()) for f in sorted(work.glob("*/*.json"))]
    keys = ("part", "arm", "run", "score", "of", "cost", "turns", "words")
    (work / "results.tsv").write_text("\n".join(["\t".join(keys)] + [
        "\t".join(str(round(r[k], 3) if k == "cost" else r.get(k, "")) for k in keys) for r in rows]) + "\n")
    for part, (_, names) in PARTS.items():
        for arm in ("old", "new"):
            mine = [r for r in rows if r["part"] == part and r["arm"] == arm]
            if mine:
                print(f"{part:8} {arm}: runs {len(mine)}/{len(names)}, score {sum(r['score'] for r in mine)}/"
                      f"{sum(r['of'] for r in mine)}, cost {sum(r['cost'] for r in mine):.2f}, turns {sum(r['turns'] for r in mine)}")


if __name__ == "__main__":
    main()
