#!/usr/bin/env python3
"""Wait for an outside state to change without a model checking it.

Usage: wait_for.py EVERY_S LIMIT_S -- CHECK_COMMAND [ARGS...]

CHECK_COMMAND prints one line: WORKING means keep waiting; a line starting with
any other word is the new state and ends the wait. A check that fails, times out or
prints nothing counts as a failed check.

Output: one line, "STATE: <the check's line>". Exit codes:
  0    the state changed (not necessarily success; read the word)
  3    five failed checks in a row (STATE: CHECK_FAILED)
  124  LIMIT_S passed (STATE: TIMEOUT)
  2    usage error

Run it as a background job where the client has one, so its exit wakes the
session; elsewhere run it as one blocking command with a limit. Standard library
only, works on macOS, Linux and Windows.
"""

from __future__ import annotations

import subprocess
import sys
import time

MAX_FAILS = 5


def check(command: list[str], timeout: float) -> str | None:
    """Return the first line the check prints, or None when the check failed."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    if done.returncode != 0 or not lines:
        return None
    return lines[0]


def wait(every: float, limit: float, command: list[str], sleep=time.sleep, clock=time.monotonic) -> tuple[str, int]:
    # One deadline bounds every check and every sleep, so the limit fits a client's command timeout.
    deadline = clock() + limit
    fails = 0
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            return "TIMEOUT", 124
        state = check(command, timeout=min(max(every, 30.0), remaining))
        if state is None:
            fails += 1
            if fails >= MAX_FAILS:
                return "CHECK_FAILED", 3
        else:
            fails = 0
            if state.split()[0] != "WORKING":
                return state, 0
        remaining = deadline - clock()
        if remaining <= 0:
            return "TIMEOUT", 124
        sleep(min(every, remaining))


def main(argv: list[str]) -> int:
    if len(argv) < 4 or argv[2] != "--":
        print("usage: wait_for.py EVERY_S LIMIT_S -- CHECK_COMMAND [ARGS...]", file=sys.stderr)
        return 2
    try:
        every, limit = float(argv[0]), float(argv[1])
    except ValueError:
        print("EVERY_S and LIMIT_S must be numbers", file=sys.stderr)
        return 2
    if every <= 0 or limit <= 0:
        print("EVERY_S and LIMIT_S must be positive", file=sys.stderr)
        return 2
    state, code = wait(every, limit, argv[3:])
    print(f"STATE: {state}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
