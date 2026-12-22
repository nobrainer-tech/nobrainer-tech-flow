"""Where the user registered role packs that live outside Flow's own skills folder.

A pack may sit in another plugin's folder or in the project's own `.nobrainer/`, where no
scan finds it. `flow_packs.py add` records its folder in `packs.json` in the user's consent
store, for one project or for all. The repository can never register a pack: a commit could
otherwise add its own checks and prompts to every clone.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from consent_store import store_dir  # noqa: E402
from flow_config import main_checkout, write_atomic  # noqa: E402
from flow_lock import held  # noqa: E402


def file() -> Path:
    return store_dir() / "packs.json"


def read() -> list[dict]:
    """Every registration: {"path": folder, "project": main checkout or None for all projects}."""
    try:
        entries = json.loads(file().read_text(encoding="utf-8"))["packs"]
        return [{"path": str(entry["path"]), "project": entry["project"]} for entry in entries]
    except FileNotFoundError:
        return []


def project_key(cwd: Path) -> str:
    return str(main_checkout(cwd).resolve())


def folders(cwd: Path) -> list[Path]:
    """The registered folders that apply in the project of CWD, those of all projects included."""
    entries = read()
    here = project_key(cwd) if any(entry["project"] for entry in entries) else None
    return [Path(entry["path"]) for entry in entries if entry["project"] in (None, here)]


def change(folder_name: str, project: str | None, add: Path | None) -> int:
    """Replace the registration of FOLDER_NAME for PROJECT by ADD, or only drop it. The count dropped."""
    file().parent.mkdir(parents=True, exist_ok=True)
    with held(file().with_suffix(".lock")):
        entries = read()
        kept = [entry for entry in entries
                if entry["project"] != project or Path(entry["path"]).name != folder_name]
        if add is not None:
            kept.append({"path": str(add), "project": project})
        write_atomic(file(), json.dumps({"packs": kept}, indent=2) + "\n")
    return len(entries) - len(kept) + (add is not None)
