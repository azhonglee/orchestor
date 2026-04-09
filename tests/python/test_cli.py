from __future__ import annotations

import json
import subprocess
from io import StringIO
from pathlib import Path

import orchestrator.init as init_mod
import orchestrator.verify as verify_mod
from orchestrator.cli import CommandContext, extract_field, run_cli


def test_run_cli_prints_usage_for_help() -> None:
    stdout = StringIO()
    stderr = StringIO()

    exit_code = run_cli(["--help"], stdout=stdout, stderr=stderr, environ={})

    assert exit_code == 0
    assert "usage: python -m orchestrator" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_run_cli_rejects_invalid_cwd() -> None:
    stdout = StringIO()
    stderr = StringIO()

    exit_code = run_cli(
        ["--cwd", "/definitely/missing/path", "state"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 1
    assert stdout.getvalue() == ""
    assert "Invalid --cwd" in stderr.getvalue()


def test_run_cli_rejects_missing_pick_value() -> None:
    stdout = StringIO()
    stderr = StringIO()

    exit_code = run_cli(["state", "--pick"], stdout=stdout, stderr=stderr, environ={})

    assert exit_code == 1
    assert stdout.getvalue() == ""
    assert "Missing value for --pick" in stderr.getvalue()


def test_run_cli_extracts_picked_field_from_json_handler_output(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()

    def handler(args: list[str], context: CommandContext) -> int:
        assert list(args) == ["load"]
        assert context.cwd == tmp_path
        context.stdout.write(json.dumps({"workflow": {"research": True}}))
        return 0

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "state", "load", "--pick", "workflow.research"],
        stdout=stdout,
        stderr=stderr,
        environ={},
        handlers={"state": handler},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "True"
    assert stderr.getvalue() == ""


def test_run_cli_extracts_picked_field_from_file_reference(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    payload_path = tmp_path / "payload.json"
    payload_path.write_text(json.dumps({"directories": ["a", "b", "c"]}), encoding="utf-8")

    def handler(_args: list[str], context: CommandContext) -> int:
        context.stdout.write(f"@file:{payload_path}")
        return 0

    exit_code = run_cli(
        ["state", "--pick", "directories[-1]"],
        stdout=stdout,
        stderr=stderr,
        environ={},
        handlers={"state": handler},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "c"
    assert stderr.getvalue() == ""


def test_run_cli_passes_ws_to_handler_environment(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()

    def handler(_args: list[str], context: CommandContext) -> int:
        context.stdout.write(context.environ["ORCHESTRATOR_WORKSTREAM"])
        return 0

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "--ws", "alpha_1", "state"],
        stdout=stdout,
        stderr=stderr,
        environ={},
        handlers={"state": handler},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "alpha_1"
    assert stderr.getvalue() == ""


def test_extract_field_supports_nested_arrays() -> None:
    payload = {"items": [{"name": "first"}, {"name": "last"}]}

    assert extract_field(payload, "items[-1].name") == "last"


def test_run_cli_routes_state_get_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir()
    (planning_dir / "STATE.md").write_text("**Current Phase:** 2\n", encoding="utf-8")

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "state", "get", "Current Phase", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "2"
    assert stderr.getvalue() == ""


def test_run_cli_routes_find_phase_to_real_handler_with_workstream(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    phase_dir = tmp_path / ".planning" / "workstreams" / "alpha" / "phases" / "01-discovery"
    phase_dir.mkdir(parents=True)

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "--ws", "alpha", "find-phase", "1", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == ".planning/workstreams/alpha/phases/01-discovery"
    assert stderr.getvalue() == ""


def test_run_cli_routes_generate_slug_with_raw_output() -> None:
    stdout = StringIO()
    stderr = StringIO()

    exit_code = run_cli(
        ["generate-slug", "提交带阿米", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == ""
    assert stderr.getvalue() == ""


def test_run_cli_routes_list_todos_to_init_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    pending_dir = tmp_path / ".planning" / "todos" / "pending"
    pending_dir.mkdir(parents=True)
    (pending_dir / "01-first.md").write_text("---\ntitle: First\narea: api\n---\n", encoding="utf-8")

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "list-todos", "api"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    payload = json.loads(stdout.getvalue())
    assert payload["todo_count"] == 1
    assert payload["todos"][0]["title"] == "First"
    assert payload["area_filter"] == "api"
    assert stderr.getvalue() == ""


def test_run_cli_routes_roadmap_get_phase_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    ws_root = tmp_path / ".planning" / "workstreams" / "alpha"
    ws_root.mkdir(parents=True)
    (ws_root / "STATE.md").write_text("---\nmilestone: v1.0\n---\n", encoding="utf-8")
    (ws_root / "ROADMAP.md").write_text(
        "## Roadmap v1.0: Current\n\n### Phase 1: Discovery\n\n**Goal:** Finish discovery\n",
        encoding="utf-8",
    )

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "--ws", "alpha", "roadmap", "get-phase", "1", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "### Phase 1: Discovery\n\n**Goal:** Finish discovery"
    assert stderr.getvalue() == ""


def test_run_cli_routes_frontmatter_get_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    note_path = tmp_path / "note.md"
    note_path.write_text(
        "\n".join(
            [
                "---",
                "phase: 01-discovery",
                "plan: 02",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "frontmatter", "get", "note.md", "--field", "phase", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == '"01-discovery"'
    assert stderr.getvalue() == ""


def test_run_cli_routes_frontmatter_set_and_merge_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    note_path = tmp_path / "note.md"
    note_path.write_text("---\nphase: 01-discovery\n---\nbody\n", encoding="utf-8")

    exit_code = run_cli(
        [
            "--cwd",
            str(tmp_path),
            "frontmatter",
            "set",
            "note.md",
            "--field",
            "enabled",
            "--value",
            "true",
            "--raw",
        ],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "true"
    assert stderr.getvalue() == ""
    assert "enabled: true" in note_path.read_text(encoding="utf-8")

    stdout = StringIO()
    stderr = StringIO()
    exit_code = run_cli(
        [
            "--cwd",
            str(tmp_path),
            "frontmatter",
            "merge",
            "note.md",
            "--data",
            '{"count": 3}',
            "--raw",
        ],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "true"
    assert stderr.getvalue() == ""
    content = note_path.read_text(encoding="utf-8")
    assert "enabled: true" in content
    assert "count: 3" in content


def test_run_cli_routes_template_fill_summary_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    phase_dir = tmp_path / ".planning" / "workstreams" / "alpha" / "phases" / "01-discovery"
    phase_dir.mkdir(parents=True)

    exit_code = run_cli(
        [
            "--cwd",
            str(tmp_path),
            "--ws",
            "alpha",
            "template",
            "fill",
            "summary",
            "--phase",
            "1",
            "--plan",
            "2",
            "--name",
            "Discovery",
            "--raw",
        ],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == ".planning/workstreams/alpha/phases/01-discovery/01-02-SUMMARY.md"
    assert stderr.getvalue() == ""
    assert (phase_dir / "01-02-SUMMARY.md").exists()


def test_run_cli_routes_verify_and_validate_subcommands(tmp_path: Path, monkeypatch) -> None:
    current_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (tmp_path / "note.md").write_text("See `docs/guide.md`.\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "service.py").write_text("hello\n", encoding="utf-8")
    (tmp_path / "docs" / "linked.md").write_text("# linked\n", encoding="utf-8")
    (tmp_path / "plan.md").write_text(
        """---
must_haves:
  artifacts:
    - path: src/service.py
      contains: hello
  key_links:
    - from: src/service.py
      to: docs/linked.md
      pattern: hello
---

body
""",
        encoding="utf-8",
    )

    verify_commands = [
        (["verify", "references", "note.md", "--raw"], "valid"),
        (["verify", "commits", current_commit, "--raw"], "valid"),
        (["verify", "artifacts", "plan.md", "--raw"], "valid"),
        (["verify", "key-links", "plan.md", "--raw"], "valid"),
    ]

    for argv, expected in verify_commands:
        stdout = StringIO()
        stderr = StringIO()
        exit_code = run_cli(["--cwd", str(tmp_path), *argv], stdout=stdout, stderr=stderr, environ={})
        assert exit_code == 0
        assert stdout.getvalue() == expected
        assert stderr.getvalue() == ""

    monkeypatch.setattr(verify_mod, "REPO_ROOT", tmp_path, raising=False)
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    (agents_dir / "orchestrator-planner.md").write_text("# planner\n", encoding="utf-8")

    stdout = StringIO()
    stderr = StringIO()
    exit_code = run_cli(
        ["--cwd", str(tmp_path), "validate", "agents", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )
    assert exit_code == 0
    assert '"agents_found": false' in stdout.getvalue()
    assert stderr.getvalue() == ""

    stdout = StringIO()
    stderr = StringIO()
    exit_code = run_cli(
        ["--cwd", str(tmp_path), "validate", "health", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )
    assert exit_code == 0
    assert '"status"' in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_run_cli_routes_verify_summary_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    summary_path = tmp_path / "notes" / "SUMMARY.md"
    summary_path.parent.mkdir(parents=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "module.py").write_text("print('ok')\n", encoding="utf-8")
    summary_path.write_text(
        "# Summary\n\nCreated: `src/module.py`\n\n## Self-Check\nAll pass\n",
        encoding="utf-8",
    )

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "verify-summary", "notes/SUMMARY.md", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "passed"
    assert stderr.getvalue() == ""


def test_run_cli_reports_clean_missing_phase_errors_for_init_subcommands(tmp_path: Path) -> None:
    for subcommand in ("execute-phase", "plan-phase", "verify-work"):
        stdout = StringIO()
        stderr = StringIO()
        exit_code = run_cli(
            ["--cwd", str(tmp_path), "init", subcommand],
            stdout=stdout,
            stderr=stderr,
            environ={},
        )

        assert exit_code == 1
        assert stdout.getvalue() == ""
        assert f"phase required for init {subcommand}" in stderr.getvalue()
        assert "Traceback" not in stderr.getvalue()


def test_run_cli_routes_validate_consistency_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    planning_dir = tmp_path / ".planning"
    phase_dir = planning_dir / "phases" / "01-discovery"
    phase_dir.mkdir(parents=True)
    (planning_dir / "ROADMAP.md").write_text(
        "## Roadmap v1.0: Current\n\n### Phase 1: Discovery\n\n**Goal:** Finish discovery\n",
        encoding="utf-8",
    )
    (phase_dir / "01-PLAN.md").write_text("---\nwave: 1\n---\n", encoding="utf-8")
    (phase_dir / "01-SUMMARY.md").write_text("# Summary\n", encoding="utf-8")

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "validate", "consistency", "--raw"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "passed"
    assert stderr.getvalue() == ""


def test_run_cli_routes_init_resume_to_real_handler(tmp_path: Path) -> None:
    stdout = StringIO()
    stderr = StringIO()
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir(parents=True)
    (planning_dir / "STATE.md").write_text("Paused At: 2026-03-29T12:00:00Z\n", encoding="utf-8")
    (planning_dir / "ROADMAP.md").write_text("# Roadmap\n", encoding="utf-8")
    (planning_dir / "current-agent-id.txt").write_text("agent-123\n", encoding="utf-8")

    exit_code = run_cli(
        ["--cwd", str(tmp_path), "init", "resume", "--pick", "has_interrupted_agent"],
        stdout=stdout,
        stderr=stderr,
        environ={},
    )

    assert exit_code == 0
    assert stdout.getvalue() == "True"
    assert stderr.getvalue() == ""


def test_run_cli_routes_remaining_init_subcommands(tmp_path: Path, monkeypatch) -> None:
    stdout = StringIO()
    stderr = StringIO()
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir(parents=True)

    calls: list[tuple[str, tuple[object, ...]]] = []

    def _record(name: str):
        def _handler(cwd: str | Path, *args, raw: bool = False):
            calls.append((name, args))
            return {"handler": name, "args": list(args), "project_root": str(cwd)}

        return _handler

    monkeypatch.setattr(init_mod, "cmd_init_new_milestone", _record("new-milestone"))
    monkeypatch.setattr(init_mod, "cmd_init_quick", _record("quick"))
    monkeypatch.setattr(init_mod, "cmd_init_phase_op", _record("phase-op"))
    monkeypatch.setattr(init_mod, "cmd_init_todos", _record("todos"))
    monkeypatch.setattr(init_mod, "cmd_init_milestone_op", _record("milestone-op"))
    monkeypatch.setattr(init_mod, "cmd_init_map_codebase", _record("map-codebase"))
    monkeypatch.setattr(init_mod, "cmd_init_manager", _record("manager"))
    monkeypatch.setattr(init_mod, "cmd_init_new_workspace", _record("new-workspace"))
    monkeypatch.setattr(init_mod, "cmd_init_list_workspaces", _record("list-workspaces"))
    monkeypatch.setattr(init_mod, "cmd_init_remove_workspace", _record("remove-workspace"))

    commands = [
        ("new-milestone", ["init", "new-milestone"], "new-milestone", ()),
        ("quick", ["init", "quick", "ship auth"], "quick", ("ship auth",)),
        ("phase-op", ["init", "phase-op", "2"], "phase-op", ("2",)),
        ("todos", ["init", "todos", "backend"], "todos", ("backend",)),
        ("milestone-op", ["init", "milestone-op"], "milestone-op", ()),
        ("map-codebase", ["init", "map-codebase"], "map-codebase", ()),
        ("manager", ["init", "manager"], "manager", ()),
        ("new-workspace", ["init", "new-workspace"], "new-workspace", ()),
        ("list-workspaces", ["init", "list-workspaces"], "list-workspaces", ()),
        ("remove-workspace", ["init", "remove-workspace", "alpha"], "remove-workspace", ("alpha",)),
    ]

    for label, command, expected_handler, expected_args in commands:
        stdout.seek(0)
        stdout.truncate(0)
        stderr.seek(0)
        stderr.truncate(0)

        exit_code = run_cli(
            ["--cwd", str(tmp_path), *command],
            stdout=stdout,
            stderr=stderr,
            environ={},
        )

        assert exit_code == 0, label
        payload = json.loads(stdout.getvalue())
        assert payload["handler"] == expected_handler
        assert tuple(payload["args"]) == expected_args

    assert [name for name, _args in calls] == [item[0] for item in commands]
    assert stderr.getvalue() == ""
