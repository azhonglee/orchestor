import sys
import types
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "src" / "orchestrator"
if "orchestrator" not in sys.modules:
    package = types.ModuleType("orchestrator")
    package.__path__ = [str(PACKAGE_ROOT)]
    sys.modules["orchestrator"] = package

from orchestrator.phase import find_phase
from orchestrator.phase import phase_next_decimal
from orchestrator.phase import phase_plan_index
from orchestrator.roadmap import roadmap_analyze
from orchestrator.roadmap import roadmap_get_phase


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def planning_root(tmp_path: Path, workstream: str | None = None) -> Path:
    base = tmp_path / ".planning"
    if workstream:
        return base / "workstreams" / workstream
    return base


def test_find_phase_resolves_workstream_scoped_directory(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    phase_dir = planning_root(tmp_path, "alpha") / "phases" / "01-discovery"
    write_text(phase_dir / "PLAN.md", "# Plan")
    write_text(phase_dir / "alpha-PLAN.md", "# Secondary plan")
    write_text(phase_dir / "alpha-SUMMARY.md", "# Summary")

    result = find_phase(tmp_path, "1")

    assert result == {
        "found": True,
        "directory": ".planning/workstreams/alpha/phases/01-discovery",
        "phase_number": "01",
        "phase_name": "discovery",
        "plans": ["PLAN.md", "alpha-PLAN.md"],
        "summaries": ["alpha-SUMMARY.md"],
    }


def test_phase_next_decimal_uses_highest_existing_decimal(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    phases_dir = planning_root(tmp_path, "alpha") / "phases"
    for name in ("01-discovery", "01.3-wrap-up", "01.1-research", "01.2-build"):
        (phases_dir / name).mkdir(parents=True)

    result = phase_next_decimal(tmp_path, "1")

    assert result == {
        "found": True,
        "base_phase": "01",
        "next": "01.4",
        "existing": ["01.1", "01.2", "01.3"],
    }


def test_phase_plan_index_groups_plans_by_wave_and_tracks_incomplete(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    phase_dir = planning_root(tmp_path, "alpha") / "phases" / "01-discovery"
    write_text(
        phase_dir / "alpha-plan-PLAN.md",
        """---
wave: 2
autonomous: false
files_modified: [src/a.py, src/b.py]
---

<objective>
Ship the foundation

<task id="1">
Do one

<task id="2">
Do two
""",
    )
    write_text(
        phase_dir / "alpha-plan-SUMMARY.md",
        "# Summary",
    )
    write_text(
        phase_dir / "beta-PLAN.md",
        """---
wave: 1
---

<objective>
Legacy plan objective

## Task 1
## Task 2
""",
    )

    result = phase_plan_index(tmp_path, "1")

    assert result == {
        "phase": "01",
        "plans": [
            {
                "id": "alpha-plan",
                "wave": 2,
                "autonomous": False,
                "objective": "Ship the foundation",
                "files_modified": ["src/a.py", "src/b.py"],
                "task_count": 2,
                "has_summary": True,
            },
            {
                "id": "beta",
                "wave": 1,
                "autonomous": True,
                "objective": "Legacy plan objective",
                "files_modified": [],
                "task_count": 2,
                "has_summary": False,
            },
        ],
        "waves": {"1": ["beta"], "2": ["alpha-plan"]},
        "incomplete": ["beta"],
        "has_checkpoints": True,
    }


def test_roadmap_get_phase_scopes_to_current_milestone_and_parses_section(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    ws_root = planning_root(tmp_path, "alpha")
    write_text(ws_root / "STATE.md", "---\nmilestone: v1.0\n---\n")
    write_text(
        ws_root / "ROADMAP.md",
        """# Orchestrator Roadmap

<details>
## Roadmap v0.9: Shipped

### Phase 1: Old Discovery

**Goal:** Old goal

**Success Criteria**:
1. Ignore this
</details>

## Roadmap v1.0: Current

- [x] **Phase 1: Discovery**
- [ ] **Phase 2: Delivery**
- [ ] **Phase 4: Missing Details**

### Phase 1: Discovery

**Goal:** Finish discovery

**Success Criteria**:
1. Learn things
2. Write plan

### Phase 2: Delivery

**Goal:** Build it

**Success Criteria**:
1. Ship it

### Phase 3: Retrospective

**Goal:** Review

**Success Criteria**:
1. Capture lessons
""",
    )

    result = roadmap_get_phase(tmp_path, "1")

    assert result == {
        "found": True,
        "phase_number": "1",
        "phase_name": "Discovery",
        "goal": "Finish discovery",
        "success_criteria": ["Learn things", "Write plan"],
        "section": (
            "### Phase 1: Discovery\n\n"
            "**Goal:** Finish discovery\n\n"
            "**Success Criteria**:\n"
            "1. Learn things\n"
            "2. Write plan"
        ),
    }


def test_roadmap_get_phase_reports_missing_detail_sections_as_malformed(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    ws_root = planning_root(tmp_path, "alpha")
    write_text(ws_root / "STATE.md", "---\nmilestone: v1.0\n---\n")
    write_text(
        ws_root / "ROADMAP.md",
        """## Roadmap v1.0: Current

- [ ] **Phase 4: Missing Details**
""",
    )

    result = roadmap_get_phase(tmp_path, "4")

    assert result == {
        "found": False,
        "phase_number": "4",
        "phase_name": "Missing Details",
        "error": "malformed_roadmap",
        "message": (
            'Phase 4 exists in summary list but missing "### Phase 4:" detail section. '
            "ROADMAP.md needs both formats."
        ),
    }


def test_roadmap_analyze_summarizes_current_milestone_and_disk_status(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("ORCHESTRATOR_WORKSTREAM", "alpha")

    ws_root = planning_root(tmp_path, "alpha")
    write_text(ws_root / "STATE.md", "---\nmilestone: v1.0\n---\n")
    write_text(
        ws_root / "ROADMAP.md",
        """# Orchestrator Roadmap

<details>
## Roadmap v0.9: Shipped

### Phase 9: Archived

**Goal:** Ignore this
</details>

## Roadmap v1.0: Current

- [x] **Phase 1: Discovery**
- [ ] **Phase 2: Delivery**
- [ ] **Phase 4: Missing Details**

### Phase 1: Discovery

**Goal:** Finish discovery

**Depends on:** None

### Phase 2: Delivery

**Goal:** Build it

**Depends on:** 1

### Phase 3: Retrospective

**Goal:** Review

**Depends on:** 2
""",
    )

    phase1 = ws_root / "phases" / "01-discovery"
    write_text(phase1 / "alpha-plan-PLAN.md", "---\nwave: 1\n---\n<objective>\nShip discovery\n")
    write_text(phase1 / "alpha-plan-SUMMARY.md", "# Summary")

    phase2 = ws_root / "phases" / "02-delivery"
    write_text(phase2 / "beta-PLAN.md", "---\nwave: 2\n---\n<objective>\nShip delivery\n")

    result = roadmap_analyze(tmp_path)

    assert result == {
        "milestones": [{"heading": "Roadmap v1.0: Current", "version": "v1.0"}],
        "phases": [
            {
                "number": "1",
                "name": "Discovery",
                "goal": "Finish discovery",
                "depends_on": "None",
                "plan_count": 1,
                "summary_count": 1,
                "has_context": False,
                "has_research": False,
                "disk_status": "complete",
                "roadmap_complete": True,
            },
            {
                "number": "2",
                "name": "Delivery",
                "goal": "Build it",
                "depends_on": "1",
                "plan_count": 1,
                "summary_count": 0,
                "has_context": False,
                "has_research": False,
                "disk_status": "planned",
                "roadmap_complete": False,
            },
            {
                "number": "3",
                "name": "Retrospective",
                "goal": "Review",
                "depends_on": "2",
                "plan_count": 0,
                "summary_count": 0,
                "has_context": False,
                "has_research": False,
                "disk_status": "no_directory",
                "roadmap_complete": False,
            },
        ],
        "phase_count": 3,
        "completed_phases": 1,
        "total_plans": 2,
        "total_summaries": 1,
        "progress_percent": 50,
        "current_phase": "2",
        "next_phase": "3",
        "missing_phase_details": ["4"],
    }
