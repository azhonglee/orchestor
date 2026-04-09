from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timezone

import orchestrator.init as init_mod


def _seed_agents(tmp_path: Path, monkeypatch) -> None:
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    for agent_name in init_mod.MODEL_PROFILES:
        (agents_dir / f"{agent_name}.md").write_text(f"# {agent_name}\n", encoding="utf-8")
    monkeypatch.setattr(init_mod, "REPO_ROOT", tmp_path)


def _write_planning_root(tmp_path: Path) -> Path:
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir(parents=True)
    return planning_dir


def _write_roadmap(planning_dir: Path) -> None:
    roadmap = "\n".join(
        [
            "# Roadmap",
            "",
            "## v1.2.3 Example Milestone",
            "",
            "### Phase 1: Discovery",
            "",
            "**Goal:** Understand the problem",
            "",
            "**Success Criteria**:",
            "1. Document scope",
            "2. Identify constraints",
            "",
            "**Requirements**: [REQ-1, REQ-2]",
            "",
            "### Phase 2: Build",
            "",
            "**Goal:** Ship the implementation",
            "",
            "**Success Criteria**:",
            "1. Implement the feature",
        ]
    )
    (planning_dir / "ROADMAP.md").write_text(roadmap, encoding="utf-8")


def _write_state(planning_dir: Path, content: str) -> None:
    (planning_dir / "STATE.md").write_text(content, encoding="utf-8")


def _write_config(planning_dir: Path, payload: dict[str, object]) -> None:
    (planning_dir / "config.json").write_text(json.dumps(payload), encoding="utf-8")


def test_init_new_project_reports_brownfield_and_search_availability(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    project_root.mkdir()
    _write_planning_root(project_root)
    (project_root / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (project_root / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("BRAVE_API_KEY", "brave")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "firecrawl")
    monkeypatch.setenv("EXA_API_KEY", "exa")

    result = init_mod.cmd_init_new_project(project_root)

    assert result["project_root"] == str(project_root)
    assert result["agents_installed"] is True
    assert result["missing_agents"] == []
    assert result["project_exists"] is False
    assert result["planning_exists"] is True
    assert result["has_existing_code"] is True
    assert result["has_package_file"] is True
    assert result["is_brownfield"] is True
    assert result["needs_codebase_map"] is True
    assert result["brave_search_available"] is True
    assert result["firecrawl_available"] is True
    assert result["exa_search_available"] is True
    assert result["project_path"] == ".planning/PROJECT.md"
    assert result["researcher_model"]
    assert result["synthesizer_model"]
    assert result["roadmapper_model"]


def test_init_resume_reports_interrupted_agent_and_paths(tmp_path: Path, monkeypatch) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"planning": {"commit_docs": False}})
    _write_roadmap(planning_dir)
    _write_state(planning_dir, "Paused At: 2026-03-29T12:00:00Z\n")
    (planning_dir / "current-agent-id.txt").write_text("agent-123\n", encoding="utf-8")

    result = init_mod.cmd_init_resume(project_root)

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is False
    assert result["planning_exists"] is True
    assert result["state_exists"] is True
    assert result["roadmap_exists"] is True
    assert result["project_exists"] is False
    assert result["has_interrupted_agent"] is True
    assert result["interrupted_agent_id"] == "agent-123"
    assert result["state_path"] == ".planning/STATE.md"
    assert result["roadmap_path"] == ".planning/ROADMAP.md"
    assert result["project_path"] == ".planning/PROJECT.md"


