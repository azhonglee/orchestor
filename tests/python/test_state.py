from __future__ import annotations

import json
from pathlib import Path

from orchestrator.state import cmd_state_get
from orchestrator.state import cmd_state_json
from orchestrator.state import cmd_state_load
from orchestrator.state import cmd_state_snapshot
from orchestrator.state import state_extract_field


def _write_state_fixture(tmp_path: Path, content: str) -> None:
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir()
    (planning_dir / "STATE.md").write_text(content)


def test_state_extract_field_supports_bold_and_plain_labels() -> None:
    content = "\n".join(
        [
            "**Current Phase:** 3",
            "Status: Executing",
            "## Current Phase",
            "body",
        ]
    )

    assert state_extract_field(content, "Current Phase") == "3"
    assert state_extract_field(content, "Status") == "Executing"
    assert state_extract_field(content, "Missing") is None


def test_cmd_state_load_returns_state_shape_and_raw_lines(tmp_path: Path) -> None:
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir()
    (planning_dir / "config.json").write_text(
        json.dumps(
            {
                "model_profile": "fast",
                "planning": {"commit_docs": None},
                "git": {"branching_strategy": "phase"},
                "workflow": {"plan_check": False},
            }
        )
    )
    (planning_dir / "ROADMAP.md").write_text("# roadmap\n")
    (planning_dir / "STATE.md").write_text("Status: Planning\n")

    json_text, raw_text = cmd_state_load(tmp_path)
    assert raw_text is None
    assert json_text is not None

    payload = json.loads(json_text)
    assert payload["config"]["model_profile"] == "fast"
    assert payload["config"]["commit_docs"] is None
    assert payload["config"]["branching_strategy"] == "phase"
    assert payload["config"]["plan_checker"] is False
    assert payload["state_exists"] is True
    assert payload["roadmap_exists"] is True
    assert payload["config_exists"] is True
    assert payload["state_raw"] == "Status: Planning\n"

    _, raw_text = cmd_state_load(tmp_path, raw=True)
    assert raw_text == "\n".join(
        [
            "model_profile=fast",
            "commit_docs=null",
            "branching_strategy=phase",
            "phase_branch_template=orchestrator/phase-{phase}-{slug}",
            "milestone_branch_template=orchestrator/{milestone}-{slug}",
            "parallelization=true",
            "research=true",
            "plan_checker=false",
            "verifier=true",
            "config_exists=true",
            "roadmap_exists=true",
            "state_exists=true",
        ]
    )


def test_cmd_state_get_returns_fields_sections_and_raw_text(tmp_path: Path) -> None:
    content = "\n".join(
        [
            "**Current Phase:** 2",
            "Status: Executing",
            "## Progress",
            "- 50%",
            "",
            "## Notes",
            "keep going",
        ]
    )
    _write_state_fixture(tmp_path, content)

    json_text, raw_text = cmd_state_get(tmp_path, "Current Phase")
    assert raw_text == "2"
    assert json.loads(json_text or "{}") == {"Current Phase": "2"}

    json_text, raw_text = cmd_state_get(tmp_path, "Progress")
    assert raw_text == "- 50%"
    assert json.loads(json_text or "{}") == {"Progress": "- 50%"}

    json_text, raw_text = cmd_state_get(tmp_path)
    assert raw_text == content
    assert json.loads(json_text or "{}") == {"content": content}


