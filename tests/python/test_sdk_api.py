from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest

import symphony_sdk
from symphony_sdk import CLITransport, Symphony, parse_plan, parse_plan_file
from symphony_sdk.__main__ import run_cli


FULL_PLAN = """---
phase: 03-features
plan: 01
type: execute
wave: 2
depends_on: [01-01, 01-02]
files_modified: [src/models/user.ts, src/api/users.ts, src/components/UserList.tsx]
autonomous: true
requirements: [R001, R003]
must_haves:
  truths:
    - "User can see existing messages"
    - "User can send a message"
  artifacts:
    - path: src/components/Chat.tsx
      provides: Message list rendering
      min_lines: 30
    - path: src/app/api/chat/route.ts
      provides: Message CRUD operations
  key_links:
    - from: src/components/Chat.tsx
      to: /api/chat
      via: fetch in useEffect
      pattern: "fetch.*api/chat"
---

<objective>
Implement complete User feature as vertical slice.
</objective>

<execution_context>
@~/.codex/symphony/workflows/execute-plan.md
@~/.codex/symphony/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@src/relevant/source.ts
</context>

<tasks>
<task type="auto">
  <name>Task 1: Create User model</name>
  <files>src/models/user.ts</files>
  <read_first>src/existing/types.ts, src/config/db.ts</read_first>
  <action>Define User type with id, email, name, createdAt. Export TypeScript interface.</action>
  <verify>tsc --noEmit passes</verify>
  <acceptance_criteria>
    - User type is exported from src/models/user.ts
    - Type includes id, email, name, createdAt fields
  </acceptance_criteria>
  <done>User type exported and usable</done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <name>Verify UI visually</name>
  <files>src/components/UserList.tsx</files>
  <action>Start dev server and present for review.</action>
  <verify>User confirms layout is correct</verify>
  <done>Visual verification passed</done>
</task>
</tasks>
"""


def test_package_exports_public_sdk_surface() -> None:
    assert symphony_sdk.Symphony is Symphony
    assert symphony_sdk.parse_plan is parse_plan
    assert symphony_sdk.parse_plan_file is parse_plan_file
    assert symphony_sdk.CLITransport is CLITransport
    assert hasattr(symphony_sdk, "SymphonyEventStream")


def test_parse_plan_ports_core_typescript_behavior() -> None:
    parsed = parse_plan(FULL_PLAN)

    assert parsed.frontmatter.phase == "03-features"
    assert parsed.frontmatter.plan == "01"
    assert parsed.frontmatter.type == "execute"
    assert parsed.frontmatter.wave == 2
    assert parsed.frontmatter.depends_on == ["01-01", "01-02"]
    assert parsed.frontmatter.files_modified == [
        "src/models/user.ts",
        "src/api/users.ts",
        "src/components/UserList.tsx",
    ]
    assert parsed.frontmatter.autonomous is True
    assert parsed.frontmatter.requirements == ["R001", "R003"]
    assert parsed.frontmatter.must_haves.truths == [
        "User can see existing messages",
        "User can send a message",
    ]
    assert len(parsed.frontmatter.must_haves.artifacts) == 2
    assert parsed.frontmatter.must_haves.artifacts[0].path == "src/components/Chat.tsx"
    assert parsed.frontmatter.must_haves.artifacts[0].min_lines == 30
    assert parsed.frontmatter.must_haves.key_links[0].pattern == "fetch.*api/chat"
    assert parsed.objective == "Implement complete User feature as vertical slice."
    assert parsed.execution_context == [
        "~/.codex/symphony/workflows/execute-plan.md",
        "~/.codex/symphony/templates/summary.md",
    ]
    assert parsed.context_refs == [
        ".planning/PROJECT.md",
        ".planning/ROADMAP.md",
        "src/relevant/source.ts",
    ]
    assert len(parsed.tasks) == 2
    assert parsed.tasks[0].type == "auto"
    assert parsed.tasks[0].files == ["src/models/user.ts"]
    assert parsed.tasks[0].read_first == ["src/existing/types.ts", "src/config/db.ts"]
    assert parsed.tasks[0].acceptance_criteria == [
        "User type is exported from src/models/user.ts",
        "Type includes id, email, name, createdAt fields",
    ]
    assert parsed.tasks[1].type == "checkpoint:human-verify"


def test_parse_plan_file_reads_from_disk(tmp_path: Path) -> None:
    plan_path = tmp_path / "01-01-PLAN.md"
    plan_path.write_text(FULL_PLAN, encoding="utf-8")

    parsed = parse_plan_file(plan_path)

    assert parsed.frontmatter.phase == "03-features"
    assert parsed.tasks[0].name == "Task 1: Create User model"


def test_symphony_event_registration_forwards_to_stream() -> None:
    sdk = Symphony(project_dir=".")
    seen: list[dict[str, object]] = []

    sdk.on_event(seen.append)
    sdk.event_stream.emit_event(
        {
            "type": "assistant_text",
            "timestamp": "2026-03-29T10:00:00Z",
            "sessionId": "sess-1",
            "text": "hello",
        }
    )

    assert seen == [
        {
            "type": "assistant_text",
            "timestamp": "2026-03-29T10:00:00Z",
            "sessionId": "sess-1",
            "text": "hello",
        }
    ]


def test_run_cli_prints_help() -> None:
    stdout = StringIO()
    stderr = StringIO()

    exit_code = run_cli(["--help"], stdout=stdout, stderr=stderr)

    assert exit_code == 0
    assert "usage: python -m symphony_sdk" in stdout.getvalue()
    assert "Commands:" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_execute_plan_placeholder_is_explicit(tmp_path: Path) -> None:
    plan_path = tmp_path / "01-01-PLAN.md"
    plan_path.write_text(FULL_PLAN, encoding="utf-8")
    sdk = Symphony(project_dir=tmp_path)

    with pytest.raises(NotImplementedError, match="runtime execution parity"):
        sdk.execute_plan(plan_path)
