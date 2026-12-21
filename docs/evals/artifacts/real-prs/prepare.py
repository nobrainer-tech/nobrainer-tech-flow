"""Turn merged pull requests of this repository into tasks with hidden tests.

usage: python3 prepare.py <work-dir> [count]
Needs a full clone and an authenticated gh. Writes tasks.json beside this file (the frozen
selection) and <work-dir>/<task>/ with base/ (the parent commit as one fresh commit, without
AGENTS.md and CLAUDE.md, which tell an agent to use Flow), tests/ (the pull request's test files)
and prompt.md (its title and description).

A pull request qualifies when it is #150 or later, changes 1-3 source files that already existed
by 8-120 added lines and at least one test file, and at least one of its tests fails on the parent
commit and passes on the merged one. The order is drawn with a fixed seed.
"""
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SEED = 273
CODE = (".py", ".sh", ".js", ".mjs")
REPORT = """
import json, sys, unittest
class Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.seen = {}
    def startTest(self, test):
        super().startTest(test)
        self.seen[test.id()] = True
    def addFailure(self, test, err):
        self.seen[test.id()] = False
    addError = addFailure
    def addSkip(self, test, reason):
        self.seen.pop(test.id(), None)
    def addSubTest(self, test, subtest, err):
        if err:
            self.seen[test.id()] = False
result = Result()
unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:]).run(result)
print("\\n" + json.dumps(result.seen))
"""


def git(*args, cwd=ROOT):
    return subprocess.run(["git", *map(str, args)], cwd=cwd, check=True, capture_output=True).stdout


def outcomes(folder, tests):
    """{test id: passed} of the given test files; skipped tests are left out."""
    names = ["tests." + Path(t).stem for t in tests]
    done = subprocess.run([sys.executable, "-B", "-c", REPORT, *names], cwd=folder, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=1200)
    return json.loads(done.stdout.strip().splitlines()[-1])


def commit(folder):
    git("init", "-q", cwd=folder)
    git("add", "-A", "-f", cwd=folder)
    git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "base", cwd=folder)


def lay(folder, ref, paths=None):
    """Write the tree of REF, or only PATHS of it, into FOLDER."""
    folder.mkdir(parents=True, exist_ok=True)
    archive = git("archive", "--format=tar", ref, *(paths or []))
    subprocess.run(["tar", "-xf", "-", "-C", str(folder)], input=archive, check=True)


def prepare(pr, work):
    task, sha = work / f"pr-{pr['number']}", pr["mergeCommit"]["oid"]
    shutil.rmtree(task, ignore_errors=True)
    changed = [f["path"] for f in pr["files"]]
    present = set(git("ls-tree", "-r", "--name-only", sha).decode().splitlines())
    tests = [p for p in changed if p.startswith("tests/") and p in present]
    runnable = [p for p in tests if Path(p).name.startswith("test_") and p.endswith(".py")]
    lay(task / "base", f"{sha}^1")
    for name in ("AGENTS.md", "CLAUDE.md"):
        (task / "base" / name).unlink(missing_ok=True)
    lay(task / "tests", sha, tests)
    trial = task / "trial"
    shutil.copytree(task / "base", trial, symlinks=True)
    shutil.copytree(task / "tests", trial, dirs_exist_ok=True)
    commit(trial)
    before = outcomes(trial, runnable)
    lay(trial, sha, [p for p in changed if p in present and p not in ("AGENTS.md", "CLAUDE.md")])
    after = outcomes(trial, runnable)
    shutil.rmtree(trial)
    must = sorted(t for t, ok in after.items() if ok and not before.get(t))
    if not must:
        return None
    (task / "prompt.md").write_text(f"{pr['title']}\n\n{pr['body']}\n")
    return {"task": task.name, "merge_commit": sha, "title": pr["title"], "tests": runnable, "must_pass": must,
            "keep_passing": sorted(t for t, ok in after.items() if ok and before.get(t))}


def main():
    work, count = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 8
    found = subprocess.run(["gh", "pr", "list", "--state", "merged", "--base", "main", "--limit", "200", "--json",
                            "number,title,body,files,mergeCommit"], cwd=ROOT, check=True, capture_output=True, text=True)
    pool = []
    for pr in sorted(json.loads(found.stdout), key=lambda p: p["number"]):
        source = [f for f in pr["files"] if f["path"].endswith(CODE) and not f["path"].startswith("tests/")]
        if (150 <= pr["number"] <= 301 and 1 <= len(source) <= 3
                and 8 <= sum(f["additions"] for f in source) <= 120
                and any(f["path"].startswith("tests/test_") for f in pr["files"])):
            old = set(git("ls-tree", "-r", "--name-only", pr["mergeCommit"]["oid"] + "^1").decode().splitlines())
            if all(f["path"] in old for f in source):
                pool.append(pr)
    random.Random(SEED).shuffle(pool)
    chosen = []
    for pr in pool:
        task = prepare(pr, work)
        print(pr["number"], f"{len(task['must_pass'])} to fix" if task else "skipped", pr["title"][:80], flush=True)
        chosen += [task] if task else []
        if len(chosen) == count:
            break
    (HERE / "tasks.json").write_text(json.dumps(chosen, indent=1) + "\n")


if __name__ == "__main__":
    main()
