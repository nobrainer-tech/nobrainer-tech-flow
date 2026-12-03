#!/usr/bin/env python3
"""Release gates that run before a tag: companion pin, can-do additions, config and tools.

Gates (each prints `GATE <name>: PASS|FAIL|NOT_RUN`):

- `companion-lock`: the copied companion files match `scripts/companions.json`.
- `companion-additions`: compared with `--base-ref` (default: the latest `v*` release
  tag; an unreadable ref fails), the pinned
  `can-do` files only gained lines. A removed line passes only when the same line
  still appears elsewhere in the new file (moved, such as the priority header). A
  companion that is new since the base ref is compared with an upstream commit given as
  `--companion-baseline NAME=REF`; without one nothing was compared and the gate is
  NOT_RUN (a failure with `--release`).
- `config-migration`, `consent-denial`, `tools`, `scheduler-dedupe`, `clean-install`:
  the deterministic test modules that cover v1 -> v2 migration and idempotence, consent
  denial, the scripts on good and broken samples, the tidy lock and queue claims, and a
  clean-home install of the pinned companion.
- `versions`, `packages` (`check_tool_packages.py`): every plugin, extension and package
  version equals the release version, and every file a tool needs is in the npm
  package, the plugin ZIP or the tracked tree, as Flow claims for that tool.
- `clean-client-behaviour`: a clean client session loads can-do and Flow and follows
  them. A model run cannot be automated here: pass `--behaviour-evidence FILE` holding
  the line `CLEAN_CLIENT_BEHAVIOUR: PASS`, or the gate is NOT_RUN.

Exit 1 on any FAIL; with `--release`, NOT_RUN fails too. Channel readback after the
release stays with `scripts/check_release_channels.py`.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_tool_packages  # noqa: E402
import sync_companions  # noqa: E402

TEST_GATES = {
    "config-migration": ["tests.test_flow_config.MigrationTests", "tests.test_flow_config.SchemaTests"],
    "consent-denial": ["tests.test_flow_config.ConsentTests", "tests.test_flow_tools.GateTests"],
    "tools": ["tests.test_flow_tools"],
    "scheduler-dedupe": ["tests.test_flow_init.TidyTests", "tests.test_flow_tools.QueueTests",
                         "tests.test_flow_routines.SetupTests", "tests.test_routine_review_fixes.NoOverwriteTests"],
    "clean-install": ["tests.test_companions", "tests.test_can_do_wiring"],
}


def removed_lines(old: str, new: str) -> list[str]:
    """Non-blank lines of OLD missing from NEW (a line moved elsewhere counts as kept)."""
    remaining: dict[str, int] = {}
    for line in new.splitlines():
        remaining[line.rstrip()] = remaining.get(line.rstrip(), 0) + 1
    missing = []
    for line in old.splitlines():
        key = line.rstrip()
        if not key.strip():
            continue
        if remaining.get(key, 0) > 0:
            remaining[key] -= 1
        else:
            missing.append(key)
    return missing


def git_show(ref: str, path: str) -> str | None:
    done = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{path}"], capture_output=True, text=True,
                          check=False)
    return done.stdout if done.returncode == 0 else None


def previous_release() -> str | None:
    done = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--abbrev=0", "--match", "v*", "HEAD"],
                          capture_output=True, text=True, check=False)
    return done.stdout.strip() or None if done.returncode == 0 else None


def upstream_files(repository: str, ref: str, paths: list[str]) -> dict[str, str | None]:
    """The files at REF of the companion's upstream repository (a temporary clone)."""
    folder = Path(tempfile.mkdtemp(prefix="flow-companion-base-"))
    try:
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", repository, str(folder / "repo")],
                       capture_output=True, text=True, check=True, timeout=180)
        found = {}
        for path in paths:
            done = subprocess.run(["git", "-C", str(folder / "repo"), "show", f"{ref}:{path}"], capture_output=True,
                                  text=True, check=False)
            found[path] = done.stdout if done.returncode == 0 else None
        return found
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def ref_exists(ref: str) -> bool:
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                          capture_output=True, text=True, check=False).returncode == 0


