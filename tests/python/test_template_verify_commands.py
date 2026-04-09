from __future__ import annotations

import json
from pathlib import Path

from orchestrator.frontmatter import cmd_frontmatter_merge
from orchestrator.frontmatter import cmd_frontmatter_get
from orchestrator.frontmatter import cmd_frontmatter_set
from orchestrator.frontmatter import cmd_frontmatter_validate
from orchestrator.frontmatter import extract_frontmatter
from orchestrator.template import cmd_template_fill
from orchestrator.template import cmd_template_select


def _write_phase_fixture(tmp_path: Path) -> Path:
    phase_dir = tmp_path / ".planning" / "workstreams" / "alpha" / "phases" / "01-discovery"
    phase_dir.mkdir(parents=True)
    return phase_dir


def test_frontmatter_get_reads_last_block_and_fields(tmp_path: Path) -> None:
    plan_path = tmp_path / "notes.md"
    plan_path.write_text(
        "\n".join(
            [
                "---",
                "phase: old",
                "plan: 01",
                "---",
                "",
                "body",
                "",
                "---",
                "phase: 01-discovery",
                "plan: 02",
                "tech-stack:",
                "  added: [python]",
                "  patterns: []",
                "---",
            ]
        ),
        encoding="utf-8",
    )

    json_text, raw_text = cmd_frontmatter_get(tmp_path, "notes.md")
    assert raw_text is None
    assert json.loads(json_text or "{}") == {
        "phase": "01-discovery",
        "plan": "02",
        "tech-stack": {"added": ["python"], "patterns": []},
    }

    json_text, raw_text = cmd_frontmatter_get(tmp_path, "notes.md", "phase", raw=True)
    assert json_text is None
    assert raw_text == '"01-discovery"'


