from pathlib import Path

from orchestrator.config import CONFIG_DEFAULTS
from orchestrator.config import load_config


def test_config_defaults_include_task2_flags() -> None:
    assert {
        "model_profile",
        "commit_docs",
        "search_gitignored",
        "branching_strategy",
        "phase_branch_template",
        "milestone_branch_template",
        "quick_branch_template",
        "research",
        "plan_checker",
        "verifier",
        "parallelization",
        "brave_search",
        "firecrawl",
        "exa_search",
        "nyquist_validation",
        "text_mode",
        "sub_repos",
        "resolve_model_ids",
        "context_window",
        "phase_naming",
        "model_overrides",
        "agent_skills",
    }.issubset(CONFIG_DEFAULTS)


def test_load_config_returns_defaults_when_missing(tmp_path: Path) -> None:
    config = load_config(tmp_path)

    assert config["model_profile"] == "balanced"
    assert config["commit_docs"] is True
    assert config["research"] is True
    assert config["plan_checker"] is True
    assert config["parallelization"] is True
    assert config["nyquist_validation"] is True
    assert config["text_mode"] is False


def test_load_config_falls_back_to_defaults_for_invalid_json(tmp_path: Path) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    (config_path / "config.json").write_text("{invalid json")

    config = load_config(tmp_path)

    assert config == CONFIG_DEFAULTS


def test_load_config_normalizes_nested_project_config(tmp_path: Path) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    (config_path / "config.json").write_text(
        """
        {
          "model_profile": "fast",
          "parallelization": {"enabled": false},
          "git": {
            "branching_strategy": "phase",
            "phase_branch_template": "custom/{phase}"
          },
          "workflow": {
            "research": false,
            "plan_check": false,
            "verifier": false,
            "nyquist_validation": false,
            "text_mode": true
          },
          "planning": {
            "commit_docs": false,
            "search_gitignored": true,
            "sub_repos": ["packages/sdk"]
          },
          "agent_skills": {
            "planner": ["requirements-analysis"]
          }
        }
        """
    )

    config = load_config(tmp_path)

    assert config["model_profile"] == "fast"
    assert config["commit_docs"] is False
    assert config["search_gitignored"] is True
    assert config["branching_strategy"] == "phase"
    assert config["phase_branch_template"] == "custom/{phase}"
    assert config["research"] is False
    assert config["plan_checker"] is False
    assert config["verifier"] is False
    assert config["nyquist_validation"] is False
    assert config["parallelization"] is False
    assert config["text_mode"] is True
    assert config["sub_repos"] == ["packages/sdk"]
    assert config["agent_skills"] == {"planner": ["requirements-analysis"]}
    assert "git" not in config
    assert "workflow" not in config
    assert "planning" not in config


def test_load_config_defaults_commit_docs_to_false_when_planning_is_gitignored(
    tmp_path: Path,
    monkeypatch,
) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    (config_path / "config.json").write_text("{}")

    monkeypatch.setattr("orchestrator.config.is_git_ignored", lambda *_args, **_kwargs: True)

    config = load_config(tmp_path)

    assert config["commit_docs"] is False


def test_load_config_preserves_explicit_null_commit_docs(tmp_path: Path, monkeypatch) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    (config_path / "config.json").write_text('{"planning": {"commit_docs": null}}')

    monkeypatch.setattr("orchestrator.config.is_git_ignored", lambda *_args, **_kwargs: True)

    config = load_config(tmp_path)

    assert config["commit_docs"] is None


def test_load_config_falls_back_to_defaults_for_read_errors(tmp_path: Path, monkeypatch) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    target = config_path / "config.json"
    target.write_text("{}")

    def raise_permission_error(*_args: object, **_kwargs: object) -> str:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_text", raise_permission_error)

    config = load_config(tmp_path)

    assert config == CONFIG_DEFAULTS


def test_load_config_normalizes_nested_runtime_sections(tmp_path: Path) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    (config_path / "config.json").write_text(
        (
            '{"workflow": {"plan_check": false, "text_mode": true, "verifier": false}, '
            '"git": {"branching_strategy": "worktree"}, '
            '"parallelization": {"enabled": false}}'
        )
    )

    config = load_config(tmp_path)

    assert config["plan_checker"] is False
    assert config["text_mode"] is True
    assert config["verifier"] is False
    assert config["branching_strategy"] == "worktree"
    assert config["parallelization"] is False


def test_load_config_preserves_explicit_non_null_runtime_values(tmp_path: Path) -> None:
    config_path = tmp_path / ".planning"
    config_path.mkdir()
    (config_path / "config.json").write_text(
        (
            '{"model_profile": false, "context_window": true, '
            '"git": {"branching_strategy": 7, "quick_branch_template": false}}'
        )
    )

    config = load_config(tmp_path)

    assert config["model_profile"] is False
    assert config["context_window"] is True
    assert config["branching_strategy"] == 7
    assert config["quick_branch_template"] is False
