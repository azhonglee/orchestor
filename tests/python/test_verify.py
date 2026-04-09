from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "src" / "orchestrator"
if "orchestrator" not in sys.modules:
    package = types.ModuleType("orchestrator")
    package.__path__ = [str(PACKAGE_ROOT)]
    sys.modules["orchestrator"] = package

from orchestrator.verify import cmd_validate_agents
from orchestrator.verify import cmd_validate_consistency
from orchestrator.verify import cmd_validate_health
from orchestrator.verify import cmd_verify_artifacts
from orchestrator.verify import cmd_verify_commits
from orchestrator.verify import cmd_verify_key_links
from orchestrator.verify import cmd_verify_references
from orchestrator.verify import cmd_verify_phase_completeness
from orchestrator.verify import cmd_verify_plan_structure
from orchestrator.verify import cmd_verify_summary


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def planning_root(tmp_path: Path, workstream: str | None = None) -> Path:
    base = tmp_path / ".planning"
    if workstream:
        return base / "workstreams" / workstream
    return base


def test_verify_summary_reports_passed_and_raw_token(tmp_path: Path) -> None:
    current_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    write_text(tmp_path / "src" / "module.py", "print('ok')\n")
    write_text(
        tmp_path / "notes" / "SUMMARY.md",
        f"""# Summary

Created: `src/module.py`

## Self-Check
All pass

commit {current_commit}
""",
    )

    json_text, raw_text = cmd_verify_summary(tmp_path, "notes/SUMMARY.md", raw=True)

    assert json_text is None
    assert raw_text == "passed"

    json_text, raw_text = cmd_verify_summary(tmp_path, "notes/SUMMARY.md")
    assert raw_text is None
    assert '"passed": true' in json_text
    assert '"self_check": "passed"' in json_text


def test_verify_summary_reports_missing_files_and_failed_self_check(tmp_path: Path) -> None:
    write_text(
        tmp_path / "SUMMARY.md",
        """# Summary

Created: `docs/missing.md`

## Self-Check
Blocked on follow-up
""",
    )

    json_text, raw_text = cmd_verify_summary(tmp_path, "SUMMARY.md")

    assert raw_text is None
    assert '"passed": false' in json_text
    assert '"SUMMARY.md not found"' not in json_text
    assert '"self_check": "failed"' in json_text

    _, raw_text = cmd_verify_summary(tmp_path, "SUMMARY.md", raw=True)
    assert raw_text == "failed"


def test_verify_references_reports_found_and_missing_paths(tmp_path: Path) -> None:
    write_text(tmp_path / "docs" / "guide.md", "# Guide\n")
    write_text(
        tmp_path / "note.md",
        """See @docs/guide.md and `docs/guide.md`.
Also check `docs/missing.md`.
""",
    )

    json_text, raw_text = cmd_verify_references(tmp_path, "note.md", raw=True)
    assert json_text is None
    assert raw_text == "invalid"

    json_text, raw_text = cmd_verify_references(tmp_path, "note.md")
    assert raw_text is None
    assert '"valid": false' in json_text
    assert '"docs/missing.md"' in json_text


def test_verify_commits_reports_valid_and_invalid_hashes(tmp_path: Path) -> None:
    current_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    json_text, raw_text = cmd_verify_commits(tmp_path, [current_commit, "deadbeef"], raw=True)
    assert json_text is None
    assert raw_text == "invalid"

    json_text, raw_text = cmd_verify_commits(tmp_path, [current_commit])
    assert raw_text is None
    assert '"all_valid": true' in json_text


def test_verify_artifacts_and_key_links_use_must_haves_blocks(tmp_path: Path) -> None:
    write_text(tmp_path / "src" / "service.py", "print('hello')\n")
    write_text(tmp_path / "docs" / "linked.md", "# linked\n")
    write_text(
        tmp_path / "plan.md",
        """---
must_haves:
  artifacts:
    - path: src/service.py
      min_lines: 1
      contains: hello
  key_links:
    - from: src/service.py
      to: docs/linked.md
      pattern: hello
---

# Plan
""",
    )

    json_text, raw_text = cmd_verify_artifacts(tmp_path, "plan.md", raw=True)
    assert json_text is None
    assert raw_text == "valid"

    json_text, raw_text = cmd_verify_key_links(tmp_path, "plan.md")
    assert raw_text is None
    assert '"all_verified": true' in json_text


def test_validate_health_reports_home_directory_guard() -> None:
    json_text, raw_text = cmd_validate_health(Path.home(), raw=True)

    assert json_text is not None
    assert '"status": "error"' in json_text
    assert raw_text is not None
    assert raw_text == json_text
    assert '"E010"' in raw_text