def test_init_execute_phase_falls_back_to_roadmap_and_parses_requirements(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(
        planning_dir,
        {
            "model_profile": "balanced",
            "branching_strategy": "phase",
            "commit_docs": True,
        },
    )
    _write_roadmap(planning_dir)
    _write_state(planning_dir, "milestone: v1.2.3\n")

    result = init_mod.cmd_init_execute_phase(project_root, "1")

    assert result["project_root"] == str(project_root)
    assert result["phase_found"] is True
    assert result["phase_dir"] is None
    assert result["phase_number"] == "1"
    assert result["phase_name"] == "Discovery"
    assert result["phase_slug"] == "discovery"
    assert result["phase_req_ids"] == "REQ-1, REQ-2"
    assert result["branch_name"] == "orchestrator/phase-1-discovery"
    assert result["executor_model"] == "sonnet"
    assert result["verifier_model"] == "sonnet"
    assert result["state_path"] == ".planning/STATE.md"
    assert result["roadmap_path"] == ".planning/ROADMAP.md"
    assert result["config_path"] == ".planning/config.json"
    assert result["plan_count"] == 0
    assert result["incomplete_count"] == 0


def test_init_plan_phase_includes_artifact_paths_and_flags(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(
        planning_dir,
        {
            "research": True,
            "plan_checker": False,
            "nyquist_validation": False,
            "text_mode": True,
            "commit_docs": False,
            "model_profile": "budget",
        },
    )
    _write_roadmap(planning_dir)
    _write_state(planning_dir, "milestone: v1.2.3\n")

    phase_dir = planning_dir / "phases" / "01-discovery"
    phase_dir.mkdir(parents=True)
    for filename in (
        "PLAN.md",
        "SUMMARY.md",
        "RESEARCH.md",
        "CONTEXT.md",
        "VERIFICATION.md",
        "UAT.md",
        "REVIEWS.md",
    ):
        (phase_dir / filename).write_text(f"# {filename}\n", encoding="utf-8")

    result = init_mod.cmd_init_plan_phase(project_root, "1")

    assert result["project_root"] == str(project_root)
    assert result["phase_found"] is True
    assert result["phase_dir"] == ".planning/phases/01-discovery"
    assert result["phase_number"] == "01"
    assert result["phase_name"] == "discovery"
    assert result["padded_phase"] == "01"
    assert result["phase_req_ids"] == "REQ-1, REQ-2"
    assert result["research_enabled"] is True
    assert result["plan_checker_enabled"] is False
    assert result["nyquist_validation_enabled"] is False
    assert result["text_mode"] is True
    assert result["commit_docs"] is False
    assert result["plan_count"] == 1
    assert result["has_plans"] is True
    assert result["has_research"] is True
    assert result["has_context"] is True
    assert result["has_reviews"] is True
    assert result["context_path"] == ".planning/phases/01-discovery/CONTEXT.md"
    assert result["research_path"] == ".planning/phases/01-discovery/RESEARCH.md"
    assert result["verification_path"] == ".planning/phases/01-discovery/VERIFICATION.md"
    assert result["uat_path"] == ".planning/phases/01-discovery/UAT.md"
    assert result["reviews_path"] == ".planning/phases/01-discovery/REVIEWS.md"


def test_init_verify_work_reports_phase_verification_status(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True})
    _write_roadmap(planning_dir)

    result = init_mod.cmd_init_verify_work(project_root, "1")

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is True
    assert result["phase_found"] is True
    assert result["phase_dir"] is None
    assert result["phase_number"] == "1"
    assert result["phase_name"] == "Discovery"
    assert result["has_verification"] is False
    assert result["planner_model"] == "opus"
    assert result["checker_model"] == "sonnet"


def test_init_progress_summarizes_current_milestone_and_phase_states(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True})
    _write_roadmap(planning_dir)
    _write_state(planning_dir, "milestone: v1.2.3\nPaused At: 2026-03-29T12:00:00Z\n")

    complete_phase = planning_dir / "phases" / "01-discovery"
    complete_phase.mkdir(parents=True)
    (complete_phase / "PLAN.md").write_text("# plan\n", encoding="utf-8")
    (complete_phase / "SUMMARY.md").write_text("# summary\n", encoding="utf-8")
    (complete_phase / "CONTEXT.md").write_text("# context\n", encoding="utf-8")

    planned_phase = planning_dir / "phases" / "02-build"
    planned_phase.mkdir(parents=True)
    (planned_phase / "PLAN.md").write_text("# plan\n", encoding="utf-8")

    result = init_mod.cmd_init_progress(project_root)

    assert result["project_root"] == str(project_root)
    assert result["milestone_version"] == "v1.2.3"
    assert result["milestone_name"] == "Example Milestone"
    assert result["phase_count"] == 2
    assert result["completed_count"] == 1
    assert result["in_progress_count"] == 1
    assert result["current_phase"] == "2"
    assert result["next_phase"] is None
    assert result["paused_at"] == "2026-03-29T12:00:00Z"
    assert result["has_work_in_progress"] is True
    assert result["all_complete"] is False
    assert result["project_exists"] is False
    assert result["roadmap_exists"] is True
    assert result["state_exists"] is True
    assert len(result["phases"]) == 2
    assert result["phases"][0]["directory"] == ".planning/phases/01-discovery"
    assert result["phases"][0]["phase_slug"] == "discovery"
    assert result["phases"][1]["directory"] == ".planning/phases/02-build"
    assert result["phases"][1]["status"] == "planned"


