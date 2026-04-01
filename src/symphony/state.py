from __future__ import annotations

import json as json_module
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import load_config
from .core import planning_dir

__all__ = [
    "build_state_frontmatter",
    "cmd_state_get",
    "cmd_state_json",
    "cmd_state_load",
    "cmd_state_snapshot",
    "get_state_path",
    "state_extract_field",
    "strip_frontmatter",
]

_FRONTMATTER_BLOCK_RE = re.compile(r"(?:^|\n)\s*---\r?\n([\s\S]+?)\r?\n---", re.MULTILINE)


def get_state_path(cwd: str | Path) -> Path:
    return planning_dir(cwd) / "STATE.md"


def state_extract_field(content: str, field_name: str) -> str | None:
    escaped = re.escape(field_name)
    bold_pattern = re.compile(rf"\*\*{escaped}:\*\*\s*(.+)", re.IGNORECASE)
    bold_match = bold_pattern.search(content)
    if bold_match:
        return bold_match.group(1).strip()

    plain_pattern = re.compile(rf"^{escaped}:\s*(.+)", re.IGNORECASE | re.MULTILINE)
    plain_match = plain_pattern.search(content)
    if plain_match:
        return plain_match.group(1).strip()

    return None


def cmd_state_load(cwd: str | Path, raw: bool = False) -> tuple[str | None, str | None]:
    config = load_config(cwd)
    planning_root = planning_dir(cwd)
    state_path = planning_root / "STATE.md"
    roadmap_path = planning_root / "ROADMAP.md"
    config_path = planning_root / "config.json"

    try:
        state_raw = state_path.read_text()
    except OSError:
        state_raw = ""

    config_exists = config_path.exists()
    roadmap_exists = roadmap_path.exists()
    state_exists = len(state_raw) > 0

    result = {
        "config": config,
        "state_raw": state_raw,
        "state_exists": state_exists,
        "roadmap_exists": roadmap_exists,
        "config_exists": config_exists,
    }

    if raw:
        lines = [
            f"model_profile={_js_scalar_text(config.get('model_profile'))}",
            f"commit_docs={_js_scalar_text(config.get('commit_docs'))}",
            f"branching_strategy={_js_scalar_text(config.get('branching_strategy'))}",
            f"phase_branch_template={_js_scalar_text(config.get('phase_branch_template'))}",
            f"milestone_branch_template={_js_scalar_text(config.get('milestone_branch_template'))}",
            f"parallelization={_js_scalar_text(config.get('parallelization'))}",
            f"research={_js_scalar_text(config.get('research'))}",
            f"plan_checker={_js_scalar_text(config.get('plan_checker'))}",
            f"verifier={_js_scalar_text(config.get('verifier'))}",
            f"config_exists={_js_scalar_text(config_exists)}",
            f"roadmap_exists={_js_scalar_text(roadmap_exists)}",
            f"state_exists={_js_scalar_text(state_exists)}",
        ]
        return None, "\n".join(lines)

    return _render_json(result), None


