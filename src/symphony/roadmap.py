from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from .workstream import escape_regex
from .workstream import extract_current_milestone
from .workstream import normalize_phase_name
from .workstream import planning_paths


def roadmap_get_phase(
    project_root: str | Path,
    phase_num: str,
    ws: str | None = None,
) -> dict[str, Any]:
    roadmap_path = planning_paths(project_root, ws)["roadmap"]

    if not roadmap_path.exists():
        return {"found": False, "error": "ROADMAP.md not found"}

    try:
        content = extract_current_milestone(roadmap_path.read_text(), project_root, ws)
    except OSError:
        return {"found": False, "error": "ROADMAP.md not found"}

    escaped_phase = escape_regex(phase_num)
    phase_pattern = re.compile(rf"#{{2,4}}\s*Phase\s+{escaped_phase}:\s*([^\n]+)", re.I)
    header_match = phase_pattern.search(content)

    if not header_match:
        checklist_pattern = re.compile(
            rf"-\s*\[[ x]\]\s*\*\*Phase\s+{escaped_phase}:\s*([^*]+)\*\*",
            re.I,
        )
        checklist_match = checklist_pattern.search(content)
        if checklist_match:
            return {
                "found": False,
                "phase_number": phase_num,
                "phase_name": checklist_match.group(1).strip(),
                "error": "malformed_roadmap",
                "message": (
                    f'Phase {phase_num} exists in summary list but missing '
                    f'"### Phase {phase_num}:" detail section. ROADMAP.md needs both formats.'
                ),
            }

        return {"found": False, "phase_number": phase_num}

    phase_name = header_match.group(1).strip()
    header_index = header_match.start()
    rest_of_content = content[header_index:]
    next_header_match = re.search(r"\n#{2,4}\s+Phase\s+\d", rest_of_content)
    section_end = header_index + next_header_match.start() if next_header_match else len(content)
    section = content[header_index:section_end].strip()

    goal_match = re.search(r"\*\*Goal(?::\*\*|\*\*:)\s*([^\n]+)", section, re.I)
    goal = goal_match.group(1).strip() if goal_match else None

    criteria_match = re.search(
        r"\*\*Success Criteria\*\*[^\n]*:\s*\n((?:\s*\d+\.\s*[^\n]+\n?)+)",
        section,
        re.I,
    )
    if criteria_match:
        success_criteria = [
            re.sub(r"^\s*\d+\.\s*", "", line).strip()
            for line in criteria_match.group(1).strip().split("\n")
            if line.strip()
        ]
    else:
        success_criteria = []

    return {
        "found": True,
        "phase_number": phase_num,
        "phase_name": phase_name,
        "goal": goal,
        "success_criteria": success_criteria,
        "section": section,
    }


