#!/usr/bin/env python3
"""Read, migrate and change the project's Flow configuration (`.nobrainer/flow.json`, v2).

Standard library only. Every write is atomic (temporary file, then rename) and never
replaces a file it cannot validate. The state folder lives in the main checkout, so a
linked worktree and the main checkout share one config and one task folder. Consents
never live in the repository: they live in a per-user store (see `consent_store`).
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCHEMA_VERSION = 2
DECISION_KEYS = ("provider", "mode", "model", "timeout_seconds", "max_calls_per_run")
ENUMS = {
    ("init", "state"): ("pending", "ready", "deferred"),
    ("wiki", "state"): ("pending", "connected", "declined"),
    ("wiki", "tidy", "mode"): ("off", "audit", "mechanical"),
    ("tracker", "mode"): ("files", "issues", "off"),
    ("pr", "open"): ("ask", "allowed", "off"),
    ("workers", "series"): ("reuse", "new"),
}
DEFAULT = {
    "schema_version": SCHEMA_VERSION,
    "init": {"state": "pending"},
    "project": {"id": None, "base_branch": None},
    "wiki": {"path": None, "state": "pending", "okf_version": "0.3",
             "tidy": {"mode": "audit", "interval_hours": 48}},
    "tracker": {"mode": "files", "priorities": False},
    # Merge when the DoD is met on the head commit (flow_merge.py); false turns it off here.
    # optional_checks: exact names of helper jobs that never hold a merge.
    "pr": {"open": "ask", "auto_merge": True, "optional_checks": []},
    # Flow's context policy: a 400k window by default, up to 600k for a large task set by the
    # launcher before the run, and compaction at a task boundary once above about 200k.
    "context": {"compact_after_task_tokens": 200_000, "safety_window_tokens": 400_000,
                "large_task_window_tokens": 600_000},
    "workers": {"series": "reuse", "max_parallel": 1},
    # The autopilot pushes each item to <branch_prefix><id>; a repository whose rules let only
    # some branches reach the base (for example release/*) sets a prefix that matches them.
    "autopilot": {"branch_prefix": "autopilot/"},
    # null until the user answers the optional-decisions question once (ask-once).
    "decisions": None,
    # Always empty here: consent records live in the user's store, never in the repo.
    "consents": {},
}
BRANCH_PREFIX = re.compile(r"[A-Za-z0-9][A-Za-z0-9_/-]{0,59}")
CONTEXT_KEYS = ("compact_after_task_tokens", "safety_window_tokens", "large_task_window_tokens")
SCOPES = ("issues", "priorities", "open_pr", "auto_merge", "wiki_write", "wiki_schedule", "routines",
          "push_base", "delete")


class ConfigError(ValueError):
    """The document is not a valid v2 configuration."""


def _git(cwd: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _common_dir(cwd: Path) -> Path | None:
    common = _git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common) if common else None


def tree_changes(cwd: Path) -> list[str]:
    """Changed, staged and untracked (not ignored) paths, without Flow's own .nobrainer/."""
    try:
        done = subprocess.run(["git", "-C", str(cwd), "status", "--porcelain", "--untracked-files=all"],
                              capture_output=True, text=True, check=False)
    except OSError:
        return []
    paths = [line[3:] for line in done.stdout.splitlines() if len(line) > 3] if done.returncode == 0 else []
    return [path for path in paths if not path.strip('"').startswith(".nobrainer/")]


def main_checkout(cwd: Path) -> Path:
    """The main checkout's root, also from inside a linked worktree; cwd outside Git."""
    common = _common_dir(cwd)
    if common is not None:
        if common.name == ".git":
            return common.parent
        configured = _git(common, "config", "--get", "core.worktree")
        if configured:
            return (common / configured).resolve()
    top = _git(cwd, "rev-parse", "--show-toplevel")
    return Path(top) if top else cwd.resolve()


def state_dir(cwd: Path) -> Path:
    """`.nobrainer/` in the main checkout; with a separate Git directory that a linked
    worktree cannot trace back to its main checkout, `nobrainer/` inside that Git
    directory, the one place every worktree resolves the same way."""
    common = _common_dir(cwd)
    if common is not None and common.name != ".git" and not _git(common, "config", "--get", "core.worktree"):
        return common / "nobrainer"
    return main_checkout(cwd) / ".nobrainer"


def config_path(cwd: Path) -> Path:
    return state_dir(cwd) / "flow.json"


def exclude_state(cwd: Path) -> str:
    """Keep `.nobrainer/` out of Git through the shared `info/exclude`; idempotent."""
    common = _git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return "NOT_A_GIT_REPOSITORY"
    exclude = Path(common) / "info" / "exclude"
    text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    if any(line.strip() in (".nobrainer/", "/.nobrainer/", ".nobrainer") for line in text.splitlines()):
        return "ALREADY_EXCLUDED"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(exclude, text + ("" if not text or text.endswith("\n") else "\n") + "/.nobrainer/\n")
    return "EXCLUDED"


