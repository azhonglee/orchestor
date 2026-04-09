from __future__ import annotations

from pathlib import Path
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from typing import Any

from .command_refs import format_orchestrator_command
from .config import load_config
from .core import find_project_root
from .core import planning_dir
from .core import planning_paths
from .core import planning_root
from .core import resolve_worktree_root
from .core import to_posix_path
from .phase import phase_plan_index
from .roadmap import roadmap_analyze
from .roadmap import roadmap_get_phase
from .workstream import extract_current_milestone
from .workstream import find_phase_internal
from .workstream import get_active_workstream
from .workstream import normalize_phase_name

MODEL_ALIAS_MAP = {
    "opus": "claude-opus-4-0",
    "sonnet": "claude-sonnet-4-5",
    "haiku": "claude-haiku-3-5",
}

MODEL_PROFILES: dict[str, dict[str, str]] = {
    "orchestrator-planner": {"quality": "opus", "balanced": "opus", "budget": "sonnet"},
    "orchestrator-roadmapper": {"quality": "opus", "balanced": "sonnet", "budget": "sonnet"},
    "orchestrator-executor": {"quality": "opus", "balanced": "sonnet", "budget": "sonnet"},
    "orchestrator-phase-researcher": {"quality": "opus", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-project-researcher": {"quality": "opus", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-research-synthesizer": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-debugger": {"quality": "opus", "balanced": "sonnet", "budget": "sonnet"},
    "orchestrator-codebase-mapper": {"quality": "sonnet", "balanced": "haiku", "budget": "haiku"},
    "orchestrator-verifier": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-plan-checker": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-integration-checker": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-nyquist-auditor": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-ui-researcher": {"quality": "opus", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-ui-checker": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
    "orchestrator-ui-auditor": {"quality": "sonnet", "balanced": "sonnet", "budget": "haiku"},
}

_EXPECTED_SEARCH_KEYS = (
    "BRAVE_API_KEY",
    "FIRECRAWL_API_KEY",
    "EXA_API_KEY",
)

REPO_ROOT = Path(__file__).resolve().parents[2]

__all__ = [
    "MODEL_ALIAS_MAP",
    "MODEL_PROFILES",
    "check_agents_installed",
    "cmd_generate_slug",
    "cmd_init_execute_phase",
    "cmd_init_list_workspaces",
    "cmd_init_map_codebase",
    "cmd_init_manager",
    "cmd_init_milestone_op",
    "cmd_init_new_milestone",
    "cmd_init_new_project",
    "cmd_init_new_workspace",
    "cmd_init_plan_phase",
    "cmd_init_progress",
    "cmd_init_quick",
    "cmd_init_resume",
    "cmd_init_remove_workspace",
    "cmd_init_verify_work",
    "cmd_init_phase_op",
    "cmd_init_todos",
    "get_milestone_info",
    "resolve_model",
]


def resolve_model(project_root: str | Path, agent_type: str) -> str:
    config = load_config(project_root)

    model_overrides = config.get("model_overrides")
    if isinstance(model_overrides, dict):
        override = model_overrides.get(agent_type)
        if override:
            return str(override)

    if config.get("resolve_model_ids") == "omit":
        return ""

    profile = str(config.get("model_profile") or "balanced").lower()
    agent_models = MODEL_PROFILES.get(agent_type)
    if not agent_models:
        return "sonnet"

    if profile == "inherit":
        return "inherit"

    alias = agent_models.get(profile) or agent_models.get("balanced") or "sonnet"
    if config.get("resolve_model_ids"):
        return MODEL_ALIAS_MAP.get(alias, alias)
    return alias


def check_agents_installed(base_dir: str | Path | None = None) -> dict[str, Any]:
    agents_dir = Path(base_dir) if base_dir is not None else REPO_ROOT
    agents_dir = agents_dir / "agents"
    expected = list(MODEL_PROFILES.keys())
    installed: list[str] = []
    missing: list[str] = []

    if not agents_dir.exists():
        return {
            "agents_installed": False,
            "missing_agents": expected,
            "installed_agents": [],
            "agents_dir": to_posix_path(agents_dir),
        }

    for agent in expected:
        if (agents_dir / f"{agent}.md").exists():
            installed.append(agent)
        else:
            missing.append(agent)

    return {
        "agents_installed": bool(installed) and not missing,
        "missing_agents": missing,
        "installed_agents": installed,
        "agents_dir": to_posix_path(agents_dir),
    }


def get_milestone_info(project_root: str | Path, ws: str | None = None) -> dict[str, str]:
    roadmap_path = planning_paths(project_root, ws)["roadmap"]
    try:
        content = roadmap_path.read_text(encoding="utf-8")
    except OSError:
        return {"version": "v1.0", "name": "milestone"}

    in_progress_match = re.search(r"🚧\s*\*\*v(\d+(?:\.\d+)+)\s+([^*]+)\*\*", content)
    if in_progress_match:
        return {
            "version": f"v{in_progress_match.group(1)}",
            "name": in_progress_match.group(2).strip(),
        }

    scoped = extract_current_milestone(content, project_root, ws)
    heading_match = re.search(r"## .*v(\d+(?:\.\d+)+)[:\s]+([^\n(]+)", scoped, re.I)
    if heading_match:
        return {
            "version": f"v{heading_match.group(1)}",
            "name": heading_match.group(2).strip(),
        }

    version_match = re.search(r"v(\d+(?:\.\d+)+)", scoped, re.I)
    return {
        "version": version_match.group(0) if version_match else "v1.0",
        "name": "milestone",
    }


def cmd_init_new_project(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)

    result = {
        "researcher_model": resolve_model(project_root, "orchestrator-project-researcher"),
        "synthesizer_model": resolve_model(project_root, "orchestrator-research-synthesizer"),
        "roadmapper_model": resolve_model(project_root, "orchestrator-roadmapper"),
        "commit_docs": config.get("commit_docs"),
        "project_exists": _path_exists(project_root, ".planning/PROJECT.md"),
        "has_codebase_map": _path_exists(project_root, ".planning/codebase"),
        "planning_exists": _path_exists(project_root, ".planning"),
        "has_existing_code": _has_existing_code(project_root),
        "has_package_file": _has_package_file(project_root),
        "is_brownfield": _has_existing_code(project_root) or _has_package_file(project_root),
        "needs_codebase_map": (
            (_has_existing_code(project_root) or _has_package_file(project_root))
            and not _path_exists(project_root, ".planning/codebase")
        ),
        "has_git": _path_exists(project_root, ".git"),
        "brave_search_available": _tool_available("BRAVE_API_KEY", "brave_api_key"),
        "firecrawl_available": _tool_available("FIRECRAWL_API_KEY", "firecrawl_api_key"),
        "exa_search_available": _tool_available("EXA_API_KEY", "exa_api_key"),
        "project_path": ".planning/PROJECT.md",
    }
    return _with_project_root(project_root, result)


def cmd_init_new_milestone(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    milestone = get_milestone_info(project_root)
    latest_completed = _get_latest_completed_milestone(project_root)
    phases_dir = planning_dir(project_root) / "phases"
    phase_dir_count = _count_directories(phases_dir)

    result = {
        "researcher_model": resolve_model(project_root, "orchestrator-project-researcher"),
        "synthesizer_model": resolve_model(project_root, "orchestrator-research-synthesizer"),
        "roadmapper_model": resolve_model(project_root, "orchestrator-roadmapper"),
        "commit_docs": config.get("commit_docs"),
        "research_enabled": config.get("research"),
        "current_milestone": milestone["version"],
        "current_milestone_name": milestone["name"],
        "latest_completed_milestone": latest_completed["version"] if latest_completed else None,
        "latest_completed_milestone_name": latest_completed["name"] if latest_completed else None,
        "phase_dir_count": phase_dir_count,
        "phase_archive_path": (
            _relative_posix(
                project_root,
                planning_root(project_root) / "milestones" / f"{latest_completed['version']}-phases",
            )
            if latest_completed
            else None
        ),
        "project_exists": _path_exists(project_root, ".planning/PROJECT.md"),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "state_exists": _path_exists(project_root, planning_paths(project_root)["state"]),
        "project_path": ".planning/PROJECT.md",
        "roadmap_path": _relative_posix(project_root, planning_paths(project_root)["roadmap"]),
        "state_path": _relative_posix(project_root, planning_paths(project_root)["state"]),
        "planning_exists": _path_exists(project_root, ".planning"),
    }
    return _with_project_root(project_root, result)


def cmd_init_quick(cwd: str | Path, description: str | None, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    now = _current_datetime()
    slug = _generate_slug(description)[:40] if description else None
    quick_id = _build_quick_id(now)
    branch_slug = slug or "quick"
    branch_template = config.get("quick_branch_template")
    branch_name = (
        str(branch_template)
        .replace("{num}", quick_id)
        .replace("{quick}", quick_id)
        .replace("{slug}", branch_slug)
        if branch_template
        else None
    )

    result = {
        "planner_model": resolve_model(project_root, "orchestrator-planner"),
        "executor_model": resolve_model(project_root, "orchestrator-executor"),
        "checker_model": resolve_model(project_root, "orchestrator-plan-checker"),
        "verifier_model": resolve_model(project_root, "orchestrator-verifier"),
        "commit_docs": config.get("commit_docs"),
        "branch_name": branch_name,
        "quick_id": quick_id,
        "slug": slug,
        "description": description or None,
        "date": now.date().isoformat(),
        "timestamp": _iso_timestamp(now),
        "quick_dir": ".planning/quick",
        "task_dir": f".planning/quick/{quick_id}-{slug}" if slug else None,
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "planning_exists": _path_exists(project_root, ".planning"),
    }
    return _with_project_root(project_root, result)


def cmd_init_resume(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    interrupted_agent_id = _read_text(planning_root(project_root) / "current-agent-id.txt")

    result = {
        "state_exists": _path_exists(project_root, planning_paths(project_root)["state"]),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "project_exists": _path_exists(project_root, ".planning/PROJECT.md"),
        "planning_exists": _path_exists(project_root, ".planning"),
        "state_path": _relative_posix(project_root, planning_paths(project_root)["state"]),
        "roadmap_path": _relative_posix(project_root, planning_paths(project_root)["roadmap"]),
        "project_path": ".planning/PROJECT.md",
        "has_interrupted_agent": bool(interrupted_agent_id),
        "interrupted_agent_id": interrupted_agent_id,
        "commit_docs": config.get("commit_docs"),
    }
    return _with_project_root(project_root, result)


def cmd_init_execute_phase(cwd: str | Path, phase: str | None, raw: bool = False) -> dict[str, Any]:
    if not phase:
        raise ValueError("phase required for init execute-phase")

    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    milestone = get_milestone_info(project_root)

    phase_info = find_phase_internal(project_root, phase)
    roadmap_phase = roadmap_get_phase(project_root, phase)
    if not phase_info and roadmap_phase.get("found"):
        phase_info = _fallback_phase_info(roadmap_phase)

    phase_req_ids = _extract_phase_requirements(roadmap_phase.get("section"))
    phase_slug = phase_info.get("phase_slug") if phase_info else None

    result = {
        "executor_model": resolve_model(project_root, "orchestrator-executor"),
        "verifier_model": resolve_model(project_root, "orchestrator-verifier"),
        "commit_docs": config.get("commit_docs"),
        "sub_repos": config.get("sub_repos"),
        "parallelization": config.get("parallelization"),
        "context_window": config.get("context_window"),
        "branching_strategy": config.get("branching_strategy"),
        "phase_branch_template": config.get("phase_branch_template"),
        "milestone_branch_template": config.get("milestone_branch_template"),
        "verifier_enabled": config.get("verifier"),
        "phase_found": bool(phase_info),
        "phase_dir": phase_info.get("directory") if phase_info else None,
        "phase_number": phase_info.get("phase_number") if phase_info else None,
        "phase_name": phase_info.get("phase_name") if phase_info else None,
        "phase_slug": phase_slug,
        "phase_req_ids": phase_req_ids,
        "plans": phase_info.get("plans", []) if phase_info else [],
        "summaries": phase_info.get("summaries", []) if phase_info else [],
        "incomplete_plans": phase_info.get("incomplete_plans", []) if phase_info else [],
        "plan_count": len(phase_info.get("plans", [])) if phase_info else 0,
        "incomplete_count": len(phase_info.get("incomplete_plans", [])) if phase_info else 0,
        "branch_name": _branch_name(config, milestone, phase_info),
        "milestone_version": milestone["version"],
        "milestone_name": milestone["name"],
        "milestone_slug": _generate_slug(milestone["name"]),
        "state_exists": _path_exists(project_root, planning_paths(project_root)["state"]),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "config_exists": _path_exists(project_root, planning_paths(project_root)["config"]),
        "state_path": _relative_posix(project_root, planning_paths(project_root)["state"]),
        "roadmap_path": _relative_posix(project_root, planning_paths(project_root)["roadmap"]),
        "config_path": _relative_posix(project_root, planning_paths(project_root)["config"]),
        "active_workstream": get_active_workstream(project_root),
    }
    return _with_project_root(project_root, result)


def cmd_init_phase_op(cwd: str | Path, phase: str | None, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    phase_info, roadmap_phase = _resolve_phase_info(project_root, phase)

    result = {
        "commit_docs": config.get("commit_docs"),
        "brave_search": config.get("brave_search"),
        "firecrawl": config.get("firecrawl"),
        "exa_search": config.get("exa_search"),
        "phase_found": bool(phase_info),
        "phase_dir": phase_info.get("directory") if phase_info else None,
        "phase_number": phase_info.get("phase_number") if phase_info else None,
        "phase_name": phase_info.get("phase_name") if phase_info else None,
        "phase_slug": phase_info.get("phase_slug") if phase_info else None,
        "padded_phase": normalize_phase_name(phase_info["phase_number"]) if phase_info else None,
        "phase_req_ids": _extract_phase_requirements(roadmap_phase.get("section")) if roadmap_phase else None,
        "has_research": bool(phase_info.get("has_research")) if phase_info else False,
        "has_context": bool(phase_info.get("has_context")) if phase_info else False,
        "has_reviews": bool(phase_info.get("has_reviews")) if phase_info else False,
        "has_plans": bool(phase_info.get("plans")) if phase_info else False,
        "plan_count": len(phase_info.get("plans", [])) if phase_info else 0,
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "planning_exists": _path_exists(project_root, ".planning"),
        "state_path": _relative_posix(project_root, planning_paths(project_root)["state"]),
        "roadmap_path": _relative_posix(project_root, planning_paths(project_root)["roadmap"]),
        "requirements_path": _relative_posix(project_root, planning_paths(project_root)["requirements"]),
        "current_workstream": get_active_workstream(project_root),
    }

    if phase_info and phase_info.get("directory"):
        phase_dir = project_root / phase_info["directory"]
        if phase_dir.exists():
            result.update(_phase_artifact_paths(project_root, phase_info["directory"], phase_dir))

    return _with_project_root(project_root, result)


def cmd_init_todos(cwd: str | Path, area: str | None = None, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    now = _current_datetime()
    pending_dir = planning_dir(project_root) / "todos" / "pending"
    todos: list[dict[str, Any]] = []

    try:
        for entry in sorted(pending_dir.iterdir()):
            if not entry.is_file() or entry.suffix != ".md":
                continue
            try:
                content = entry.read_text(encoding="utf-8")
            except OSError:
                continue

            todo_area = _extract_named_field(content, "area") or "general"
            if area and todo_area != area:
                continue

            todos.append(
                {
                    "file": entry.name,
                    "created": _extract_named_field(content, "created") or "unknown",
                    "title": _extract_named_field(content, "title") or "Untitled",
                    "area": todo_area,
                    "path": _relative_posix(project_root, pending_dir / entry.name),
                }
            )
    except OSError:
        pass

    result = {
        "commit_docs": config.get("commit_docs"),
        "date": now.date().isoformat(),
        "timestamp": _iso_timestamp(now),
        "todo_count": len(todos),
        "todos": todos,
        "area_filter": area,
        "pending_dir": _relative_posix(project_root, pending_dir),
        "completed_dir": _relative_posix(project_root, planning_dir(project_root) / "todos" / "completed"),
        "planning_exists": _path_exists(project_root, ".planning"),
        "todos_dir_exists": _path_exists(project_root, planning_dir(project_root) / "todos"),
        "pending_dir_exists": _path_exists(project_root, pending_dir),
    }
    return _with_project_root(project_root, result)


def cmd_init_milestone_op(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    milestone = get_milestone_info(project_root)
    phases_dir = planning_dir(project_root) / "phases"
    phase_count = 0
    completed_phases = 0
    archive_dir = planning_root(project_root) / "archive"

    try:
        phase_dirs = [entry for entry in phases_dir.iterdir() if entry.is_dir()]
        phase_count = len(phase_dirs)
        for phase_dir in phase_dirs:
            try:
                files = [entry.name for entry in phase_dir.iterdir() if entry.is_file()]
            except OSError:
                continue
            if any(name.endswith("-SUMMARY.md") or name == "SUMMARY.md" for name in files):
                completed_phases += 1
    except OSError:
        pass

    try:
        archived_milestones = [
            entry.name
            for entry in archive_dir.iterdir()
            if entry.is_dir()
        ]
    except OSError:
        archived_milestones = []

    result = {
        "commit_docs": config.get("commit_docs"),
        "milestone_version": milestone["version"],
        "milestone_name": milestone["name"],
        "milestone_slug": _generate_slug(milestone["name"]),
        "phase_count": phase_count,
        "completed_phases": completed_phases,
        "all_phases_complete": bool(phase_count) and phase_count == completed_phases,
        "archived_milestones": archived_milestones,
        "archive_count": len(archived_milestones),
        "project_exists": _path_exists(project_root, ".planning/PROJECT.md"),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "state_exists": _path_exists(project_root, planning_paths(project_root)["state"]),
        "archive_exists": _path_exists(project_root, archive_dir),
        "phases_dir_exists": _path_exists(project_root, phases_dir),
    }
    return _with_project_root(project_root, result)


def cmd_init_map_codebase(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    codebase_dir = planning_root(project_root) / "codebase"
    try:
        existing_maps = sorted(
            entry.name for entry in codebase_dir.iterdir() if entry.is_file() and entry.name.endswith(".md")
        )
    except OSError:
        existing_maps = []

    result = {
        "mapper_model": resolve_model(project_root, "orchestrator-codebase-mapper"),
        "commit_docs": config.get("commit_docs"),
        "search_gitignored": config.get("search_gitignored"),
        "parallelization": config.get("parallelization"),
        "codebase_dir": ".planning/codebase",
        "existing_maps": existing_maps,
        "has_maps": bool(existing_maps),
        "planning_exists": _path_exists(project_root, ".planning"),
        "codebase_dir_exists": _path_exists(project_root, codebase_dir),
    }
    return _with_project_root(project_root, result)


def cmd_init_manager(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    milestone = get_milestone_info(project_root)
    roadmap = roadmap_analyze(project_root)
    phases: list[dict[str, Any]] = []

    for phase in roadmap.get("phases", []):
        phase_copy = dict(phase)
        phase_copy["display_name"] = _truncate_phase_name(str(phase_copy.get("name") or ""))
        phase_copy["deps_satisfied"], phase_copy["dep_phases"] = _resolve_phase_dependencies(
            phases=phases,
            phase_number=str(phase_copy.get("number")),
            depends_on=phase_copy.get("depends_on"),
        )
        phase_copy["deps_display"] = (
            ",".join(phase_copy["dep_phases"]) if phase_copy["dep_phases"] else "—"
        )
        phase_copy["is_next_to_discuss"] = False
        phase_copy.update(_phase_activity_details(project_root, phase_copy))
        phases.append(phase_copy)

    next_to_discuss_found = False
    for phase in phases:
        if not next_to_discuss_found and phase.get("disk_status") in {"empty", "no_directory"}:
            phase["is_next_to_discuss"] = True
            next_to_discuss_found = True

    active_executing = [
        phase
        for phase in phases
        if phase.get("disk_status") in {"partial", "planned"} and phase.get("is_active")
    ]
    active_planning = [
        phase
        for phase in phases
        if phase.get("is_active") and phase.get("disk_status") in {"discussed", "researched"}
    ]

    recommended_actions: list[dict[str, Any]] = []
    for phase in phases:
        if phase.get("disk_status") == "complete":
            continue
        if phase.get("disk_status") == "planned" and phase.get("deps_satisfied"):
            if all(not _phase_depends_on(phase["number"], active["number"], phases) for active in active_executing):
                recommended_actions.append(
                    {
                        "phase": phase["number"],
                        "phase_name": phase["name"],
                        "action": "execute",
                        "reason": f'{phase.get("plan_count", 0)} plans ready, dependencies met',
                        "command": format_orchestrator_command("execute-phase", phase["number"], cwd=project_root),
                    }
                )
        elif phase.get("disk_status") in {"discussed", "researched"}:
            if all(not _phase_depends_on(phase["number"], active["number"], phases) for active in active_planning):
                recommended_actions.append(
                    {
                        "phase": phase["number"],
                        "phase_name": phase["name"],
                        "action": "plan",
                        "reason": "Context gathered, ready for planning",
                        "command": format_orchestrator_command("plan-phase", phase["number"], cwd=project_root),
                    }
                )
        elif phase.get("disk_status") in {"empty", "no_directory"} and phase.get("is_next_to_discuss"):
            recommended_actions.append(
                {
                    "phase": phase["number"],
                    "phase_name": phase["name"],
                    "action": "discuss",
                    "reason": "Unblocked, ready to gather context",
                    "command": format_orchestrator_command("discuss-phase", phase["number"], cwd=project_root),
                }
            )

    result = {
        "milestone_version": milestone["version"],
        "milestone_name": milestone["name"],
        "phases": phases,
        "phase_count": len(phases),
        "completed_count": len([phase for phase in phases if phase.get("disk_status") == "complete"]),
        "in_progress_count": len(
            [
                phase
                for phase in phases
                if phase.get("disk_status") in {"partial", "planned", "discussed", "researched"}
            ]
        ),
        "recommended_actions": recommended_actions,
        "waiting_signal": _read_json_file(project_root / ".planning" / "WAITING.json"),
        "all_complete": bool(phases) and all(phase.get("disk_status") == "complete" for phase in phases),
        "project_exists": _path_exists(project_root, ".planning/PROJECT.md"),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "state_exists": _path_exists(project_root, planning_paths(project_root)["state"]),
    }
    return _with_project_root(project_root, result)


def cmd_init_new_workspace(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    default_base = Path.home() / "orchestrator-workspaces"
    child_repos = detect_child_repos(project_root)
    result = {
        "default_workspace_base": str(default_base),
        "child_repos": child_repos,
        "child_repo_count": len(child_repos),
        "worktree_available": _git_available(),
        "is_git_repo": _path_exists(project_root, ".git"),
        "cwd_repo_name": Path(project_root).name,
    }
    return _with_project_root(project_root, result)


def cmd_init_list_workspaces(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    default_base = Path.home() / "orchestrator-workspaces"
    workspaces: list[dict[str, Any]] = []

    try:
        for entry in sorted(default_base.iterdir()):
            if not entry.is_dir():
                continue
            manifest_path = entry / "WORKSPACE.md"
            if not manifest_path.exists():
                continue

            strategy = "unknown"
            repo_count = 0
            try:
                manifest = manifest_path.read_text(encoding="utf-8")
            except OSError:
                manifest = ""
            if manifest:
                strategy_match = re.search(r"^Strategy:\s*(.+)$", manifest, re.M)
                if strategy_match:
                    strategy = strategy_match.group(1).strip()
                repo_count = len(
                    [
                        line
                        for line in manifest.splitlines()
                        if line.startswith("|") and "Repo" not in line and "---" not in line
                    ]
                )

            workspaces.append(
                {
                    "name": entry.name,
                    "path": str(entry),
                    "repo_count": repo_count,
                    "strategy": strategy,
                    "has_project": _path_exists(entry, ".planning/PROJECT.md"),
                }
            )
    except OSError:
        pass

    result = {
        "workspace_base": str(default_base),
        "workspaces": workspaces,
        "workspace_count": len(workspaces),
    }
    return _with_project_root(project_root, result)


def cmd_init_remove_workspace(cwd: str | Path, name: str | None, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    if not name:
        raise ValueError("workspace name required for init remove-workspace")

    default_base = Path.home() / "orchestrator-workspaces"
    workspace_path = default_base / name
    if not workspace_path.exists():
        raise ValueError(f"Workspace not found: {workspace_path}")

    manifest_path = workspace_path / "WORKSPACE.md"
    repos: list[dict[str, Any]] = []
    strategy = "unknown"
    if manifest_path.exists():
        try:
            manifest = manifest_path.read_text(encoding="utf-8")
        except OSError:
            manifest = ""
        if manifest:
            strategy_match = re.search(r"^Strategy:\s*(.+)$", manifest, re.M)
            if strategy_match:
                strategy = strategy_match.group(1).strip()
            for line in manifest.splitlines():
                match = re.match(r"^\|\s*(\S+)\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|$", line)
                if not match or match.group(1) == "Repo" or "---" in match.group(1):
                    continue
                repos.append(
                    {
                        "name": match.group(1),
                        "source": match.group(2),
                        "branch": match.group(3),
                        "strategy": match.group(4),
                    }
                )

    dirty_repos: list[str] = []
    for repo in repos:
        repo_path = workspace_path / repo["name"]
        if not repo_path.exists():
            continue
        if _git_dirty(repo_path):
            dirty_repos.append(repo["name"])

    result = {
        "workspace_name": name,
        "workspace_path": str(workspace_path),
        "has_manifest": manifest_path.exists(),
        "strategy": strategy,
        "repos": repos,
        "repo_count": len(repos),
        "dirty_repos": dirty_repos,
        "has_dirty_repos": bool(dirty_repos),
    }
    return _with_project_root(project_root, result)


def cmd_init_plan_phase(cwd: str | Path, phase: str | None, raw: bool = False) -> dict[str, Any]:
    if not phase:
        raise ValueError("phase required for init plan-phase")

    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    phase_info = find_phase_internal(project_root, phase)
    roadmap_phase = roadmap_get_phase(project_root, phase)
    if not phase_info and roadmap_phase.get("found"):
        phase_info = _fallback_phase_info(roadmap_phase)

    result = {
        "researcher_model": resolve_model(project_root, "orchestrator-phase-researcher"),
        "planner_model": resolve_model(project_root, "orchestrator-planner"),
        "checker_model": resolve_model(project_root, "orchestrator-plan-checker"),
        "research_enabled": config.get("research"),
        "plan_checker_enabled": config.get("plan_checker"),
        "nyquist_validation_enabled": config.get("nyquist_validation"),
        "commit_docs": config.get("commit_docs"),
        "text_mode": config.get("text_mode"),
        "phase_found": bool(phase_info),
        "phase_dir": phase_info.get("directory") if phase_info else None,
        "phase_number": phase_info.get("phase_number") if phase_info else None,
        "phase_name": phase_info.get("phase_name") if phase_info else None,
        "phase_slug": phase_info.get("phase_slug") if phase_info else None,
        "padded_phase": normalize_phase_name(phase_info["phase_number"]) if phase_info else None,
        "phase_req_ids": _extract_phase_requirements(roadmap_phase.get("section")),
        "has_research": bool(phase_info.get("has_research")) if phase_info else False,
        "has_context": bool(phase_info.get("has_context")) if phase_info else False,
        "has_reviews": bool(phase_info.get("has_reviews")) if phase_info else False,
        "has_plans": bool(phase_info.get("plans")) if phase_info else False,
        "plan_count": len(phase_info.get("plans", [])) if phase_info else 0,
        "planning_exists": _path_exists(project_root, ".planning"),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "state_path": _relative_posix(project_root, planning_paths(project_root)["state"]),
        "roadmap_path": _relative_posix(project_root, planning_paths(project_root)["roadmap"]),
        "requirements_path": _relative_posix(project_root, planning_paths(project_root)["requirements"]),
        "current_workstream": get_active_workstream(project_root),
    }

    if phase_info and phase_info.get("directory"):
        phase_dir = project_root / phase_info["directory"]
        if phase_dir.exists():
            result.update(_phase_artifact_paths(project_root, phase_info["directory"], phase_dir))

    return _with_project_root(project_root, result)


def cmd_init_verify_work(cwd: str | Path, phase: str | None, raw: bool = False) -> dict[str, Any]:
    if not phase:
        raise ValueError("phase required for init verify-work")

    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    phase_info = find_phase_internal(project_root, phase)
    roadmap_phase = roadmap_get_phase(project_root, phase)
    if not phase_info and roadmap_phase.get("found"):
        phase_info = _fallback_phase_info(roadmap_phase)

    result = {
        "planner_model": resolve_model(project_root, "orchestrator-planner"),
        "checker_model": resolve_model(project_root, "orchestrator-plan-checker"),
        "commit_docs": config.get("commit_docs"),
        "phase_found": bool(phase_info),
        "phase_dir": phase_info.get("directory") if phase_info else None,
        "phase_number": phase_info.get("phase_number") if phase_info else None,
        "phase_name": phase_info.get("phase_name") if phase_info else None,
        "has_verification": bool(phase_info.get("has_verification")) if phase_info else False,
        "active_workstream": get_active_workstream(project_root),
    }
    return _with_project_root(project_root, result)


def cmd_generate_slug(text: str | None, raw: bool = False) -> tuple[str | None, str | None]:
    slug = _generate_slug(text)
    payload = {"input": text, "slug": slug}
    rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    return rendered, slug if raw else None


def cmd_init_progress(cwd: str | Path, raw: bool = False) -> dict[str, Any]:
    project_root = _resolve_project_root(cwd)
    config = load_config(project_root)
    milestone = get_milestone_info(project_root)
    roadmap = roadmap_analyze(project_root)
    phases: list[dict[str, Any]] = []

    for phase in roadmap.get("phases", []):
        phase_number = phase["number"]
        phase_info = find_phase_internal(project_root, phase_number)
        phases.append(
            {
                **phase,
                "status": phase.get("disk_status"),
                "directory": phase_info.get("directory") if phase_info else None,
                "phase_slug": phase_info.get("phase_slug") if phase_info else _generate_slug(phase["name"]),
                "incomplete_plans": phase_info.get("incomplete_plans", []) if phase_info else [],
                "has_verification": bool(phase_info.get("has_verification")) if phase_info else False,
                "has_reviews": bool(phase_info.get("has_reviews")) if phase_info else False,
            }
        )

    paused_at = _extract_state_field(project_root, "Paused At")
    result = {
        "executor_model": resolve_model(project_root, "orchestrator-executor"),
        "planner_model": resolve_model(project_root, "orchestrator-planner"),
        "commit_docs": config.get("commit_docs"),
        "milestone_version": milestone["version"],
        "milestone_name": milestone["name"],
        "phases": phases,
        "phase_count": len(phases),
        "completed_count": roadmap.get("completed_phases", 0),
        "in_progress_count": roadmap.get("phase_count", 0) - roadmap.get("completed_phases", 0),
        "current_phase": roadmap.get("current_phase"),
        "next_phase": roadmap.get("next_phase"),
        "paused_at": paused_at,
        "has_work_in_progress": bool(roadmap.get("current_phase")),
        "all_complete": bool(roadmap.get("phase_count")) and roadmap.get("completed_phases", 0) == roadmap.get("phase_count"),
        "project_exists": _path_exists(project_root, ".planning/PROJECT.md"),
        "roadmap_exists": _path_exists(project_root, planning_paths(project_root)["roadmap"]),
        "state_exists": _path_exists(project_root, planning_paths(project_root)["state"]),
        "planning_exists": _path_exists(project_root, ".planning"),
        "recommended_actions": roadmap.get("recommended_actions", []),
        "waiting_signal": roadmap.get("waiting_signal"),
        "current_workstream": get_active_workstream(project_root),
    }
    return _with_project_root(project_root, result)


def _resolve_project_root(cwd: str | Path) -> Path:
    resolved = resolve_worktree_root(cwd)
    return find_project_root(resolved)


def _with_project_root(project_root: str | Path, result: dict[str, Any]) -> dict[str, Any]:
    output = dict(result)
    output["project_root"] = str(Path(project_root))
    agent_status = check_agents_installed(REPO_ROOT)
    output["agents_installed"] = agent_status["agents_installed"]
    output["missing_agents"] = agent_status["missing_agents"]
    return output


def _resolve_phase_info(project_root: str | Path, phase: str | None) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    phase_info = find_phase_internal(project_root, phase)
    roadmap_phase = roadmap_get_phase(project_root, phase) if phase else {"found": False}
    if phase_info and phase_info.get("archived"):
        if roadmap_phase.get("found"):
            phase_info = _fallback_phase_info(roadmap_phase)
    if not phase_info and roadmap_phase.get("found"):
        phase_info = _fallback_phase_info(roadmap_phase)
    return phase_info, roadmap_phase


def _generate_slug(text: str | None) -> str | None:
    if not text:
        return None
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or None


def _build_quick_id(now: datetime) -> str:
    yy = str(now.year)[-2:]
    mm = f"{now.month:02d}"
    dd = f"{now.day:02d}"
    date_str = yy + mm + dd
    seconds_since_midnight = now.hour * 3600 + now.minute * 60 + now.second
    time_blocks = seconds_since_midnight // 2
    time_encoded = _to_base36(time_blocks)
    return f"{date_str}-{time_encoded.zfill(3)}"


def _current_datetime() -> datetime:
    return datetime.now(timezone.utc)


def _to_base36(value: int) -> str:
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
    if value == 0:
        return "0"
    result = ""
    current = value
    while current > 0:
        current, remainder = divmod(current, 36)
        result = alphabet[remainder] + result
    return result


def _iso_timestamp(now: datetime) -> str:
    iso = now.astimezone(timezone.utc).isoformat()
    return iso.replace("+00:00", "Z")


def _count_directories(dir_path: Path) -> int:
    try:
        return len([entry for entry in dir_path.iterdir() if entry.is_dir()])
    except OSError:
        return 0


def _get_latest_completed_milestone(project_root: str | Path) -> dict[str, str] | None:
    milestones_dir = planning_root(project_root) / "milestones"
    if not milestones_dir.exists():
        return None

    candidates: list[tuple[tuple[int, ...], str]] = []
    try:
        for entry in milestones_dir.iterdir():
            if not entry.is_dir():
                continue
            match = re.match(r"^(v[\d.]+)-phases$", entry.name)
            if not match:
                continue
            version = match.group(1)
            candidates.append((_version_tuple(version), version))
    except OSError:
        return None

    if not candidates:
        return None

    _, version = sorted(candidates, key=lambda item: item[0], reverse=True)[0]
    return {"version": version, "name": version.removeprefix("v")}


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version))


def _extract_named_field(content: str, field_name: str) -> str | None:
    pattern = re.compile(rf"^{re.escape(field_name)}:\s*(.+)$", re.I | re.M)
    match = pattern.search(content)
    return match.group(1).strip() if match else None


def _read_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return None
    except json.JSONDecodeError:
        return None


def _truncate_phase_name(name: str, max_width: int = 20) -> str:
    if len(name) <= max_width:
        return name
    return name[: max_width - 1] + "…"


def _resolve_phase_dependencies(
    *,
    phases: list[dict[str, Any]],
    phase_number: str,
    depends_on: str | None,
) -> tuple[bool, list[str] | None]:
    if not depends_on or depends_on.strip().lower() == "none":
        return True, None

    dep_nums = re.findall(r"\d+(?:\.\d+)*", depends_on)
    completed_nums = {str(phase.get("number")) for phase in phases if phase.get("disk_status") == "complete"}
    return all(dep in completed_nums for dep in dep_nums), dep_nums


def _phase_depends_on(from_phase: str, to_phase: str, phases: list[dict[str, Any]]) -> bool:
    phase_map = {str(phase.get("number")): phase for phase in phases}

    def reaches(current: str, target: str, visited: set[str] | None = None) -> bool:
        visited = visited or set()
        if current in visited:
            return False
        visited.add(current)
        phase = phase_map.get(current)
        deps = phase.get("dep_phases") if phase else None
        if not deps:
            return False
        if target in deps:
            return True
        return any(reaches(dep, target, visited) for dep in deps)

    return reaches(from_phase, to_phase) or reaches(to_phase, from_phase)


def _phase_activity_details(project_root: str | Path, phase: dict[str, Any]) -> dict[str, Any]:
    details = {
        "last_activity": None,
        "is_active": False,
    }
    directory = phase.get("directory")
    if not directory:
        return details

    phase_dir = Path(project_root) / str(directory)
    if not phase_dir.exists():
        return details

    newest_mtime = 0.0
    try:
        for entry in phase_dir.iterdir():
            try:
                stat = entry.stat()
            except OSError:
                continue
            newest_mtime = max(newest_mtime, stat.st_mtime)
    except OSError:
        return details

    if newest_mtime > 0:
        dt = datetime.fromtimestamp(newest_mtime, tz=timezone.utc)
        details["last_activity"] = _iso_timestamp(dt)
        details["is_active"] = (datetime.now(timezone.utc).timestamp() - newest_mtime) < 300

    return details


def _git_available() -> bool:
    try:
        subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        return True
    except OSError:
        return False


def _git_dirty(path: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=path,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except OSError:
        return False

    return bool(result.stdout.strip())


def detect_child_repos(dir_path: str | Path) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    try:
        entries = sorted(Path(dir_path).iterdir(), key=lambda entry: entry.name)
    except OSError:
        return repos

    for entry in entries:
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        if not (entry / ".git").exists():
            continue
        repos.append(
            {
                "name": entry.name,
                "path": str(entry),
                "has_uncommitted": _git_dirty(entry),
            }
        )
    return repos


def _branch_name(config: dict[str, Any], milestone: dict[str, str], phase_info: dict[str, Any] | None) -> str | None:
    strategy = config.get("branching_strategy")
    if strategy == "phase":
        if not phase_info:
            return None
        template = str(config.get("phase_branch_template") or "")
        phase_slug = phase_info.get("phase_slug") or _generate_slug(phase_info.get("phase_name")) or "phase"
        return template.replace("{phase}", str(phase_info.get("phase_number") or "")).replace("{slug}", phase_slug)
    if strategy == "milestone":
        template = str(config.get("milestone_branch_template") or "")
        milestone_slug = _generate_slug(milestone["name"]) or "milestone"
        return template.replace("{milestone}", milestone["version"]).replace("{slug}", milestone_slug)
    return None


def _fallback_phase_info(roadmap_phase: dict[str, Any]) -> dict[str, Any]:
    phase_name = roadmap_phase.get("phase_name")
    return {
        "found": True,
        "directory": None,
        "phase_number": roadmap_phase.get("phase_number"),
        "phase_name": phase_name,
        "phase_slug": _generate_slug(phase_name) if phase_name else None,
        "plans": [],
        "summaries": [],
        "incomplete_plans": [],
        "has_research": False,
        "has_context": False,
        "has_verification": False,
        "has_reviews": False,
    }


def _extract_phase_requirements(section: str | None) -> str | None:
    if not section:
        return None

    match = re.search(r"^\*\*Requirements\*\*:[^\S\n]*([^\n]*)$", section, re.M)
    if not match:
        return None

    requirements = match.group(1).replace("[", "").replace("]", "")
    values = [part.strip() for part in requirements.split(",") if part.strip()]
    if not values:
        return None

    joined = ", ".join(values)
    return None if joined == "TBD" else joined


def _phase_artifact_paths(project_root: str | Path, phase_dir_name: str, phase_dir: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        files = [entry.name for entry in phase_dir.iterdir() if entry.is_file()]
    except OSError:
        return result

    for suffix, key in (
        ("-CONTEXT.md", "context_path"),
        ("CONTEXT.md", "context_path"),
        ("-RESEARCH.md", "research_path"),
        ("RESEARCH.md", "research_path"),
        ("-VERIFICATION.md", "verification_path"),
        ("VERIFICATION.md", "verification_path"),
        ("-UAT.md", "uat_path"),
        ("UAT.md", "uat_path"),
        ("-REVIEWS.md", "reviews_path"),
        ("REVIEWS.md", "reviews_path"),
    ):
        match = next((name for name in files if name == suffix or name.endswith(suffix)), None)
        if match and key not in result:
            result[key] = to_posix_path(Path(phase_dir_name) / match)

    return result


def _has_existing_code(project_root: str | Path) -> bool:
    code_extensions = {
        ".ts",
        ".js",
        ".py",
        ".go",
        ".rs",
        ".swift",
        ".java",
        ".kt",
        ".kts",
        ".c",
        ".cpp",
        ".h",
        ".cs",
        ".rb",
        ".php",
        ".dart",
        ".m",
        ".mm",
        ".scala",
        ".groovy",
        ".lua",
        ".r",
        ".R",
        ".zig",
        ".ex",
        ".exs",
        ".clj",
    }
    skip_dirs = {"node_modules", ".git", ".planning", ".codex", "__pycache__", "target", "dist", "build"}

    def walk(dir_path: Path, depth: int) -> bool:
        if depth > 3:
            return False
        try:
            entries = list(dir_path.iterdir())
        except OSError:
            return False

        for entry in entries:
            if entry.is_file() and entry.suffix in code_extensions:
                return True
            if entry.is_dir() and entry.name not in skip_dirs and walk(entry, depth + 1):
                return True
        return False

    return walk(Path(project_root), 0)


def _has_package_file(project_root: str | Path) -> bool:
    candidates = (
        "package.json",
        "requirements.txt",
        "Cargo.toml",
        "go.mod",
        "Package.swift",
        "build.gradle",
        "build.gradle.kts",
        "pom.xml",
        "Gemfile",
        "composer.json",
        "pubspec.yaml",
        "CMakeLists.txt",
        "Makefile",
        "build.zig",
        "mix.exs",
        "project.clj",
    )
    return any(_path_exists(project_root, candidate) for candidate in candidates)


def _tool_available(env_var: str, filename: str) -> bool:
    if os.environ.get(env_var):
        return True
    return (Path.home() / ".orchestrator" / filename).exists()


def _path_exists(project_root: str | Path, target_path: str | Path) -> bool:
    full_path = Path(target_path)
    if not full_path.is_absolute():
        full_path = Path(project_root) / full_path
    try:
        full_path.stat()
        return True
    except OSError:
        return False


def _relative_posix(project_root: str | Path, target_path: str | Path) -> str:
    path = Path(target_path)
    try:
        return to_posix_path(path.relative_to(Path(project_root)))
    except ValueError:
        return to_posix_path(path)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _extract_state_field(project_root: str | Path, field_name: str) -> str | None:
    state_path = planning_paths(project_root)["state"]
    try:
        content = state_path.read_text(encoding="utf-8")
    except OSError:
        return None

    pattern = re.compile(rf"^\*\*{re.escape(field_name)}:\*\*\s*(.+)$", re.I | re.M)
    match = pattern.search(content)
    if match:
        return match.group(1).strip()

    pattern = re.compile(rf"^{re.escape(field_name)}:\s*(.+)$", re.I | re.M)
    match = pattern.search(content)
    return match.group(1).strip() if match else None