def test_init_new_milestone_reports_latest_completed_milestone_and_archive_path(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": False, "research": True})
    _write_roadmap(planning_dir)
    (planning_dir / "phases" / "01-discovery").mkdir(parents=True)
    (planning_dir / "phases" / "02-build").mkdir(parents=True)
    (planning_dir / "milestones" / "v1.4.0-phases").mkdir(parents=True)
    (planning_dir / "milestones" / "v1.10.0-phases").mkdir(parents=True)

    result = init_mod.cmd_init_new_milestone(project_root)

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is False
    assert result["research_enabled"] is True
    assert result["current_milestone"] == "v1.2.3"
    assert result["current_milestone_name"] == "Example Milestone"
    assert result["latest_completed_milestone"] == "v1.10.0"
    assert result["latest_completed_milestone_name"] == "1.10.0"
    assert result["phase_dir_count"] == 2
    assert result["phase_archive_path"] == ".planning/milestones/v1.10.0-phases"
    assert result["roadmap_exists"] is True
    assert result["state_exists"] is False


def test_init_quick_uses_monkeypatched_datetime_and_branch_template(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True, "quick_branch_template": "quick/{num}/{slug}"})
    fixed_now = datetime(2026, 3, 29, 12, 34, 56, tzinfo=timezone.utc)
    monkeypatch.setattr(init_mod, "_current_datetime", lambda: fixed_now)

    result = init_mod.cmd_init_quick(project_root, "Ship Auth")

    expected_quick_id = f"260329-{init_mod._to_base36((12 * 3600 + 34 * 60 + 56) // 2).zfill(3)}"
    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is True
    assert result["quick_id"] == expected_quick_id
    assert result["slug"] == "ship-auth"
    assert result["description"] == "Ship Auth"
    assert result["date"] == "2026-03-29"
    assert result["timestamp"] == "2026-03-29T12:34:56Z"
    assert result["branch_name"] == f"quick/{expected_quick_id}/ship-auth"
    assert result["task_dir"] == f".planning/quick/{expected_quick_id}-ship-auth"


def test_init_phase_op_reports_artifacts_and_workstream(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    workstream_dir = planning_dir / "workstreams" / "alpha"
    workstream_dir.mkdir(parents=True)
    _write_config(
        workstream_dir,
        {
            "commit_docs": True,
            "brave_search": True,
            "firecrawl": False,
            "exa_search": True,
        },
    )
    _write_roadmap(workstream_dir)
    (planning_dir / "active-workstream").write_text("alpha\n", encoding="utf-8")
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")
    phase_dir = workstream_dir / "phases" / "01-discovery"
    phase_dir.mkdir(parents=True)
    for filename in ("01-PLAN.md", "01-RESEARCH.md", "01-CONTEXT.md", "01-REVIEWS.md"):
        (phase_dir / filename).write_text(f"# {filename}\n", encoding="utf-8")

    result = init_mod.cmd_init_phase_op(project_root, "1")

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is True
    assert result["brave_search"] is True
    assert result["firecrawl"] is False
    assert result["exa_search"] is True
    assert result["phase_found"] is True
    assert result["phase_dir"] == ".planning/workstreams/alpha/phases/01-discovery"
    assert result["phase_number"] == "01"
    assert result["phase_name"] == "discovery"
    assert result["phase_slug"] == "discovery"
    assert result["padded_phase"] == "01"
    assert result["phase_req_ids"] == "REQ-1, REQ-2"
    assert result["has_research"] is True
    assert result["has_context"] is True
    assert result["has_reviews"] is True
    assert result["has_plans"] is True
    assert result["plan_count"] == 1
    assert result["current_workstream"] == "alpha"
    assert result["context_path"] == ".planning/workstreams/alpha/phases/01-discovery/01-CONTEXT.md"
    assert result["research_path"] == ".planning/workstreams/alpha/phases/01-discovery/01-RESEARCH.md"
    assert result["reviews_path"] == ".planning/workstreams/alpha/phases/01-discovery/01-REVIEWS.md"


def test_init_todos_filters_by_area_and_counts(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True})
    pending_dir = planning_dir / "todos" / "pending"
    pending_dir.mkdir(parents=True)
    (planning_dir / "todos" / "completed").mkdir(parents=True)
    (pending_dir / "a.md").write_text("created: 2026-03-29\ntitle: Alpha\narea: backend\n", encoding="utf-8")
    (pending_dir / "b.md").write_text("created: 2026-03-29\ntitle: Beta\narea: frontend\n", encoding="utf-8")

    result = init_mod.cmd_init_todos(project_root, "backend")

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is True
    assert result["todo_count"] == 1
    assert result["area_filter"] == "backend"
    assert result["todos"] == [
        {
            "file": "a.md",
            "created": "2026-03-29",
            "title": "Alpha",
            "area": "backend",
            "path": ".planning/todos/pending/a.md",
        }
    ]
    assert result["pending_dir"] == ".planning/todos/pending"
    assert result["completed_dir"] == ".planning/todos/completed"


