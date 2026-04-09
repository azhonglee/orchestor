from __future__ import annotations

import os
import subprocess
from pathlib import Path


def planning_root(project_root: str | Path) -> Path:
    return Path(project_root) / ".planning"


def planning_dir(project_root: str | Path, ws: str | None = None) -> Path:
    workstream = ws if ws is not None else os.environ.get("ORCHESTRATOR_WORKSTREAM")
    if not workstream:
        return planning_root(project_root)

    return planning_root(project_root) / "workstreams" / workstream


def planning_paths(project_root: str | Path, ws: str | None = None) -> dict[str, Path]:
    base = planning_dir(project_root, ws)
    root = planning_root(project_root)
    return {
        "planning": base,
        "state": base / "STATE.md",
        "roadmap": base / "ROADMAP.md",
        "project": root / "PROJECT.md",
        "config": root / "config.json",
        "phases": base / "phases",
        "requirements": base / "REQUIREMENTS.md",
    }


def to_posix_path(path: str | Path) -> str:
    return Path(path).as_posix()


def is_git_ignored(project_root: str | Path, target_path: str | Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--no-index", "--", str(target_path)],
            cwd=Path(project_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False

    return result.returncode == 0


def resolve_worktree_root(cwd: str | Path) -> Path:
    current = Path(cwd).resolve()
    if planning_root(current).exists():
        return current

    git_dir = _git_string(current, ["rev-parse", "--git-dir"])
    common_dir = _git_string(current, ["rev-parse", "--git-common-dir"])
    if git_dir is None or common_dir is None:
        return current

    git_dir_resolved = (current / git_dir).resolve()
    common_dir_resolved = (current / common_dir).resolve()
    if git_dir_resolved != common_dir_resolved:
        return common_dir_resolved.parent

    return current


def find_project_root(start_dir: str | Path) -> Path:
    resolved = Path(start_dir).resolve()
    if planning_root(resolved).is_dir():
        return resolved

    filesystem_root = resolved.anchor
    home_dir = Path.home().resolve()
    current = resolved

    while str(current) != filesystem_root:
        parent = current.parent
        if parent == current or parent == home_dir:
            break

        parent_planning = planning_root(parent)
        if parent_planning.is_dir() and _is_inside_git_repo(resolved, parent):
            return parent

        current = parent

    return resolved


def get_active_workstream(project_root: str | Path) -> str | None:
    file_path = planning_root(project_root) / "active-workstream"
    try:
        name = file_path.read_text(encoding="utf-8").strip()
    except OSError:
        return None

    if not name or not _is_valid_workstream_name(name):
        return None

    if not (planning_root(project_root) / "workstreams" / name).exists():
        return None

    return name


def _git_string(cwd: Path, args: list[str]) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None

    if result.returncode != 0:
        return None

    return result.stdout.strip()


def _is_inside_git_repo(start_dir: Path, candidate_parent: Path) -> bool:
    current = start_dir
    while True:
        if (current / ".git").exists():
            return True
        if current == candidate_parent or current.parent == current:
            return False
        current = current.parent


def _is_valid_workstream_name(name: str) -> bool:
    return all(character.isalnum() or character in {"-", "_"} for character in name)