def test_validate_health_uses_codex_command_format_in_fix_messages(
    tmp_path: Path, monkeypatch
) -> None:
    codex_home = tmp_path / "codex-home"
    (codex_home / "orchestrator").mkdir(parents=True)
    (codex_home / "orchestrator" / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    json_text, raw_text = cmd_validate_health(tmp_path)

    assert raw_text is None
    assert "$oct-new-project" in json_text


def test_validate_agents_reports_expected_and_missing(tmp_path: Path, monkeypatch) -> None:
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    (agents_dir / "orchestrator-planner.md").write_text("# planner\n", encoding="utf-8")
    monkeypatch.setattr("orchestrator.verify.REPO_ROOT", tmp_path, raising=False)

    json_text, raw_text = cmd_validate_agents(tmp_path, raw=True)
    assert json_text is not None
    assert '"agents_found": false' in json_text
    assert raw_text is not None
    assert '"agents_found": false' in raw_text
    assert raw_text == json_text

    json_text, raw_text = cmd_validate_agents(tmp_path)
    assert raw_text is None
    assert '"expected"' in json_text


def test_verify_plan_structure_reports_valid_and_invalid_raw_tokens(tmp_path: Path) -> None:
    write_text(
        tmp_path / "phases" / "01-discovery" / "good-PLAN.md",
        """---
phase: 1
plan: good
type: checkpoint
wave: 1
depends_on: []
files_modified: []
autonomous: false
must_haves: []
---

<task>
<name>Check discovery</name>
<action>Do the thing</action>
<verify>Run the thing</verify>
<done>Done</done>
<files>src/module.py</files>
</task>
""",
    )

    json_text, raw_text = cmd_verify_plan_structure(
        tmp_path,
        "phases/01-discovery/good-PLAN.md",
        raw=True,
    )
    assert json_text is None
    assert raw_text == "valid"

    json_text, raw_text = cmd_verify_plan_structure(tmp_path, "phases/01-discovery/good-PLAN.md")
    assert raw_text is None
    assert '"valid": true' in json_text
    assert '"task_count": 1' in json_text

    write_text(
        tmp_path / "phases" / "01-discovery" / "bad-PLAN.md",
        """---
phase: 1
plan: bad
type: checkpoint
wave: 2
depends_on: []
files_modified: []
autonomous: true
---

<task type="checkpoint">
<action>Missing name</action>
</task>
""",
    )

    json_text, raw_text = cmd_verify_plan_structure(
        tmp_path,
        "phases/01-discovery/bad-PLAN.md",
        raw=True,
    )
    assert json_text is None
    assert raw_text == "invalid"
    assert '"valid": false' in cmd_verify_plan_structure(tmp_path, "phases/01-discovery/bad-PLAN.md")[0]


def test_verify_phase_completeness_reports_complete_and_incomplete(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    phase_dir = planning_root(tmp_path, "alpha") / "phases" / "01-discovery"
    write_text(phase_dir / "alpha-PLAN.md", "# Plan\n")
    write_text(phase_dir / "alpha-SUMMARY.md", "# Summary\n")

    json_text, raw_text = cmd_verify_phase_completeness(tmp_path, "1", raw=True)
    assert json_text is None
    assert raw_text == "complete"

    json_text, raw_text = cmd_verify_phase_completeness(tmp_path, "1")
    assert raw_text is None
    assert '"complete": true' in json_text
    assert '"incomplete_plans": []' in json_text

    phase_dir = planning_root(tmp_path, "alpha") / "phases" / "02-delivery"
    write_text(phase_dir / "beta-PLAN.md", "# Plan\n")
    write_text(phase_dir / "orphan-SUMMARY.md", "# Summary\n")

    json_text, raw_text = cmd_verify_phase_completeness(tmp_path, "2", raw=True)
    assert json_text is None
    assert raw_text == "incomplete"


def test_validate_consistency_reports_passed_and_failed_raw_tokens(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    ws_root = planning_root(tmp_path, "alpha")
    write_text(
        ws_root / "ROADMAP.md",
        """## Roadmap v1.0: Current

### Phase 1: Discovery

**Goal:** Finish discovery
""",
    )
    phase_dir = ws_root / "phases" / "01-discovery"
    write_text(
        phase_dir / "01-PLAN.md",
        """---
wave: 1
---

# Plan
""",
    )
    write_text(phase_dir / "01-SUMMARY.md", "# Summary\n")

    json_text, raw_text = cmd_validate_consistency(tmp_path, raw=True)
    assert json_text is None
    assert raw_text == "passed"

    json_text, raw_text = cmd_validate_consistency(tmp_path)
    assert raw_text is None
    assert '"passed": true' in json_text

    other_root = planning_root(tmp_path, "beta")
    write_text(other_root / "phases" / "03-delivery" / "03-PLAN.md", "# Plan\n")
    json_text, raw_text = cmd_validate_consistency(tmp_path, raw=True)
    assert json_text is None
    assert raw_text == "passed"

    empty_tmp = tmp_path / "missing-roadmap"
    empty_tmp.mkdir()
    json_text, raw_text = cmd_validate_consistency(empty_tmp)
    assert raw_text is None
    assert '"passed": false' in json_text
    assert '"ROADMAP.md not found"' in json_text

    _, raw_text = cmd_validate_consistency(empty_tmp, raw=True)
    assert raw_text == "failed"