def cmd_state_get(
    cwd: str | Path,
    section: str | None = None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    state_path = get_state_path(cwd)
    try:
        content = state_path.read_text()
    except OSError:
        error = {"error": "STATE.md not found"}
        return _render_json(error), ""

    if not section:
        return _render_json({"content": content}), content

    field_value = state_extract_field(content, section)
    if field_value is not None:
        return _render_json({section: field_value}), field_value

    section_body = _extract_markdown_section(content, section)
    if section_body is not None:
        section_body = section_body.strip()
        return _render_json({section: section_body}), section_body

    error = {"error": f'Section or field "{section}" not found'}
    return _render_json(error), "" if raw else None


def cmd_state_snapshot(cwd: str | Path, raw: bool = False) -> tuple[str | None, str | None]:
    state_path = get_state_path(cwd)
    if not state_path.exists():
        error = {"error": "STATE.md not found"}
        rendered = _render_json(error)
        return (None, rendered) if raw else (rendered, None)

    content = state_path.read_text()
    result = _snapshot_payload(content)
    rendered = _render_json(result)
    return (None, rendered) if raw else (rendered, None)


def cmd_state_json(cwd: str | Path, raw: bool = False) -> tuple[str | None, str | None]:
    state_path = get_state_path(cwd)
    if not state_path.exists():
        error = {"error": "STATE.md not found"}
        rendered = _render_json(error)
        return (None, "STATE.md not found") if raw else (rendered, None)

    content = state_path.read_text()
    frontmatter = _extract_state_frontmatter(content)

    if not frontmatter:
        body = strip_frontmatter(content)
        built = build_state_frontmatter(body, cwd)
        rendered = _render_json(built)
        return (None, rendered) if raw else (rendered, None)

    rendered = _render_json(frontmatter)
    return (None, rendered) if raw else (rendered, None)


def build_state_frontmatter(body_content: str, cwd: str | Path | None = None) -> dict[str, Any]:
    current_phase = state_extract_field(body_content, "Current Phase")
    current_phase_name = state_extract_field(body_content, "Current Phase Name")
    current_plan = state_extract_field(body_content, "Current Plan")
    total_phases_raw = state_extract_field(body_content, "Total Phases")
    total_plans_raw = state_extract_field(body_content, "Total Plans in Phase")
    status = state_extract_field(body_content, "Status")
    progress_raw = state_extract_field(body_content, "Progress")
    last_activity = state_extract_field(body_content, "Last Activity")
    stopped_at = state_extract_field(body_content, "Stopped At") or state_extract_field(body_content, "Stopped at")
    paused_at = state_extract_field(body_content, "Paused At")

    total_phases = _parse_int(total_phases_raw)
    total_plans = _parse_int(total_plans_raw)
    progress_percent = _parse_progress_percent(progress_raw)

    completed_phases = None
    completed_plans = None

    if cwd is not None:
        phases_dir = planning_dir(cwd) / "phases"
        if phases_dir.exists():
            try:
                disk_total_plans = 0
                disk_completed_plans = 0
                disk_completed_phases = 0
                phase_dirs = [entry for entry in phases_dir.iterdir() if entry.is_dir()]
                for phase_dir in phase_dirs:
                    files = [entry.name for entry in phase_dir.iterdir() if entry.is_file()]
                    plans = sum(1 for name in files if name.lower().endswith("-plan.md"))
                    summaries = sum(1 for name in files if name.lower().endswith("-summary.md"))
                    disk_total_plans += plans
                    disk_completed_plans += summaries
                    if plans > 0 and summaries >= plans:
                        disk_completed_phases += 1

                total_phases = max(len(phase_dirs), total_phases or 0) or None
                completed_phases = disk_completed_phases
                total_plans = disk_total_plans or total_plans
                completed_plans = disk_completed_plans
            except OSError:
                pass

    normalized_status = _normalize_status(status, paused_at)

    fm: dict[str, Any] = {
        "gsd_state_version": "1.0",
        "status": normalized_status,
        "last_updated": _utc_now_iso(),
    }

    if current_phase is not None:
        fm["current_phase"] = current_phase
    if current_phase_name is not None:
        fm["current_phase_name"] = current_phase_name
    if current_plan is not None:
        fm["current_plan"] = current_plan
    if stopped_at is not None:
        fm["stopped_at"] = stopped_at
    if paused_at is not None:
        fm["paused_at"] = paused_at
    if last_activity is not None:
        fm["last_activity"] = last_activity

    progress: dict[str, Any] = {}
    if total_phases is not None:
        progress["total_phases"] = total_phases
    if completed_phases is not None:
        progress["completed_phases"] = completed_phases
    if total_plans is not None:
        progress["total_plans"] = total_plans
    if completed_plans is not None:
        progress["completed_plans"] = completed_plans
    if progress_percent is not None:
        progress["percent"] = progress_percent
    if progress:
        fm["progress"] = progress

    return fm


def strip_frontmatter(content: str) -> str:
    result = content
    while True:
        stripped = re.sub(r"^\s*---\r?\n[\s\S]*?\r?\n---\s*", "", result, count=1)
        if stripped == result:
            break
        result = stripped
    return result


def _snapshot_payload(content: str) -> dict[str, Any]:
    current_phase = state_extract_field(content, "Current Phase")
    current_phase_name = state_extract_field(content, "Current Phase Name")
    total_phases_raw = state_extract_field(content, "Total Phases")
    current_plan = state_extract_field(content, "Current Plan")
    total_plans_raw = state_extract_field(content, "Total Plans in Phase")
    status = state_extract_field(content, "Status")
    progress_raw = state_extract_field(content, "Progress")
    last_activity = state_extract_field(content, "Last Activity")
    last_activity_desc = state_extract_field(content, "Last Activity Description")
    paused_at = state_extract_field(content, "Paused At")

    decisions: list[dict[str, str]] = []
    decisions_match = re.search(
        r"##\s*Decisions Made[\s\S]*?\n\|[^\n]+\n\|[-|\s]+\n([\s\S]*?)(?=\n##|\n$|$)",
        content,
        re.IGNORECASE,
    )
    if decisions_match:
        table_body = decisions_match.group(1)
        for row in table_body.strip().splitlines():
            if "|" not in row:
                continue
            cells = [cell.strip() for cell in row.split("|") if cell.strip()]
            if len(cells) >= 3:
                decisions.append(
                    {
                        "phase": cells[0],
                        "summary": cells[1],
                        "rationale": cells[2],
                    }
                )

    blockers: list[str] = []
    blockers_match = re.search(r"##\s*Blockers\s*\n([\s\S]*?)(?=\n##|$)", content, re.IGNORECASE)
    if blockers_match:
        blockers_section = blockers_match.group(1)
        for item in re.findall(r"^-+\s+(.+)$", blockers_section, re.MULTILINE):
            blockers.append(item.strip())

    session = {
        "last_date": None,
        "stopped_at": None,
        "resume_file": None,
    }
    session_match = re.search(r"##\s*Session\s*\n([\s\S]*?)(?=\n##|$)", content, re.IGNORECASE)
    if session_match:
        session_section = session_match.group(1)
        last_date = _state_section_value(session_section, "Last Date")
        stopped_at_value = _state_section_value(session_section, "Stopped At")
        resume_file = _state_section_value(session_section, "Resume File")
        if last_date is not None:
            session["last_date"] = last_date
        if stopped_at_value is not None:
            session["stopped_at"] = stopped_at_value
        if resume_file is not None:
            session["resume_file"] = resume_file

    return {
        "current_phase": current_phase,
        "current_phase_name": current_phase_name,
        "total_phases": _parse_int(total_phases_raw),
        "current_plan": current_plan,
        "total_plans_in_phase": _parse_int(total_plans_raw),
        "status": status,
        "progress_percent": _parse_progress_percent(progress_raw),
        "last_activity": last_activity,
        "last_activity_desc": last_activity_desc,
        "decisions": decisions,
        "blockers": blockers,
        "paused_at": paused_at,
        "session": session,
    }


def _state_section_value(content: str, field_name: str) -> str | None:
    bold_match = re.search(rf"\*\*{re.escape(field_name)}:\*\*\s*(.+)", content, re.IGNORECASE)
    if bold_match:
        return bold_match.group(1).strip()

    plain_match = re.search(rf"^{re.escape(field_name)}:\s*(.+)", content, re.IGNORECASE | re.MULTILINE)
    if plain_match:
        return plain_match.group(1).strip()

    return None


def _extract_markdown_section(content: str, section_name: str) -> str | None:
    match = re.search(
        rf"##\s*{re.escape(section_name)}\s*\n([\s\S]*?)(?=\n##|$)",
        content,
        re.IGNORECASE,
    )
    if match:
        return match.group(1)
    return None


def _extract_state_frontmatter(content: str) -> dict[str, Any]:
    matches = list(_FRONTMATTER_BLOCK_RE.finditer(content))
    if not matches:
        return {}

    yaml_block = matches[-1].group(1)
    return _parse_frontmatter_block(yaml_block)


def _parse_frontmatter_block(block: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[dict[str, Any], int]] = [(root, -1)]

    for raw_line in block.splitlines():
        if raw_line.strip() == "":
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        while len(stack) > 1 and indent <= stack[-1][1]:
            stack.pop()

        current, _ = stack[-1]
        line = raw_line.strip()
        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue

        if value == "":
            current[key] = {}
            stack.append((current[key], indent))
            continue

        current[key] = _parse_frontmatter_value(value, nested=len(stack) > 1)

    return root


def _parse_frontmatter_value(value: str, *, nested: bool) -> Any:
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip('"').strip("'") for item in inner.split(",") if item.strip()]

    trimmed = value.strip().strip('"').strip("'")
    if nested and re.fullmatch(r"-?\d+", trimmed):
        return int(trimmed, 10)
    return trimmed


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value, 10)
    except (TypeError, ValueError):
        return None


def _parse_progress_percent(value: str | None) -> int | None:
    if value is None:
        return None
    match = re.search(r"(\d+)%", value)
    if not match:
        return None
    return int(match.group(1), 10)


def _normalize_status(status: str | None, paused_at: str | None) -> str:
    if status is None:
        return "unknown"

    normalized = status
    status_lower = status.lower()
    if "paused" in status_lower or "stopped" in status_lower or paused_at:
        normalized = "paused"
    elif "executing" in status_lower or "in progress" in status_lower:
        normalized = "executing"
    elif "planning" in status_lower or "ready to plan" in status_lower:
        normalized = "planning"
    elif "discussing" in status_lower:
        normalized = "discussing"
    elif "verif" in status_lower:
        normalized = "verifying"
    elif "complete" in status_lower or "done" in status_lower:
        normalized = "completed"
    elif "ready to execute" in status_lower:
        normalized = "executing"
    return normalized


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _js_scalar_text(value: Any) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    return str(value)


def _render_json(payload: dict[str, Any]) -> str:
    return json_module.dumps(payload, indent=2, ensure_ascii=False)
