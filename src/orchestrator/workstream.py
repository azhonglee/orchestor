from __future__ import annotations

import os
import re
from functools import cmp_to_key
from pathlib import Path
from typing import Any


WORKSTREAM_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")


def to_posix_path(path: str | Path) -> str:
    return Path(path).as_posix()


def planning_root(project_root: str | Path) -> Path:
    return Path(project_root) / ".planning"


def planning_dir(project_root: str | Path, ws: str | None = None) -> Path:
    if ws is None:
        ws = os.environ.get("ORCHESTRATOR_WORKSTREAM") or None
    if not ws:
        return planning_root(project_root)
    return planning_root(project_root) / "workstreams" / ws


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


def get_active_workstream(project_root: str | Path) -> str | None:
    file_path = planning_root(project_root) / "active-workstream"
    try:
        name = file_path.read_text().strip()
    except OSError:
        return None

    if not name or not WORKSTREAM_NAME_PATTERN.match(name):
        return None

    if not (planning_root(project_root) / "workstreams" / name).exists():
        return None

    return name


def set_active_workstream(project_root: str | Path, name: str | None) -> None:
    file_path = planning_root(project_root) / "active-workstream"
    if not name:
        try:
            file_path.unlink()
        except OSError:
            pass
        return

    if not WORKSTREAM_NAME_PATTERN.match(name):
        raise ValueError(
            "Invalid workstream name: must be alphanumeric, hyphens, and underscores only"
        )

    file_path.write_text(f"{name}\n")


def escape_regex(value: Any) -> str:
    return re.escape(str(value))


def normalize_phase_name(phase: Any) -> str:
    text = str(phase)
    match = re.match(r"^(\d+)([A-Z])?((?:\.\d+)*)", text, re.I)
    if match:
        padded = match.group(1).zfill(2)
        letter = match.group(2).upper() if match.group(2) else ""
        decimal = match.group(3) or ""
        return f"{padded}{letter}{decimal}"
    return text


def compare_phase_num(a: Any, b: Any) -> int:
    pa = re.match(r"^(\d+)([A-Z])?((?:\.\d+)*)", str(a), re.I)
    pb = re.match(r"^(\d+)([A-Z])?((?:\.\d+)*)", str(b), re.I)
    if not pa or not pb:
        left = str(a)
        right = str(b)
        return (left > right) - (left < right)

    int_diff = int(pa.group(1)) - int(pb.group(1))
    if int_diff:
        return int_diff

    la = (pa.group(2) or "").upper()
    lb = (pb.group(2) or "").upper()
    if la != lb:
        if not la:
            return -1
        if not lb:
            return 1
        return -1 if la < lb else 1

    a_dec_parts = [int(part) for part in pa.group(3)[1:].split(".")] if pa.group(3) else []
    b_dec_parts = [int(part) for part in pb.group(3)[1:].split(".")] if pb.group(3) else []
    max_len = max(len(a_dec_parts), len(b_dec_parts))
    if not a_dec_parts and b_dec_parts:
        return -1
    if not b_dec_parts and a_dec_parts:
        return 1
    for index in range(max_len):
        av = a_dec_parts[index] if index < len(a_dec_parts) else 0
        bv = b_dec_parts[index] if index < len(b_dec_parts) else 0
        if av != bv:
            return av - bv
    return 0


def read_subdirectories(dir_path: str | Path, sort: bool = False) -> list[str]:
    try:
        dirs = [entry.name for entry in Path(dir_path).iterdir() if entry.is_dir()]
    except OSError:
        return []
    if sort:
        dirs.sort(key=cmp_to_key(compare_phase_num))
    return dirs


def strip_shipped_milestones(content: str) -> str:
    return re.sub(r"<details>[\s\S]*?</details>", "", content, flags=re.I)


def extract_current_milestone(
    content: str,
    project_root: str | Path | None = None,
    ws: str | None = None,
) -> str:
    if project_root is None:
        return strip_shipped_milestones(content)

    version = None
    state_path = planning_paths(project_root, ws)["state"]
    try:
        if state_path.exists():
            state_raw = state_path.read_text()
            match = re.search(r"^milestone:\s*(.+)$", state_raw, re.M)
            if match:
                version = match.group(1).strip()
    except OSError:
        pass

    if not version:
        in_progress_match = re.search(r"🚧\s*\*\*v(\d+\.\d+)\s", content)
        if in_progress_match:
            version = f"v{in_progress_match.group(1)}"

    if not version:
        return strip_shipped_milestones(content)

    escaped_version = escape_regex(version)
    section_match = re.search(
        rf"(^#{{1,3}}\s+.*{escaped_version}[^\n]*)",
        content,
        re.I | re.M,
    )
    if not section_match:
        return strip_shipped_milestones(content)

    section_start = section_match.start()
    heading_match = re.match(r"^(#{1,3})\s", section_match.group(1))
    heading_level = len(heading_match.group(1)) if heading_match else 1
    rest_content = content[section_start + len(section_match.group(0)) :]
    next_match = re.search(
        rf"^#{{1,{heading_level}}}\s+(?:.*v\d+\.\d+|✅|📋|🚧)",
        rest_content,
        re.I | re.M,
    )

    if next_match:
        section_end = section_start + len(section_match.group(0)) + next_match.start()
    else:
        section_end = len(content)

    before_milestones = content[:section_start]
    current_section = content[section_start:section_end]
    preamble = strip_shipped_milestones(before_milestones)
    return preamble + current_section


