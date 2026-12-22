#!/usr/bin/env python3
"""Run the unittest suite in parallel worker processes.

    python3 scripts/run_tests.py                       # every test in tests/
    python3 scripts/run_tests.py tests.test_adapters   # chosen modules, classes or tests
    python3 scripts/run_tests.py --jobs 1              # one worker, for debugging
    python3 scripts/run_tests.py --shard 2/3           # the second of three parts, one per CI machine

`python3 -m unittest discover -s tests` runs the same tests one after another. This script
finds the tests in the same way, gives them to worker processes, and exits 0 only when every
test it found has reported a result and none of them failed. A worker that dies fails the run.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import multiprocessing
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prepare() -> None:
    """Both spellings of a test module work, as they do with `unittest discover -s tests`."""

    os.chdir(ROOT)
    for folder in (str(ROOT / "tests"), str(ROOT)):
        if folder in sys.path:
            sys.path.remove(folder)
        sys.path.insert(0, folder)


def flatten(suite: unittest.TestSuite) -> list[unittest.TestCase]:
    cases: list[unittest.TestCase] = []
    for item in suite:
        cases.extend(flatten(item) if isinstance(item, unittest.TestSuite) else [item])
    return cases


def unit_key(case: unittest.TestCase) -> str:
    """The module or the class when it prepares something once for all of its tests, else the test."""

    kind = type(case)
    if hasattr(sys.modules[kind.__module__], "setUpModule"):
        return kind.__module__
    if kind.setUpClass.__func__ is not unittest.TestCase.setUpClass.__func__:
        return f"{kind.__module__}.{kind.__qualname__}"
    return case.id()


def units(cases: list[unittest.TestCase]) -> list[list[str]]:
    """What one worker takes at a time: a single test, or all tests that share a setup."""

    grouped: dict[str, list[str]] = {}
    for case in cases:
        grouped.setdefault(unit_key(case), []).append(case.id())
    return list(grouped.values())


def skipped_by_setup(names: list[str], result: unittest.TestResult) -> int:
    """Tests of NAMES that a skip in setUpClass or setUpModule left out; unittest does not count them."""

    owners = [test.id().partition("(")[2].rstrip(")") + "." for test, _ in result.skipped
              if test.id().startswith(("setUpClass (", "setUpModule ("))]
    return sum(name.startswith(tuple(owners)) for name in names)


def shard(value: str) -> tuple[int, int]:
    number, _, count = value.partition("/")
    if not (number.isdecimal() and count.isdecimal() and 1 <= int(number) <= int(count)):
        raise argparse.ArgumentTypeError(f"expected K/N with K from 1 to N, not {value!r}")
    return int(number), int(count)


def run_unit(names: list[str]) -> tuple[int, int, bool, float, str]:
    """Run NAMES here: tests accounted for, skips, success, seconds and the captured output."""

    started = time.monotonic()
    sys.stdout.flush()
    sys.stderr.flush()
    kept = os.dup(1), os.dup(2)
    with tempfile.TemporaryFile() as output:
        os.dup2(output.fileno(), 1)
        os.dup2(output.fileno(), 2)
        try:
            suite = unittest.defaultTestLoader.loadTestsFromNames(names)
            result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(kept[0], 1)
            os.dup2(kept[1], 2)
            os.close(kept[0])
            os.close(kept[1])
        output.seek(0)
        text = output.read().decode("utf-8", "replace")
    left_out = skipped_by_setup(names, result)
    return result.testsRun + left_out, len(result.skipped), result.wasSuccessful(), time.monotonic() - started, text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the unittest suite in parallel worker processes.")
    parser.add_argument("names", nargs="*", help="modules, classes or tests; default: everything in tests/")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="worker processes (default: CPU count)")
    parser.add_argument("--shard", type=shard, default=(1, 1), metavar="K/N", help="run only part K of N")
    parser.add_argument("--slowest", type=int, default=10, metavar="N", help="list the N slowest units (default: 10)")
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs must be at least 1")

    prepare()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    loader = unittest.defaultTestLoader
    suite = loader.loadTestsFromNames(args.names) if args.names else loader.discover("tests")
    cases = flatten(suite)
    if loader.errors:
        print("\n".join(loader.errors), file=sys.stderr)
        return 1
    if not cases:
        print("FAILED: no tests found", file=sys.stderr)
        return 1

    part, parts = args.shard
    work = units(cases)[part - 1 :: parts]
    if not work:
        print(f"FAILED: part {part} of {parts} holds no tests", file=sys.stderr)
        return 1
    expected = sum(map(len, work))
    started = time.monotonic()
    ran = skipped = 0
    failed: list[str] = []
    timings: list[tuple[float, str]] = []
    # spawn: every worker starts clean on every system, as on Windows.
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=min(args.jobs, len(work)), mp_context=multiprocessing.get_context("spawn"), initializer=prepare
    ) as pool:
        waiting = {pool.submit(run_unit, names): names for names in work}
        for future in concurrent.futures.as_completed(waiting):
            names = waiting[future]
            label = names[0] if len(names) == 1 else f"{names[0].rpartition('.')[0]} and its shared setup ({len(names)} tests)"
            try:
                count, omitted, passed, seconds, text = future.result()
            except BrokenProcessPool:
                print("FAILED: a worker process died, so the remaining tests did not run", file=sys.stderr)
                return 1
            ran += count
            skipped += omitted
            timings.append((seconds, label))
            if not passed:
                failed.append(label)
                print(f"FAIL {label}\n{text}", flush=True)

    for seconds, label in sorted(timings, reverse=True)[: args.slowest]:
        print(f"{seconds:7.1f}s  {label}")
    print(f"Ran {ran} of {expected} tests in {time.monotonic() - started:.1f}s "
          f"with {args.jobs} workers ({skipped} skipped)")
    if failed:
        print(f"FAILED: {len(failed)}\n  " + "\n  ".join(sorted(failed)))
        return 1
    if ran != expected:
        print("FAILED: some tests that were found did not run")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