def roadmap_analyze(project_root: str | Path, ws: str | None = None) -> dict[str, Any]:
    roadmap_path = planning_paths(project_root, ws)["roadmap"]

    if not roadmap_path.exists():
        return {
            "error": "ROADMAP.md not found",
            "milestones": [],
            "phases": [],
            "current_phase": None,
        }

    try:
        raw_content = roadmap_path.read_text()
    except OSError:
        return {
            "error": "ROADMAP.md not found",
            "milestones": [],
            "phases": [],
            "current_phase": None,
        }

    content = extract_current_milestone(raw_content, project_root, ws)
    phases_dir = planning_paths(project_root, ws)["phases"]

    phase_pattern = re.compile(
        r"#{2,4}\s*Phase\s+(\d+[A-Z]?(?:\.\d+)*)\s*:\s*([^\n]+)",
        re.I,
    )
    phases: list[dict[str, Any]] = []

    for match in phase_pattern.finditer(content):
        phase_num = match.group(1)
        phase_name = re.sub(r"\(INSERTED\)", "", match.group(2), flags=re.I).strip()

        section_start = match.start()
        rest_of_content = content[section_start:]
        next_header = re.search(r"\n#{2,4}\s+Phase\s+\d", rest_of_content)
        section_end = section_start + next_header.start() if next_header else len(content)
        section = content[section_start:section_end]

        goal_match = re.search(r"\*\*Goal(?::\*\*|\*\*:)\s*([^\n]+)", section, re.I)
        goal = goal_match.group(1).strip() if goal_match else None

        depends_match = re.search(r"\*\*Depends on(?::\*\*|\*\*:)\s*([^\n]+)", section, re.I)
        depends_on = depends_match.group(1).strip() if depends_match else None

        normalized = normalize_phase_name(phase_num)
        disk_status = "no_directory"
        plan_count = 0
        summary_count = 0
        has_context = False
        has_research = False

        try:
            dirs = [entry.name for entry in phases_dir.iterdir() if entry.is_dir()]
            dir_match = next(
                (
                    name
                    for name in dirs
                    if name.startswith(normalized + "-") or name == normalized
                ),
                None,
            )

            if dir_match:
                phase_files = [entry.name for entry in (phases_dir / dir_match).iterdir()]
                plan_count = len([name for name in phase_files if name.endswith("-PLAN.md") or name == "PLAN.md"])
                summary_count = len(
                    [name for name in phase_files if name.endswith("-SUMMARY.md") or name == "SUMMARY.md"]
                )
                has_context = any(name.endswith("-CONTEXT.md") or name == "CONTEXT.md" for name in phase_files)
                has_research = any(
                    name.endswith("-RESEARCH.md") or name == "RESEARCH.md" for name in phase_files
                )

                if summary_count >= plan_count and plan_count > 0:
                    disk_status = "complete"
                elif summary_count > 0:
                    disk_status = "partial"
                elif plan_count > 0:
                    disk_status = "planned"
                elif has_research:
                    disk_status = "researched"
                elif has_context:
                    disk_status = "discussed"
                else:
                    disk_status = "empty"
        except OSError:
            pass

        roadmap_complete = bool(
            re.search(
                rf"-\s*\[(x| )\]\s*.*Phase\s+{escape_regex(phase_num)}[:\s]",
                content,
                re.I,
            )
        )
        checkbox_match = re.search(
            rf"-\s*\[(x| )\]\s*.*Phase\s+{escape_regex(phase_num)}[:\s]",
            content,
            re.I,
        )
        if checkbox_match:
            roadmap_complete = checkbox_match.group(1) == "x"

        if roadmap_complete and disk_status != "complete":
            disk_status = "complete"

        phases.append(
            {
                "number": phase_num,
                "name": phase_name,
                "goal": goal,
                "depends_on": depends_on,
                "plan_count": plan_count,
                "summary_count": summary_count,
                "has_context": has_context,
                "has_research": has_research,
                "disk_status": disk_status,
                "roadmap_complete": roadmap_complete,
            }
        )

    milestones = [
        {"heading": match.group(1).strip(), "version": f"v{match.group(2)}"}
        for match in re.finditer(r"##\s*(.*v(\d+(?:\.\d+)+)[^(\n]*)", content, re.I)
    ]

    current_phase = next(
        (
            phase["number"]
            for phase in phases
            if phase["disk_status"] in {"planned", "partial"}
        ),
        None,
    )
    next_phase = next(
        (
            phase["number"]
            for phase in phases
            if phase["disk_status"] in {"empty", "no_directory", "discussed", "researched"}
        ),
        None,
    )

    total_plans = sum(phase["plan_count"] for phase in phases)
    total_summaries = sum(phase["summary_count"] for phase in phases)
    completed_phases = sum(1 for phase in phases if phase["disk_status"] == "complete")

    checklist_phases: set[str] = set()
    for match in re.finditer(r"-\s*\[[ x]\]\s*\*\*Phase\s+(\d+[A-Z]?(?:\.\d+)*)", content, re.I):
        checklist_phases.add(match.group(1))
    detail_phases = {phase["number"] for phase in phases}
    missing_details = [phase for phase in checklist_phases if phase not in detail_phases]

    return {
        "milestones": milestones,
        "phases": phases,
        "phase_count": len(phases),
        "completed_phases": completed_phases,
        "total_plans": total_plans,
        "total_summaries": total_summaries,
        "progress_percent": min(100, round((total_summaries / total_plans) * 100)) if total_plans > 0 else 0,
        "current_phase": current_phase,
        "next_phase": next_phase,
        "missing_phase_details": missing_details or None,
    }