def _check_enum(value: dict, path: tuple[str, ...], errors: list[str]) -> None:
    node = value
    for key in path:
        node = node[key]
    if node not in ENUMS[path]:
        errors.append(f"{'.'.join(path)} must be one of {', '.join(ENUMS[path])}")


def _check_keys(value, template: dict, where: str, errors: list[str]) -> None:
    if not isinstance(value, dict):
        errors.append(f"{where or 'document'} must be an object")
        return
    missing, unknown = set(template) - set(value), set(value) - set(template)
    if missing:
        errors.append(f"{where or 'document'}: missing {', '.join(sorted(missing))}")
    if unknown:
        errors.append(f"{where or 'document'}: unknown {', '.join(sorted(unknown))}")
    for key, sub in template.items():
        if isinstance(sub, dict) and sub and key in value:
            _check_keys(value[key], sub, f"{where}.{key}".strip("."), errors)


def _optional_text(value) -> bool:
    return value is None or (isinstance(value, str) and 0 < len(value) <= 400 and value.isprintable())


def _tokens(value) -> bool:
    return value is None or (type(value) is int and 100_000 <= value <= 1_000_000)


def validate_decisions(value) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import decision_config  # noqa: PLC0415 - sibling helper, loaded on demand

    profile = {"schema_version": 1, **value} if isinstance(value, dict) else value
    if not isinstance(value, dict) or set(value) != set(DECISION_KEYS):
        raise ConfigError("decisions must hold exactly " + ", ".join(DECISION_KEYS))
    try:
        decision_config.validate(profile)
    except ValueError as exc:
        raise ConfigError(f"decisions: {exc}") from None


def validate(value) -> dict:
    """Return VALUE when it is a valid v2 document; raise ConfigError otherwise."""
    if not isinstance(value, dict):
        raise ConfigError("document must be an object")
    if value.get("schema_version") != SCHEMA_VERSION or type(value.get("schema_version")) is not int:
        raise ConfigError(f"unsupported schema_version {value.get('schema_version')!r}")
    errors: list[str] = []
    _check_keys(value, DEFAULT, "", errors)
    if errors:
        raise ConfigError("; ".join(errors))
    for path in ENUMS:
        _check_enum(value, path, errors)
    if not all(_optional_text(value["project"][k]) for k in ("id", "base_branch")):
        errors.append("project.id and project.base_branch must be null or one line of text")
    if not _optional_text(value["wiki"]["path"]) or not isinstance(value["wiki"]["okf_version"], str):
        errors.append("wiki.path must be null or one line of text; wiki.okf_version a string")
    hours = value["wiki"]["tidy"]["interval_hours"]
    if type(hours) is not int or not 1 <= hours <= 24 * 30:
        errors.append("wiki.tidy.interval_hours must be an integer from 1 to 720")
    for key in ("priorities",):
        if type(value["tracker"][key]) is not bool:
            errors.append(f"tracker.{key} must be true or false")
    if type(value["pr"]["auto_merge"]) is not bool:
        errors.append("pr.auto_merge must be true or false")
    names = value["pr"]["optional_checks"]
    if not isinstance(names, list) or not all(name is not None and _optional_text(name) for name in names):
        errors.append("pr.optional_checks must be a list of check names")
    if value["tracker"]["priorities"] and value["tracker"]["mode"] != "issues":
        errors.append("tracker.priorities needs tracker.mode issues")
    context = value["context"]
    if not all(_tokens(context[k]) for k in context):
        errors.append("context values must be null (host policy) or integers from 100000 to 1000000")
    else:
        compact, window, large = (context[k] for k in CONTEXT_KEYS)
        if None not in (compact, window) and compact >= window:
            errors.append("context.compact_after_task_tokens must be below context.safety_window_tokens")
        if None not in (window, large) and large < window:
            errors.append("context.large_task_window_tokens must not be below context.safety_window_tokens")
    workers = value["workers"]["max_parallel"]
    if type(workers) is not int or not 1 <= workers <= 16:
        errors.append("workers.max_parallel must be an integer from 1 to 16")
    prefix = value["autopilot"]["branch_prefix"]
    if not isinstance(prefix, str) or not BRANCH_PREFIX.fullmatch(prefix) or "//" in prefix:
        errors.append("autopilot.branch_prefix must start with a letter or digit and hold up to 60 "
                      "letters, digits, '_', '-' or single '/'")
    if value["consents"] != {}:
        errors.append("consents must stay empty here; consent records live in the user's consent store")
    if errors:
        raise ConfigError("; ".join(errors))
    if value["decisions"] is not None:
        validate_decisions(value["decisions"])
    return value