def companion_additions(base_ref: str | None, baselines: dict[str, str] | None = None) -> tuple[str, str]:
    """FAIL on a removed line; NOT_RUN when a companion had nothing to compare with."""
    if base_ref is None:
        return "FAIL", "no previous release tag found; pass --base-ref <previous release>"
    if not ref_exists(base_ref):
        return "FAIL", f"base ref {base_ref!r} cannot be read; nothing was compared"
    problems, uncompared, compared = [], [], 0
    for name, entry in sync_companions.load_lock().items():
        olds = {relative: git_show(base_ref, f"skills/{name}/{relative}") for relative in entry["files"]}
        if all(old is None for old in olds.values()):  # new since the base: compare with its upstream
            ref = (baselines or {}).get(name)
            if not ref:
                uncompared.append(name)
                continue
            try:
                olds = upstream_files(entry["repository"], ref, list(entry["files"]))
            except (subprocess.SubprocessError, OSError) as exc:
                return "FAIL", f"{name}: upstream baseline {ref} cannot be read ({exc}); nothing was compared"
            if all(old is None for old in olds.values()):
                return "FAIL", f"{name}: upstream baseline {ref} holds none of the pinned files"
        for relative, old in olds.items():
            if old is None:
                continue
            compared += 1
            new = (ROOT / "skills" / name / relative).read_text(encoding="utf-8")
            for line in removed_lines(old, new)[:5]:
                problems.append(f"skills/{name}/{relative}: removed line: {line[:100]}")
    if problems:
        return "FAIL", "; ".join(problems)
    if uncompared:
        return "NOT_RUN", (f"{', '.join(uncompared)} is new since {base_ref}: nothing was compared; pass "
                           "--companion-baseline <name>=<upstream commit before the change>")
    return "PASS", f"additions only in {compared} file(s)"


def test_gate(modules: list[str]) -> tuple[str, str]:
    done = subprocess.run([sys.executable, "-m", "unittest", *modules], cwd=ROOT, capture_output=True, text=True,
                          check=False)
    tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or [""]
    return ("PASS" if done.returncode == 0 else "FAIL"), tail[0]


def behaviour(evidence: Path | None) -> tuple[str, str]:
    if evidence is None:
        return "NOT_RUN", "run a clean client session and record CLEAN_CLIENT_BEHAVIOUR: PASS"
    text = evidence.read_text(encoding="utf-8")
    passed = re.search(r"(?m)^CLEAN_CLIENT_BEHAVIOUR: PASS[ \t]*$", text)  # the verdict line alone, not a mention
    return ("PASS", str(evidence)) if passed else ("FAIL", f"{evidence} has no standalone PASS line")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-ref", help="baseline for the additions check (default: the latest v* release tag)")
    parser.add_argument("--companion-baseline", action="append", default=[], metavar="NAME=REF",
                        help="upstream commit to compare a companion with when it is new since the base ref")
    parser.add_argument("--behaviour-evidence", type=Path)
    parser.add_argument("--version", help="release version for the versions gate (default: v* tag on HEAD, "
                        "else package.json)")
    parser.add_argument("--release", action="store_true", help="NOT_RUN gates also fail")
    parser.add_argument("--skip-tests", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    results = []
    lock_problems = sync_companions.check(sync_companions.load_lock())
    results.append(("companion-lock", "FAIL" if lock_problems else "PASS", "; ".join(lock_problems) or "files match the lock"))
    baselines = dict(item.split("=", 1) for item in args.companion_baseline if "=" in item)
    results.append(("companion-additions", *companion_additions(args.base_ref or previous_release(), baselines)))
    for name, modules in TEST_GATES.items():
        results.append((name, *(("NOT_RUN", "skipped") if args.skip_tests else test_gate(modules))))
    results.append(("versions", *check_tool_packages.check_versions(args.version)))
    results.append(("packages", *check_tool_packages.check_packages()))
    results.append(("clean-client-behaviour", *behaviour(args.behaviour_evidence)))
    failed = False
    for name, status, detail in results:
        print(f"GATE {name}: {status} ({detail})")
        failed |= status == "FAIL" or (args.release and status == "NOT_RUN")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
