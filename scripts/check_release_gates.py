#!/usr/bin/env python3
"""Release gates that run before a tag: companion pin, can-do additions, config and tools.

Gates (each prints `GATE <name>: PASS|FAIL|NOT_RUN`):

- `companion-lock`: the copied companion files match `scripts/companions.json`.
- `companion-additions`: compared with `--base-ref` (default: the latest `v*` release
  tag; an unreadable ref fails), the pinned
  `can-do` files only gained lines. A removed line passes only when the same line
  still appears elsewhere in the new file (moved, such as the priority header).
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
import subprocess
import sys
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


def companion_additions(base_ref: str | None) -> tuple[str, str]:
    if base_ref is None:
        return "FAIL", "no previous release tag found; pass --base-ref <previous release>"
    verified = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"],
                              capture_output=True, text=True, check=False)
    if verified.returncode != 0:
        return "FAIL", f"base ref {base_ref!r} cannot be read; nothing was compared"
    problems = []
    for name, entry in sync_companions.load_lock().items():
        for relative in entry["files"]:
            path = f"skills/{name}/{relative}"
            old = git_show(base_ref, path)
            if old is None:
                continue  # new companion or file: nothing to compare
            new = (ROOT / path).read_text(encoding="utf-8")
            for line in removed_lines(old, new)[:5]:
                problems.append(f"{path}: removed line: {line[:100]}")
    return ("FAIL", "; ".join(problems)) if problems else ("PASS", f"additions only against {base_ref}")


def test_gate(modules: list[str]) -> tuple[str, str]:
    done = subprocess.run([sys.executable, "-m", "unittest", *modules], cwd=ROOT, capture_output=True, text=True,
                          check=False)
    tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or [""]
    return ("PASS" if done.returncode == 0 else "FAIL"), tail[0]


def behaviour(evidence: Path | None) -> tuple[str, str]:
    if evidence is None:
        return "NOT_RUN", "run a clean client session and record CLEAN_CLIENT_BEHAVIOUR: PASS"
    text = evidence.read_text(encoding="utf-8")
    return ("PASS", str(evidence)) if "CLEAN_CLIENT_BEHAVIOUR: PASS" in text else ("FAIL", f"{evidence} has no PASS line")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-ref", help="baseline for the additions check (default: the latest v* release tag)")
    parser.add_argument("--behaviour-evidence", type=Path)
    parser.add_argument("--version", help="release version for the versions gate (default: v* tag on HEAD, "
                        "else package.json)")
    parser.add_argument("--release", action="store_true", help="NOT_RUN gates also fail")
    parser.add_argument("--skip-tests", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    results = []
    lock_problems = sync_companions.check(sync_companions.load_lock())
    results.append(("companion-lock", "FAIL" if lock_problems else "PASS", "; ".join(lock_problems) or "files match the lock"))
    results.append(("companion-additions", *companion_additions(args.base_ref or previous_release())))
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