def test_frontmatter_validate_reports_missing_required_fields(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.md"
    plan_path.write_text(
        "\n".join(
            [
                "---",
                "phase: 01-discovery",
                "plan: 02",
                "type: execute",
                "wave: 1",
                "depends_on: []",
                "files_modified: []",
                "---",
            ]
        ),
        encoding="utf-8",
    )

    json_text, raw_text = cmd_frontmatter_validate(tmp_path, "plan.md", "plan")
    assert raw_text is None
    payload = json.loads(json_text or "{}")
    assert payload["valid"] is False
    assert payload["missing"] == ["autonomous", "must_haves"]
    assert payload["present"] == ["phase", "plan", "type", "wave", "depends_on", "files_modified"]

    json_text, raw_text = cmd_frontmatter_validate(tmp_path, "plan.md", "plan", raw=True)
    assert json_text is None
    assert raw_text == "invalid"


def test_frontmatter_set_updates_scalar_and_json_values(tmp_path: Path) -> None:
    plan_path = tmp_path / "note.md"
    plan_path.write_text(
        "\n".join(
            [
                "---",
                "phase: 01-discovery",
                "plan: 02",
                "tags: [alpha]",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )

    json_text, raw_text = cmd_frontmatter_set(tmp_path, "note.md", "phase", '"02-build"', raw=True)
    assert json_text is None
    assert raw_text == "true"

    json_text, raw_text = cmd_frontmatter_set(tmp_path, "note.md", "tags", '["alpha","beta"]')
    assert raw_text is None
    assert '"updated": true' in json_text
    assert extract_frontmatter(plan_path.read_text(encoding="utf-8"))["tags"] == ["alpha", "beta"]


def test_frontmatter_merge_updates_multiple_fields(tmp_path: Path) -> None:
    plan_path = tmp_path / "note.md"
    plan_path.write_text(
        "\n".join(
            [
                "---",
                "phase: 01-discovery",
                "plan: 02",
                "completed: false",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )

    json_text, raw_text = cmd_frontmatter_merge(tmp_path, "note.md", '{"plan":"03","completed":true}')
    assert raw_text is None
    assert '"merged": true' in json_text
    merged = extract_frontmatter(plan_path.read_text(encoding="utf-8"))
    assert merged["plan"] == "03"
    assert merged["completed"] is True


def test_template_select_prefers_minimal_and_complex_templates(tmp_path: Path) -> None:
    minimal_plan = tmp_path / "minimal.md"
    minimal_plan.write_text(
        "\n".join(
            [
                "# Plan",
                "",
                "### Task 1",
                "- touch `src/app.py`",
                "- touch `src/lib.py`",
            ]
        ),
        encoding="utf-8",
    )
    json_text, raw_text = cmd_template_select(tmp_path, "minimal.md")
    assert raw_text is None
    assert json.loads(json_text or "{}")["template"] == "templates/summary-minimal.md"

    complex_plan = tmp_path / "complex.md"
    complex_plan.write_text(
        "\n".join(
            [
                "# Plan",
                "",
                "### Task 1",
                "decision: keep this",
                "### Task 2",
                "### Task 3",
                "### Task 4",
                "### Task 5",
                "### Task 6",
            ]
        ),
        encoding="utf-8",
    )
    json_text, raw_text = cmd_template_select(tmp_path, "complex.md", raw=True)
    assert json_text is None
    assert raw_text == "templates/summary-complex.md"


def test_template_fill_writes_summary_plan_and_verification_files(tmp_path: Path) -> None:
    phase_dir = _write_phase_fixture(tmp_path)

    json_text, raw_text = cmd_template_fill(
        tmp_path,
        "summary",
        {"phase": "1", "ws": "alpha", "name": "Discovery", "plan": "2"},
    )
    assert raw_text is None
    summary_path = phase_dir / "01-02-SUMMARY.md"
    assert json.loads(json_text or "{}") == {
        "created": True,
        "path": ".planning/workstreams/alpha/phases/01-discovery/01-02-SUMMARY.md",
        "template": "summary",
    }
    summary_payload = extract_frontmatter(summary_path.read_text(encoding="utf-8"))
    assert summary_payload["phase"] == "01-discovery"
    assert summary_payload["plan"] == "02"
    assert summary_payload["tech-stack"] == {"added": [], "patterns": []}
    assert summary_payload["key-files"] == {"created": [], "modified": []}
    assert summary_payload["completed"]

    json_text, raw_text = cmd_template_fill(
        tmp_path,
        "plan",
        {
            "phase": "1",
            "ws": "alpha",
            "name": "Discovery",
            "plan": "2",
            "fields": {"must_haves": {"truths": ["one"], "artifacts": [], "key_links": []}},
        },
    )
    assert raw_text is None
    plan_path = phase_dir / "01-02-PLAN.md"
    assert json.loads(json_text or "{}") == {
        "created": True,
        "path": ".planning/workstreams/alpha/phases/01-discovery/01-02-PLAN.md",
        "template": "plan",
    }
    plan_payload = extract_frontmatter(plan_path.read_text(encoding="utf-8"))
    assert plan_payload["phase"] == "01-discovery"
    assert plan_payload["plan"] == "02"
    assert plan_payload["must_haves"] == {"truths": ["one"], "artifacts": [], "key_links": []}

    json_text, raw_text = cmd_template_fill(
        tmp_path,
        "verification",
        {"phase": "1", "ws": "alpha", "name": "Discovery", "plan": "2"},
    )
    assert raw_text is None
    verification_path = phase_dir / "01-VERIFICATION.md"
    assert json.loads(json_text or "{}") == {
        "created": True,
        "path": ".planning/workstreams/alpha/phases/01-discovery/01-VERIFICATION.md",
        "template": "verification",
    }
    verification_payload = extract_frontmatter(verification_path.read_text(encoding="utf-8"))
    assert verification_payload["phase"] == "01-discovery"
    assert verification_payload["status"] == "pending"
    assert verification_payload["score"] == "0/0 must-haves verified"
    assert "verified" in verification_payload


def test_template_fill_refuses_to_overwrite_existing_file(tmp_path: Path) -> None:
    phase_dir = _write_phase_fixture(tmp_path)
    existing = phase_dir / "01-01-SUMMARY.md"
    existing.write_text("existing", encoding="utf-8")

    json_text, raw_text = cmd_template_fill(
        tmp_path,
        "summary",
        {"phase": "1", "ws": "alpha", "name": "Discovery", "plan": "1"},
        raw=True,
    )
    assert json_text is None
    payload = json.loads(raw_text or "{}")
    assert payload["error"] == "File already exists"
    assert payload["path"] == ".planning/workstreams/alpha/phases/01-discovery/01-01-SUMMARY.md"