def test_init_milestone_op_counts_completed_phases_and_archives(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": False})
    _write_roadmap(planning_dir)
    _write_state(planning_dir, "milestone: v1.2.3\n")
    complete_phase = planning_dir / "phases" / "01-discovery"
    complete_phase.mkdir(parents=True)
    (complete_phase / "01-SUMMARY.md").write_text("# summary\n", encoding="utf-8")
    (planning_dir / "phases" / "02-build").mkdir(parents=True)
    (planning_dir / "archive" / "v1.0.0").mkdir(parents=True)

    result = init_mod.cmd_init_milestone_op(project_root)

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is False
    assert result["milestone_version"] == "v1.2.3"
    assert result["phase_count"] == 2
    assert result["completed_phases"] == 1
    assert result["all_phases_complete"] is False
    assert result["archived_milestones"] == ["v1.0.0"]
    assert result["archive_count"] == 1
    assert result["archive_exists"] is True


def test_init_map_codebase_reports_existing_maps(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True, "search_gitignored": False, "parallelization": "parallel"})
    codebase_dir = planning_dir / "codebase"
    codebase_dir.mkdir(parents=True)
    (codebase_dir / "architecture.md").write_text("# map\n", encoding="utf-8")
    (codebase_dir / "README.md").write_text("# readme\n", encoding="utf-8")

    result = init_mod.cmd_init_map_codebase(project_root)

    assert result["project_root"] == str(project_root)
    assert result["commit_docs"] is True
    assert result["search_gitignored"] is False
    assert result["parallelization"] is True
    assert result["mapper_model"] == "haiku"
    assert result["existing_maps"] == ["README.md", "architecture.md"]
    assert result["has_maps"] is True
    assert result["codebase_dir"] == ".planning/codebase"
    assert result["codebase_dir_exists"] is True


def test_init_manager_reports_recommendations_and_waiting_signal(
    tmp_path: Path, monkeypatch
) -> None:
    codex_home = tmp_path / "codex-home"
    (codex_home / "orchestrator").mkdir(parents=True)
    (codex_home / "orchestrator" / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True})
    _write_roadmap(planning_dir)
    _write_state(planning_dir, "milestone: v1.2.3\n")
    (planning_dir / "WAITING.json").write_text(json.dumps({"state": "waiting"}), encoding="utf-8")
    complete_phase = planning_dir / "phases" / "01-discovery"
    complete_phase.mkdir(parents=True)
    (complete_phase / "01-PLAN.md").write_text("# plan\n", encoding="utf-8")
    (complete_phase / "01-SUMMARY.md").write_text("# summary\n", encoding="utf-8")
    (planning_dir / "phases" / "02-build").mkdir(parents=True)

    result = init_mod.cmd_init_manager(project_root)

    assert result["project_root"] == str(project_root)
    assert result["milestone_version"] == "v1.2.3"
    assert result["phase_count"] == 2
    assert result["completed_count"] == 1
    assert result["all_complete"] is False
    assert result["waiting_signal"] == {"state": "waiting"}
    assert result["recommended_actions"][0]["action"] == "discuss"
    assert result["recommended_actions"][0]["command"] == "$oct-discuss-phase 2"
    assert result["phases"][0]["display_name"] == "Discovery"


