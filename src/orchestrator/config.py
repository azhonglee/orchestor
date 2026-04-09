from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from .core import is_git_ignored
from .core import planning_dir


CONFIG_DEFAULTS: dict[str, Any] = {
    "model_profile": "balanced",
    "commit_docs": True,
    "search_gitignored": False,
    "branching_strategy": "none",
    "phase_branch_template": "orchestrator/phase-{phase}-{slug}",
    "milestone_branch_template": "orchestrator/{milestone}-{slug}",
    "quick_branch_template": None,
    "research": True,
    "plan_checker": True,
    "verifier": True,
    "brave_search": False,
    "firecrawl": False,
    "exa_search": False,
    "parallelization": True,
    "nyquist_validation": True,
    "text_mode": False,
    "sub_repos": [],
    "resolve_model_ids": False,
    "context_window": 200000,
    "phase_naming": "sequential",
    "model_overrides": None,
    "agent_skills": {},
}

MISSING = object()


def load_config(project_root: str | Path) -> dict[str, Any]:
    config_path = planning_dir(project_root) / "config.json"
    try:
        raw = config_path.read_text()
        if not raw.strip():
            return deepcopy(CONFIG_DEFAULTS)
        loaded = json.loads(raw)
    except Exception:
        return deepcopy(CONFIG_DEFAULTS)

    if not isinstance(loaded, dict):
        return deepcopy(CONFIG_DEFAULTS)

    commit_docs = _read_value(loaded, "commit_docs", section="planning", field="commit_docs")
    if commit_docs is MISSING and is_git_ignored(project_root, ".planning/"):
        commit_docs = False
    if commit_docs is MISSING:
        commit_docs = CONFIG_DEFAULTS["commit_docs"]

    return {
        **deepcopy(CONFIG_DEFAULTS),
        "model_profile": _value_or_default(_read_value(loaded, "model_profile"), "model_profile"),
        "commit_docs": commit_docs,
        "search_gitignored": _value_or_default(
            _read_value(loaded, "search_gitignored", section="planning", field="search_gitignored"),
            "search_gitignored",
        ),
        "branching_strategy": _value_or_default(
            _read_value(loaded, "branching_strategy", section="git", field="branching_strategy"),
            "branching_strategy",
        ),
        "phase_branch_template": _value_or_default(
            _read_value(loaded, "phase_branch_template", section="git", field="phase_branch_template"),
            "phase_branch_template",
        ),
        "milestone_branch_template": _value_or_default(
            _read_value(loaded, "milestone_branch_template", section="git", field="milestone_branch_template"),
            "milestone_branch_template",
        ),
        "quick_branch_template": _value_or_default(
            _read_value(loaded, "quick_branch_template", section="git", field="quick_branch_template"),
            "quick_branch_template",
        ),
        "research": _value_or_default(_read_value(loaded, "research", section="workflow", field="research"), "research"),
        "plan_checker": _value_or_default(
            _read_value(loaded, "plan_checker", section="workflow", field="plan_check"),
            "plan_checker",
        ),
        "verifier": _value_or_default(_read_value(loaded, "verifier", section="workflow", field="verifier"), "verifier"),
        "brave_search": _value_or_default(_read_value(loaded, "brave_search"), "brave_search"),
        "firecrawl": _value_or_default(_read_value(loaded, "firecrawl"), "firecrawl"),
        "exa_search": _value_or_default(_read_value(loaded, "exa_search"), "exa_search"),
        "parallelization": _normalize_parallelization(loaded),
        "nyquist_validation": _value_or_default(
            _read_value(loaded, "nyquist_validation", section="workflow", field="nyquist_validation"),
            "nyquist_validation",
        ),
        "text_mode": _value_or_default(_read_value(loaded, "text_mode", section="workflow", field="text_mode"), "text_mode"),
        "sub_repos": _value_or_default(
            _read_value(loaded, "sub_repos", section="planning", field="sub_repos"),
            "sub_repos",
        ),
        "resolve_model_ids": _value_or_default(_read_value(loaded, "resolve_model_ids"), "resolve_model_ids"),
        "context_window": _value_or_default(_read_value(loaded, "context_window"), "context_window"),
        "phase_naming": _value_or_default(_read_value(loaded, "phase_naming"), "phase_naming"),
        "model_overrides": _js_truthy_or_default(loaded.get("model_overrides"), "model_overrides"),
        "agent_skills": _js_truthy_or_default(loaded.get("agent_skills"), "agent_skills"),
    }


def _read_value(
    loaded: dict[str, Any],
    key: str,
    *,
    section: str | None = None,
    field: str | None = None,
) -> Any:
    if key in loaded:
        return loaded[key]
    if section is None or field is None:
        return MISSING

    section_value = loaded.get(section)
    if isinstance(section_value, dict) and field in section_value:
        return section_value.get(field)

    return MISSING


def _value_or_default(value: Any, key: str) -> Any:
    if value is not MISSING and value is not None:
        return value
    return CONFIG_DEFAULTS[key]


def _js_truthy_or_default(value: Any, key: str) -> Any:
    if _is_js_truthy(value):
        return value
    return CONFIG_DEFAULTS[key]


def _is_js_truthy(value: Any) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, (int, float)) and value == 0:
        return False
    if isinstance(value, str) and value == "":
        return False
    return True


def _normalize_parallelization(loaded: dict[str, Any]) -> bool:
    value = loaded.get("parallelization")
    if isinstance(value, bool):
        return value
    if isinstance(value, dict) and isinstance(value.get("enabled"), bool):
        return value["enabled"]
    return CONFIG_DEFAULTS["parallelization"]
