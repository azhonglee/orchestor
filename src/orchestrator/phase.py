from __future__ import annotations

from functools import cmp_to_key
from pathlib import Path
import re
from typing import Any

from .frontmatter import extract_frontmatter
from .workstream import compare_phase_num
from .workstream import find_phase_internal
from .workstream import normalize_phase_name
from .workstream import planning_dir
from .workstream import planning_paths
from .workstream import to_posix_path


def find_phase(project_root: str | Path, phase: str, ws: str | None = None) -> dict[str, Any]:
    normalized = normalize_phase_name(phase)
    match = find_phase_internal(project_root, phase, ws=ws)
    if not match:
        return {
            "found": False,
            "directory": None,
            "phase_number": None,
            "phase_name": None,
            "plans": [],
            "summaries": [],
        }

    return {
        "found": True,
        "directory": match["directory"],
        "phase_number": match["phase_number"],
        "phase_name": match["phase_name"],
        "plans": match["plans"],
        "summaries": match["summaries"],
    }


def phase_next_decimal(project_root: str | Path, base_phase: str, ws: str | None = None) -> dict[str, Any]:
    normalized = normalize_phase_name(base_phase)
    phases_dir = planning_dir(project_root, ws) / "phases"

    if not phases_dir.exists():
        return {
            "found": False,
            "base_phase": normalized,
            "next": f"{normalized}.1",
            "existing": [],
        }

    try:
        dirs = [entry.name for entry in phases_dir.iterdir() if entry.is_dir()]
    except OSError:
        dirs = []

    base_exists = any(name.startswith(normalized + "-") or name == normalized for name in dirs)
    decimal_pattern = re.compile(rf"^{re.escape(normalized)}\.(\d+)")
    existing_decimals = [
        f"{normalized}.{match.group(1)}"
        for name in dirs
        if (match := decimal_pattern.match(name))
    ]
    existing_decimals.sort(key=cmp_to_key(compare_phase_num))

    if not existing_decimals:
        next_decimal = f"{normalized}.1"
    else:
        last_decimal = existing_decimals[-1]
        last_num = int(last_decimal.split(".")[1])
        next_decimal = f"{normalized}.{last_num + 1}"

    return {
        "found": base_exists,
        "base_phase": normalized,
        "next": next_decimal,
        "existing": existing_decimals,
    }


def phase_plan_index(project_root: str | Path, phase: str, ws: str | None = None) -> dict[str, Any]:
    if not phase:
        raise ValueError("phase required for phase-plan-index")

    phases_dir = planning_dir(project_root, ws) / "phases"
    normalized = normalize_phase_name(phase)

    phase_dir: Path | None = None
    try:
        dirs = sorted(
            [entry.name for entry in phases_dir.iterdir() if entry.is_dir()],
            key=cmp_to_key(compare_phase_num),
        )
        match = next((name for name in dirs if name.startswith(normalized)), None)
        if match:
            phase_dir = phases_dir / match
    except OSError:
        pass

    if phase_dir is None:
        return {
            "phase": normalized,
            "error": "Phase not found",
            "plans": [],
            "waves": {},
            "incomplete": [],
            "has_checkpoints": False,
        }

    try:
        phase_files = [entry.name for entry in phase_dir.iterdir()]
    except OSError:
        phase_files = []

    plan_files = sorted(
        [name for name in phase_files if name.endswith("-PLAN.md") or name == "PLAN.md"]
    )
    summary_files = [name for name in phase_files if name.endswith("-SUMMARY.md") or name == "SUMMARY.md"]
    completed_plan_ids = {
        summary.replace("-SUMMARY.md", "").replace("SUMMARY.md", "") for summary in summary_files
    }

    plans: list[dict[str, Any]] = []
    waves: dict[str, list[str]] = {}
    incomplete: list[str] = []
    has_checkpoints = False

    for plan_file in plan_files:
        plan_id = plan_file.replace("-PLAN.md", "").replace("PLAN.md", "")
        plan_path = phase_dir / plan_file
        try:
            content = plan_path.read_text()
        except OSError:
            content = ""
        fm = extract_frontmatter(content)

        xml_tasks = re.findall(r"<task[\s>]", content, re.I)
        md_tasks = re.findall(r"##\s*Task\s*\d+", content, re.I)
        task_count = len(xml_tasks) or len(md_tasks)

        wave = _parse_int(fm.get("wave"), default=1)

        autonomous = True
        if "autonomous" in fm:
            autonomous_value = fm["autonomous"]
            autonomous = autonomous_value is True or autonomous_value == "true"
        if not autonomous:
            has_checkpoints = True

        files_modified: list[Any] = []
        fm_files = fm.get("files_modified") or fm.get("files-modified")
        if fm_files:
            if isinstance(fm_files, list):
                files_modified = list(fm_files)
            elif isinstance(fm_files, str) and fm_files.startswith("[") and fm_files.endswith("]"):
                files_modified = [
                    item.strip().strip('"\'')
                    for item in fm_files[1:-1].split(",")
                    if item.strip()
                ]
            else:
                files_modified = [fm_files]

        has_summary = plan_id in completed_plan_ids
        if not has_summary:
            incomplete.append(plan_id)

        plans.append(
            {
                "id": plan_id,
                "wave": wave,
                "autonomous": autonomous,
                "objective": _extract_objective(content) or fm.get("objective") or None,
                "files_modified": files_modified,
                "task_count": task_count,
                "has_summary": has_summary,
            }
        )

        wave_key = str(wave)
        waves.setdefault(wave_key, []).append(plan_id)

    return {
        "phase": normalized,
        "plans": plans,
        "waves": waves,
        "incomplete": incomplete,
        "has_checkpoints": has_checkpoints,
    }


def _extract_objective(content: str) -> str | None:
    match = re.search(r"<objective>\s*\n?\s*(.+)", content)
    return match.group(1).strip() if match else None


def _parse_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