def test_init_new_workspace_reports_child_repos_and_git_availability(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    project_root = tmp_path / "project"
    planning_dir = _write_planning_root(project_root)
    _write_config(planning_dir, {"commit_docs": True})
    (project_root / ".git").mkdir()
    child_a = project_root / "alpha"
    child_b = project_root / "beta"
    child_a.mkdir()
    child_b.mkdir()
    (child_a / ".git").mkdir()
    (child_b / ".git").mkdir()
    monkeypatch.setattr(init_mod, "_git_dirty", lambda path: path.name == "alpha")

    result = init_mod.cmd_init_new_workspace(project_root)

    assert result["project_root"] == str(project_root)
    assert result["default_workspace_base"].endswith("orchestrator-workspaces")
    assert result["child_repo_count"] == 2
    assert [repo["name"] for repo in result["child_repos"]] == ["alpha", "beta"]
    assert result["child_repos"][0]["has_uncommitted"] is True
    assert result["child_repos"][1]["has_uncommitted"] is False
    assert result["worktree_available"] is True
    assert result["is_git_repo"] is True
    assert result["cwd_repo_name"] == "project"


def test_init_list_workspaces_lists_workspace_manifest(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    monkeypatch.setattr(init_mod.Path, "home", lambda: tmp_path)
    workspace_base = tmp_path / "orchestrator-workspaces"
    workspace_dir = workspace_base / "alpha"
    workspace_dir.mkdir(parents=True)
    (workspace_dir / "WORKSPACE.md").write_text(
        "\n".join(
            [
                "Strategy: shared",
                "",
                "| Repo | Source | Branch | Strategy |",
                "| alpha | git@example.com:org/alpha | main | shared |",
            ]
        ),
        encoding="utf-8",
    )
    (workspace_dir / ".planning" / "PROJECT.md").parent.mkdir(parents=True)
    (workspace_dir / ".planning" / "PROJECT.md").write_text("# project\n", encoding="utf-8")

    result = init_mod.cmd_init_list_workspaces(tmp_path)

    assert result["project_root"] == str(tmp_path)
    assert result["workspace_base"] == str(workspace_base)
    assert result["workspace_count"] == 1
    assert result["workspaces"][0]["name"] == "alpha"
    assert result["workspaces"][0]["path"] == str(workspace_dir)
    assert result["workspaces"][0]["repo_count"] == 1
    assert result["workspaces"][0]["strategy"] == "shared"
    assert result["workspaces"][0]["has_project"] is True


def test_init_remove_workspace_parses_repos_and_dirty_repos(
    tmp_path: Path, monkeypatch
) -> None:
    _seed_agents(tmp_path, monkeypatch)
    monkeypatch.setattr(init_mod.Path, "home", lambda: tmp_path)
    workspace_base = tmp_path / "orchestrator-workspaces"
    workspace_dir = workspace_base / "alpha"
    repo_dir = workspace_dir / "service-a"
    repo_dir.mkdir(parents=True)
    (repo_dir / ".git").mkdir()
    (workspace_dir / "WORKSPACE.md").write_text(
        "\n".join(
            [
                "Strategy: shared",
                "",
                "| service-a | git@example.com:org/service-a | main | shared |",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(init_mod, "_git_dirty", lambda path: path.name == "service-a")

    result = init_mod.cmd_init_remove_workspace(tmp_path, "alpha")

    assert result["project_root"] == str(tmp_path)
    assert result["workspace_name"] == "alpha"
    assert result["workspace_path"] == str(workspace_dir)
    assert result["has_manifest"] is True
    assert result["strategy"] == "shared"
    assert result["repo_count"] == 1
    assert result["dirty_repos"] == ["service-a"]
    assert result["has_dirty_repos"] is True
