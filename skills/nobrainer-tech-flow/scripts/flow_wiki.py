"""Where a project's wiki lives: detection order, the three places to put a new one, the skeleton.

A wiki holds knowledge that outlives one repository, so Flow suggests places outside it:
`home` (one wiki for every project, `~/wiki`, the default) or `beside` (next to the
repository, `<parent>/<repo>-wiki`). `custom` is any folder the user names, inside the
repository too; then its files become part of the repository and its commits, and
Flow says so once. Nothing here refuses a path. Used by flow_init.py.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_config  # noqa: E402

LOCATIONS = ("home", "beside", "custom")
IN_REPO_NOTE = ("note: this wiki is inside the repository, so its files become part of the repository "
                "and its commits")
OKF_VERSION = "0.3"


def location_path(location: str, checkout: Path, custom: str | None = None) -> Path | None:
    """The folder a new wiki gets for LOCATION; None for `custom` without a path."""
    if location == "home":
        return Path.home() / "wiki"
    if location == "beside":
        return checkout.parent / f"{checkout.name}-wiki"
    return (checkout / Path(custom).expanduser()).resolve() if custom else None


def inside_repo(path: Path, checkout: Path) -> bool:
    real, repo = Path(os.path.realpath(path)), Path(os.path.realpath(checkout))
    return real == repo or repo in real.parents


def is_wiki(path: Path) -> bool:
    return path.is_dir() and ((path / "WIKI.md").is_file() or (path / "index.md").is_file())


def detect(cwd: Path, explicit: str | None = None) -> list[dict]:
    """Candidates in the detection order: the user's path, the saved path, the project
    instructions, beside the repository, the home wiki, configured roots, and last an
    existing wiki inside the repository (never dropped, never suggested for a new one)."""
    checkout = flow_config.main_checkout(cwd)
    candidates: list[tuple[str, Path]] = []
    if explicit:
        candidates.append(("user path", (cwd / Path(explicit).expanduser()).resolve()))
    status, document = flow_config.load(flow_config.config_path(cwd))
    if status == "V2" and document["wiki"]["path"]:
        candidates.append(("saved wiki.path", (checkout / Path(document["wiki"]["path"]).expanduser()).resolve()))
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = checkout / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r"`([^`\n]+?)/WIKI\.md`|Knowledge root: `([^`\n]+)`", text):
                found = Path(match.group(1) or match.group(2)).expanduser()
                candidates.append((f"project instructions ({name})", (checkout / found).resolve()))
    candidates.append(("beside the repository", location_path("beside", checkout)))
    candidates.append(("home wiki", location_path("home", checkout)))
    for root in filter(None, os.environ.get("NOBRAINER_WIKI_ROOTS", "").split(os.pathsep)):
        candidates.append(("configured root", Path(root).expanduser().resolve()))
    for relative in ("", "docs/wiki", "wiki"):
        folder = checkout / relative if relative else checkout
        if (folder / "WIKI.md").is_file() or (relative and (folder / "index.md").is_file()):
            candidates.append((f"inside the repository ({relative or 'root'})", folder))
    found, seen = [], set()
    for source, path in candidates:
        key = os.path.realpath(path)
        if key in seen:
            continue
        seen.add(key)
        found.append({"source": source, "path": str(path), "exists": is_wiki(path),
                      "inside_repo": inside_repo(path, checkout)})
    return found


def skeleton(today: date | None = None) -> dict[str, str]:
    """The smallest OKF v0.3 wiki: rules, index, log and the two content folders."""
    day = (today or date.today()).isoformat()
    return {
        "WIKI.md": ("# Wiki rules\n\nThis wiki follows the Open Knowledge Format (OKF) v0.3. Curated pages go in\n"
                    "`pages/`, raw captures with their source in `sources/`. `index.md` lists the pages;\n"
                    "`log.md` records each meaningful change, newest date first. No secrets.\n"),
        "index.md": f"---\nokf_version: \"{OKF_VERSION}\"\n---\n\n# Pages\n",
        "log.md": f"# Wiki update log\n\n## {day}\n* **Creation**: Wiki created by Flow setup.\n",
        "pages/.gitkeep": "",
        "sources/.gitkeep": "",
    }


def check_target(root: Path) -> None:
    """Raise when ROOT holds other files: a new wiki goes only into an empty or new folder."""
    if not is_wiki(root) and root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError(f"{root} already holds other files; choose an empty or new folder")


def create(root: Path) -> list[str]:
    """Create the skeleton at ROOT and read it back. An existing wiki is left as it is; a
    folder that holds other files is not written into."""
    if is_wiki(root):
        return []
    check_target(root)
    files = skeleton()
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{root.name}.flow-new-", dir=root.parent))  # one filesystem
    mask = os.umask(0)
    os.umask(mask)
    os.chmod(staging, 0o777 & ~mask)  # a normal folder once renamed, not mkdtemp's private 0700
    try:
        for name, text in files.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        missing = [name for name, text in files.items() if (staging / name).read_text(encoding="utf-8") != text]
        if missing or not is_wiki(staging):
            raise ValueError(f"read-back failed for {', '.join(missing) or 'the wiki'}")
        if root.exists():
            root.rmdir()  # empty, as check_target confirmed
        staging.rename(root)  # all of it appears at once, or nothing does
    finally:
        shutil.rmtree(staging, ignore_errors=True)  # only the staging folder this call made
    return sorted(files)