def test_cmd_state_snapshot_parses_current_state_sections(tmp_path: Path) -> None:
    content = "\n".join(
        [
            "**Current Phase:** 3",
            "**Current Phase Name:** Execution",
            "**Total Phases:** 5",
            "**Current Plan:** 2",
            "**Total Plans in Phase:** 4",
            "Status: Executing",
            "Progress: 40%",
            "Last Activity: 2026-03-29",
            "Last Activity Description: Applied state migration",
            "Paused At: 2026-03-28T10:00:00Z",
            "",
            "## Decisions Made",
            "| Phase | Summary | Rationale |",
            "| --- | --- | --- |",
            "| 1 | use python | easier to evolve |",
            "| 2 | keep .planning | preserve contract |",
            "",
            "## Blockers",
            "- waiting on review",
            "- missing fixture",
            "",
            "## Session",
            "**Last Date:** 2026-03-29",
            "**Stopped At:** 2026-03-28",
            "Resume File: resume.md",
        ]
    )
    _write_state_fixture(tmp_path, content)

    json_text, raw_text = cmd_state_snapshot(tmp_path)
    assert raw_text is None
    assert json_text is not None

    payload = json.loads(json_text)
    assert payload["current_phase"] == "3"
    assert payload["current_phase_name"] == "Execution"
    assert payload["total_phases"] == 5
    assert payload["current_plan"] == "2"
    assert payload["total_plans_in_phase"] == 4
    assert payload["status"] == "Executing"
    assert payload["progress_percent"] == 40
    assert payload["last_activity"] == "2026-03-29"
    assert payload["last_activity_desc"] == "Applied state migration"
    assert payload["paused_at"] == "2026-03-28T10:00:00Z"
    assert payload["decisions"] == [
        {"phase": "1", "summary": "use python", "rationale": "easier to evolve"},
        {"phase": "2", "summary": "keep .planning", "rationale": "preserve contract"},
    ]
    assert payload["blockers"] == ["waiting on review", "missing fixture"]
    assert payload["session"] == {
        "last_date": "2026-03-29",
        "stopped_at": "2026-03-28",
        "resume_file": "resume.md",
    }

    _, raw_text = cmd_state_snapshot(tmp_path, raw=True)
    assert raw_text == json.dumps(payload, indent=2, ensure_ascii=False)


def test_cmd_state_json_returns_existing_frontmatter_and_raw_json(tmp_path: Path) -> None:
    content = "\n".join(
        [
            "---",
            "gsd_state_version: 1.0",
            "current_phase: 4",
            "current_phase_name: Build",
            "current_plan: 2",
            "status: executing",
            "progress:",
            "  total_phases: 5",
            "  completed_phases: 3",
            "  total_plans: 4",
            "  completed_plans: 2",
            "  percent: 60",
            "---",
            "",
            "body",
        ]
    )
    _write_state_fixture(tmp_path, content)

    json_text, raw_text = cmd_state_json(tmp_path)
    assert raw_text is None
    assert json_text is not None

    payload = json.loads(json_text)
    assert payload == {
        "gsd_state_version": "1.0",
        "current_phase": "4",
        "current_phase_name": "Build",
        "current_plan": "2",
        "status": "executing",
        "progress": {
            "total_phases": 5,
            "completed_phases": 3,
            "total_plans": 4,
            "completed_plans": 2,
            "percent": 60,
        },
    }

    _, raw_text = cmd_state_json(tmp_path, raw=True)
    assert raw_text == json.dumps(payload, indent=2, ensure_ascii=False)


def test_cmd_state_json_builds_frontmatter_when_missing(tmp_path: Path) -> None:
    content = "\n".join(
        [
            "**Current Phase:** 3",
            "**Current Phase Name:** Execution",
            "**Current Plan:** 2",
            "**Total Phases:** 5",
            "**Total Plans in Phase:** 4",
            "Status: Executing",
            "Progress: 40%",
            "Last Activity: 2026-03-29",
            "Paused At: 2026-03-28T10:00:00Z",
        ]
    )
    _write_state_fixture(tmp_path, content)

    json_text, raw_text = cmd_state_json(tmp_path)
    assert raw_text is None
    assert json_text is not None

    payload = json.loads(json_text)
    assert payload["gsd_state_version"] == "1.0"
    assert payload["current_phase"] == "3"
    assert payload["current_phase_name"] == "Execution"
    assert payload["current_plan"] == "2"
    assert payload["status"] == "paused"
    assert payload["paused_at"] == "2026-03-28T10:00:00Z"
    assert payload["last_activity"] == "2026-03-29"
    assert payload["progress"] == {
        "total_phases": 5,
        "total_plans": 4,
        "percent": 40,
    }
    assert "last_updated" in payload

    _, raw_text = cmd_state_json(tmp_path, raw=True)
    raw_payload = json.loads(raw_text or "{}")
    assert raw_payload["last_updated"] != ""
    raw_payload.pop("last_updated")
    payload_without_timestamp = dict(payload)
    payload_without_timestamp.pop("last_updated")
    assert raw_payload == payload_without_timestamp
