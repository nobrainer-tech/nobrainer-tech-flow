#!/usr/bin/env python3
"""Release checks for the tool packages: every version matches the release, every package ships.

- `versions`: each plugin, extension, marketplace and package version (the sources
  `validate_skills.py` collects) equals the release version: `--version`, else the
  `v*` tag on HEAD, else `package.json`.
- `packages`: every file a tool needs from a channel Flow ships is in that build:
  the npm package (`npm pack --dry-run`, or the `files` list when npm is missing), the
  plugin ZIP (`build_plugin.py`, built in a temporary folder) and, for tools that
  install from this repository, the tracked tree. Every adapter manifest ships too.

Standard library only. Exit 1 when a check fails. `check_release_gates.py` runs both.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

# What each tool needs, per channel Flow claims for it (docs/INSTALL.md, docs/COMPATIBILITY.md).
TOOL_PACKAGES = {
    "claude-code": {"npm": [".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                            "hooks/claude-hooks.json", "hooks/session-start"],
                    "zip": [".claude-plugin/plugin.json"]},
    "codex": {"npm": [".codex-plugin/plugin.json", ".agents/plugins/marketplace.json"],
              "zip": [".codex-plugin/plugin.json", ".mcp.json"]},
    "opencode": {"npm": [".opencode/plugins/nobrainer-tech-skills.js", "adapters/bootstrap.md"]},
    "pi": {"npm": [".pi/extensions/nobrainer-tech-skills.js"]},
    "gemini": {"npm": ["gemini-extension.json", "GEMINI.md"]},
    "cursor": {"repository": [".cursor-plugin/plugin.json", "hooks/hooks-cursor.json"]},
    "kimi": {"repository": [".kimi-plugin/plugin.json"]},
    "copilot": {"npm": ["bin/nobrainer-tech-flow.mjs", "scripts/install.py", "scripts/install_skills.py"]},
    "dsh": {"repository": ["scripts/install_skills.py", "adapters/dsh/manifest.json",
                           "skills/nobrainer-tech-flow/SKILL.md"]},
    "generic": {"npm": ["skills/nobrainer-tech-flow/SKILL.md", "skills/can-do/SKILL.md"],
                "zip": ["plugin.json", "mcp.json", "skills/nobrainer-tech-flow/SKILL.md", "skills/can-do/SKILL.md"]},
}


def collect_versions() -> tuple[dict[str, str], list[str]]:
    import validate_skills  # noqa: PLC0415 - one list of version sources

    versions, errors = {}, []
    for path in validate_skills.VERSION_PATHS:
        try:
            versions[str(path.relative_to(ROOT))] = json.loads(path.read_text(encoding="utf-8"))["version"]
        except (OSError, ValueError, KeyError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")
    try:
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        versions[".claude-plugin/marketplace.json"] = market["plugins"][0]["version"]
    except (OSError, ValueError, KeyError, IndexError) as exc:
        errors.append(f".claude-plugin/marketplace.json: {exc}")
    more, problems = validate_skills.release_version_sources(ROOT)
    versions.update(more)
    return versions, errors + problems


def release_version(explicit: str | None) -> str:
    if explicit:
        return explicit.removeprefix("v")
    done = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--exact-match", "--match", "v*", "HEAD"],
                          capture_output=True, text=True, check=False)
    if done.returncode == 0 and done.stdout.strip():
        return done.stdout.strip().removeprefix("v")
    return json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]


def check_versions(explicit: str | None) -> tuple[str, str]:
    expected = release_version(explicit)
    versions, errors = collect_versions()
    wrong = [f"{name} has {value}" for name, value in sorted(versions.items()) if value != expected]
    if errors or wrong:
        return "FAIL", f"release {expected}: " + "; ".join(errors + wrong)
    return "PASS", f"{len(versions)} sources at {expected}"


def tracked_files() -> set[str]:
    done = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=False)
    if done.returncode == 0 and done.stdout.strip():
        return set(done.stdout.splitlines())
    return {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts}


def npm_files() -> tuple[set[str], str]:
    """The npm package's file list: `npm pack --dry-run`, else (only without npm) the
    `files` patterns. An npm that fails gives no evidence, so it raises."""
    npm = shutil.which("npm")
    if npm:
        done = subprocess.run([npm, "pack", "--dry-run", "--json", "--ignore-scripts"], cwd=ROOT,
                              capture_output=True, text=True, check=False)
        try:
            return {entry["path"] for entry in json.loads(done.stdout)[0]["files"]}, "npm pack --dry-run"
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            detail = (done.stderr or done.stdout).strip().splitlines()[-1:] or [str(exc)]
            raise RuntimeError(f"npm pack --dry-run failed (exit {done.returncode}): {detail[0][:200]}") from exc
    patterns = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["files"]
    files = {"package.json"}
    for name in tracked_files():
        for pattern in patterns:
            if (pattern.endswith("/") and name.startswith(pattern)) or fnmatch.fnmatch(name, pattern):
                files.add(name)
    return files, "package.json files"


def zip_files() -> set[str]:
    import build_plugin  # noqa: PLC0415

    folder = Path(tempfile.mkdtemp(prefix="flow-zip-"))
    try:
        output = folder / "plugin.zip"
        with contextlib.redirect_stdout(io.StringIO()):  # the builder's own summary line
            build_plugin.build(output)
        with zipfile.ZipFile(output) as archive:
            return set(archive.namelist())
    finally:
        shutil.rmtree(folder)


def npm_entry_files() -> list[str]:
    """The npm `bin` files and every `scripts/*.py` they start: what `npx` runs first."""
    import re  # noqa: PLC0415

    entries = set(json.loads((ROOT / "package.json").read_text(encoding="utf-8")).get("bin", {}).values())
    for entry in list(entries):
        text = (ROOT / entry).read_text(encoding="utf-8")
        entries.update(re.findall(r"['\"](scripts/[\w./-]+\.py)['\"]", text))
    return sorted(entries)


def portfolio() -> list[str]:
    """Every skill Flow ships: the suite and its companions, as validate_skills.py lists them."""
    import validate_skills  # noqa: PLC0415

    return sorted(validate_skills.ACTIVE | validate_skills.COMPANIONS)


def check_packages() -> tuple[str, str]:
    try:
        npm, how = npm_files()
    except RuntimeError as exc:
        return "FAIL", str(exc)
    builds = {"npm": npm, "zip": zip_files(), "repository": tracked_files()}
    missing = [f"skills/{name}/SKILL.md not in the {channel} build" for name in portfolio()
               for channel in ("npm", "zip") if f"skills/{name}/SKILL.md" not in builds[channel]]
    missing += [f"npm: {path} not in the npm build" for path in npm_entry_files() if path not in builds["npm"]]
    for tool, channels in TOOL_PACKAGES.items():
        for channel, paths in channels.items():
            missing += [f"{tool}: {path} not in the {channel} build" for path in paths if path not in builds[channel]]
    for manifest in sorted((ROOT / "adapters").glob("*/manifest.json")):
        name = manifest.relative_to(ROOT).as_posix()
        missing += [f"{name} not in the {channel} build" for channel in ("npm", "zip") if name not in builds[channel]]
    tools = {path.parent.name for path in (ROOT / "adapters").glob("*/manifest.json")}
    missing += [f"{tool}: an adapter without a package entry here" for tool in sorted(tools - set(TOOL_PACKAGES))]
    if missing:
        return "FAIL", "; ".join(missing[:8])
    return "PASS", (f"{len(TOOL_PACKAGES)} tools and {len(portfolio())} skills in npm ({how}), the plugin ZIP "
                    "and the repository")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="the release version (default: the v* tag on HEAD, else package.json)")
    args = parser.parse_args(argv)
    failed = False
    for name, (status, detail) in (("versions", check_versions(args.version)), ("packages", check_packages())):
        print(f"GATE {name}: {status} ({detail})")
        failed |= status == "FAIL"
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