def replace_in_current_milestone(content: str, pattern: re.Pattern[str], replacement: str) -> str:
    last_details_close = content.rfind("</details>")
    if last_details_close == -1:
        return pattern.sub(replacement, content)

    offset = last_details_close + len("</details>")
    before = content[:offset]
    after = content[offset:]
    return before + pattern.sub(replacement, after)


def _phase_sort_key(value: str) -> tuple[int, int, tuple[int, ...], str]:
    match = re.match(r"^(\d+)([A-Z])?((?:\.\d+)*)", value, re.I)
    if not match:
        return (10**9, 10**9, (), value)
    major = int(match.group(1))
    letter = ord((match.group(2) or "").upper()[:1] or "@")
    decimals = tuple(
        int(part) for part in match.group(3)[1:].split(".")
    ) if match.group(3) else ()
    return (major, letter, decimals, value)


def _phase_file_stats(phase_dir: str | Path) -> dict[str, Any]:
    files = [entry.name for entry in Path(phase_dir).iterdir()]
    return {
        "plans": [name for name in files if name.endswith("-PLAN.md") or name == "PLAN.md"],
        "summaries": [
            name for name in files if name.endswith("-SUMMARY.md") or name == "SUMMARY.md"
        ],
        "hasResearch": any(name.endswith("-RESEARCH.md") or name == "RESEARCH.md" for name in files),
        "hasContext": any(name.endswith("-CONTEXT.md") or name == "CONTEXT.md" for name in files),
        "hasVerification": any(
            name.endswith("-VERIFICATION.md") or name == "VERIFICATION.md" for name in files
        ),
        "hasReviews": any(name.endswith("-REVIEWS.md") or name == "REVIEWS.md" for name in files),
    }


def _search_phase_in_dir(base_dir: Path, project_root: str | Path, normalized: str) -> dict[str, Any] | None:
    try:
        dirs = read_subdirectories(base_dir, True)
    except OSError:
        return None

    match = next(
        (
            name
            for name in dirs
            if name.startswith(normalized) or name.upper().startswith(normalized.upper())
        ),
        None,
    )
    if not match:
        return None

    dir_match = re.match(r"^(\d+[A-Z]?(?:\.\d+)*)-?(.*)", match, re.I)
    if not dir_match:
        dir_match = re.match(r"^([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*)-(.+)", match, re.I)

    phase_number = dir_match.group(1) if dir_match else normalized
    phase_name = dir_match.group(2) if dir_match and dir_match.group(2) else None
    phase_dir = base_dir / match
    stats = _phase_file_stats(phase_dir)
    plans = sorted(stats["plans"])
    summaries = sorted(stats["summaries"])
    completed_plan_ids = {summary.replace("-SUMMARY.md", "").replace("SUMMARY.md", "") for summary in summaries}
    incomplete_plans = []
    for plan in plans:
        plan_id = plan.replace("-PLAN.md", "").replace("PLAN.md", "")
        if plan_id not in completed_plan_ids:
            incomplete_plans.append(plan_id)

    project_root_path = Path(project_root).resolve()
    try:
        rel_base = base_dir.resolve().relative_to(project_root_path)
    except ValueError:
        rel_base = Path(base_dir.name)

    return {
        "found": True,
        "directory": to_posix_path(rel_base / match),
        "phase_number": phase_number,
        "phase_name": phase_name,
        "phase_slug": (
            phase_name.lower().replace(" ", "-").replace("_", "-")
            if phase_name
            else None
        ),
        "plans": plans,
        "summaries": summaries,
        "incomplete_plans": incomplete_plans,
        "has_research": stats["hasResearch"],
        "has_context": stats["hasContext"],
        "has_verification": stats["hasVerification"],
        "has_reviews": stats["hasReviews"],
    }


def find_phase_internal(project_root: str | Path, phase: str | None, ws: str | None = None) -> dict[str, Any] | None:
    if not phase:
        return None

    normalized = normalize_phase_name(phase)
    phases_dir = planning_dir(project_root, ws) / "phases"
    current = _search_phase_in_dir(phases_dir, project_root, normalized)
    if current:
        return current

    milestones_dir = planning_root(project_root) / "milestones"
    if not milestones_dir.exists():
        return None

    try:
        archive_dirs = [
            entry.name
            for entry in milestones_dir.iterdir()
            if entry.is_dir() and re.match(r"^v[\d.]+-phases$", entry.name)
        ]
    except OSError:
        return None

    for archive_name in sorted(archive_dirs, reverse=True):
        version_match = re.match(r"^(v[\d.]+)-phases$", archive_name)
        if not version_match:
            continue
        archive_path = milestones_dir / archive_name
        result = _search_phase_in_dir(archive_path, project_root, normalized)
        if result:
            result["archived"] = version_match.group(1)
            return result

    return None


def get_archived_phase_dirs(project_root: str | Path) -> list[dict[str, str]]:
    milestones_dir = planning_root(project_root) / "milestones"
    results: list[dict[str, str]] = []
    if not milestones_dir.exists():
        return results

    try:
        archive_dirs = [
            entry.name
            for entry in milestones_dir.iterdir()
            if entry.is_dir() and re.match(r"^v[\d.]+-phases$", entry.name)
        ]
    except OSError:
        return results

    for archive_name in sorted(archive_dirs, reverse=True):
        version_match = re.match(r"^(v[\d.]+)-phases$", archive_name)
        if not version_match:
            continue
        archive_path = milestones_dir / archive_name
        for name in read_subdirectories(archive_path, True):
            results.append(
                {
                    "name": name,
                    "milestone": version_match.group(1),
                    "basePath": str(Path(".planning") / "milestones" / archive_name),
                    "fullPath": str(archive_path / name),
                }
            )

    return results