def migrate(document: dict) -> dict:
    """A v2 document from a valid v1 decisions profile (schema_version 1)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import decision_config  # noqa: PLC0415

    decision_config.validate(document)
    result = copy.deepcopy(DEFAULT)
    # The v1 file existed, so the decisions question was already answered: keep ask-once.
    result["decisions"] = {key: document[key] for key in DECISION_KEYS}
    return validate(result)


def write_atomic(path: Path, text: str | bytes) -> None:
    """Replace PATH atomically; bytes are written exactly as given."""
    if path.is_symlink():
        raise ConfigError(f"refusing to replace a symbolic link: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with (os.fdopen(fd, "wb") if isinstance(text, bytes) else os.fdopen(fd, "w", encoding="utf-8")) as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def dump(value: dict) -> str:
    return json.dumps(value, indent=2) + "\n"


def load(path: Path) -> tuple[str, dict | None]:
    """(status, document). Status: MISSING, V1, V2 or INVALID. Never writes."""
    if not path.exists():
        return "MISSING", None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "INVALID", None
    if isinstance(raw, dict) and raw.get("schema_version") == 1:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import decision_config  # noqa: PLC0415

        try:
            return "V1", decision_config.validate(raw)
        except (ValueError, TypeError):
            return "INVALID", None
    if isinstance(raw, dict) and isinstance(raw.get("context"), dict):
        # Early v2 files predate the large-task window: read them as the host policy (null).
        raw["context"].setdefault("large_task_window_tokens", None)
    if isinstance(raw, dict) and raw.get("schema_version") == SCHEMA_VERSION:
        # Files written before the autopilot section keep the default branch prefix.
        raw.setdefault("autopilot", copy.deepcopy(DEFAULT["autopilot"]))
        if isinstance(raw.get("pr"), dict):  # written before the list existed: every check counts
            raw["pr"].setdefault("optional_checks", [])
    try:
        return "V2", validate(raw)
    except ConfigError:
        return "INVALID", None


def backup_v1(path: Path) -> None:
    """Keep the original v1 bytes as `flow.json.v1` before anything replaces them."""
    backup = path.with_name(path.name + ".v1")
    if not backup.exists():
        write_atomic(backup, path.read_bytes())  # the original bytes, line endings included


def migrate_file(path: Path) -> str:
    """Upgrade a v1 file in place, keeping a byte copy beside it; idempotent."""
    status, document = load(path)
    if status != "V1":
        return {"MISSING": "NO_CONFIG", "V2": "ALREADY_V2", "INVALID": "INVALID_UNCHANGED"}[status]
    try:
        upgraded = migrate(document)
    except ValueError:
        return "INVALID_UNCHANGED"
    backup_v1(path)
    write_atomic(path, dump(upgraded))
    return "MIGRATED"


def set_values(path: Path, assignments: list[str], write: bool = True) -> dict:
    """Apply `dotted.key=json` assignments to the current (or default) document; with
    WRITE false, only check that they would give a valid document."""
    status, document = load(path)
    if status == "INVALID":
        raise ConfigError("the current file is not valid; it was left unchanged")
    upgrading = status == "V1"
    if upgrading:
        document = migrate(document)
    value = copy.deepcopy(document if document is not None else DEFAULT)
    for assignment in assignments:
        key, sep, raw = assignment.partition("=")
        if not sep or key.split(".")[0] in ("schema_version", "consents"):
            raise ConfigError(f"cannot set {key!r}")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = raw
        node = value
        parts = key.split(".")
        for part in parts[:-1]:
            if not isinstance(node, dict) or part not in node:
                raise ConfigError(f"unknown key {key!r}")
            node = node[part]
        if not isinstance(node, dict) or parts[-1] not in node:
            raise ConfigError(f"unknown key {key!r}")
        node[parts[-1]] = parsed
    validated = validate(value)
    if not write:
        return value
    if upgrading:
        backup_v1(path)
    write_atomic(path, dump(validated))
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="project directory (default: current)")
    parser.add_argument("--config", type=Path, help="config file (default: <main checkout>/.nobrainer/flow.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="print the validated document; never writes")
    sub.add_parser("paths", help="print the state folder, config, task folder and consent store")
    sub.add_parser("migrate", help="upgrade a v1 file to v2 atomically; idempotent")
    sub.add_parser("exclude", help="add /.nobrainer/ to the shared .git/info/exclude")
    setter = sub.add_parser("set", help="change values, e.g. tracker.mode=issues")
    setter.add_argument("assignments", nargs="+")
    args = parser.parse_args(argv)
    path = args.config or config_path(args.cwd)
    try:
        if args.command == "show":
            status, document = load(path)
            print(json.dumps({"status": status, "path": str(path), "config": document or DEFAULT}, indent=2))
            return 0 if status != "INVALID" else 2
        if args.command == "paths":
            import consent_store  # noqa: PLC0415

            root = state_dir(args.cwd)
            print(json.dumps({"state_dir": str(root), "config": str(path), "tasks": str(root / "tasks"),
                              "consent_store": str(consent_store.store_dir())}, indent=2))
            return 0
        if args.command == "migrate":
            result = migrate_file(path)
            print(result)
            return 2 if result == "INVALID_UNCHANGED" else 0
        if args.command == "exclude":
            print(exclude_state(args.cwd))
            return 0
        set_values(path, args.assignments)
        print(f"SAVED: {path}")
        return 0
    except (ConfigError, OSError) as exc:
        print(f"CONFIG_NOT_SAVED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
