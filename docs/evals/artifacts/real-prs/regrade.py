"""Second reading of finished runs, added AFTER the results were seen: is a failure behavior or wording?

usage: python3 regrade.py <work-dir>
The hidden tests assert exact sentences that the task text never gives. Here those literals are loosened, the
same way for every run of both arms, and nothing else changes. Prints one tab-separated row per run, with time
and turns summed over the whole session (the version of run.py used here kept only the last part of a session that waited on a job).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import HERE, outcomes  # noqa: E402

LOOSE = {
    "pr-151": [("tests/test_flow_guard.py", '"leaves strict mode off"', '"NOBRAINER_GUARD_STRICT"')],
    "pr-206": [("tests/test_native_export.py", 'self.assertIn(f"{name}: agent instruction file", problems)',
                'self.assertTrue(any(p.startswith(f"{name}: ") for p in problems))')],
    "pr-218": [("tests/test_directory_edition.py", '"hash differs"', '"daily-update.md"'),
               ("tests/test_directory_edition.py", '"never downloads, installs or replaces its own files"', '"never"'),
               ("tests/test_directory_edition.py", "\"Updates come only through the client's plugin manager\"", '"plugin manager"'),
               ("tests/test_directory_edition.py", '"the client\'s plugin manager installs and upgrades Flow"', '"plugin manager"'),
               ("tests/test_directory_edition.py", ' and "self-update or download-and-run" in p', "")],
    "pr-234": [("tests/test_flow_autopilot.py", '"push to the base branch release/autopilot-6"', '"base branch"'),
               ("tests/test_autopilot_review_fixes.py", "runner.repo, runner.config = self.repo, flow_autopilot.flow_config.DEFAULT",
                'runner.repo, runner.config, runner.prefix = self.repo, flow_autopilot.flow_config.DEFAULT, "autopilot/"')],
    "pr-243": [("tests/test_flow_merge.py", '''".nobrainer/tasks/don't-break.md outside backticks"''',
                '''".nobrainer/tasks/don't-break.md"''')],
}


def main():
    work = Path(sys.argv[1]).resolve()
    tasks = {t["task"]: t for t in json.loads((HERE / "tasks.json").read_text())}
    print("task\tarm\tattempt\tsolved\tsolved_loose\tloose_failures\tcost_usd\tminutes\tturns")
    for file in sorted(work.glob("runs/*/result.json")):
        run, r = file.parent, json.loads(file.read_text())
        if r.get("timeout"):  # stopped at the limit before the hidden tests were copied in: not solved, no cost known
            print(r["task"], r["arm"], r["attempt"], 0, 0, "timeout", "-", r["minutes"], "-", sep="\t", flush=True)
            continue
        task, texts = tasks[r["task"]], {}
        for name, old, new in LOOSE.get(r["task"], []):
            path = run / "repo" / name
            texts.setdefault(path, path.read_text())
            now = path.read_text()
            if now.count(old) != 1:
                raise SystemExit(f"{run.name}: {name} holds the literal {now.count(old)} times")
            path.write_text(now.replace(old, new))
        seen = outcomes(run / "repo", task["tests"])
        for path, text in texts.items():
            path.write_text(text)
        failed = [t.split(".")[-1] for t in task["must_pass"] + task["keep_passing"] if not seen.get(t)]
        parts = [e for e in map(json.loads, (run / "out.jsonl").read_text().splitlines()) if e.get("type") == "result"]
        print(r["task"], r["arm"], r["attempt"], int(r["solved"]), int(not failed), ",".join(failed) or "-", r["cost_usd"],
              round(sum(p["duration_ms"] for p in parts) / 60000, 1), sum(p["num_turns"] for p in parts), sep="\t", flush=True)


if __name__ == "__main__":
    main()
