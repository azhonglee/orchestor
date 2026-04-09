from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Protocol


class PhaseType(str, Enum):
    DISCUSS = "discuss"
    RESEARCH = "research"
    PLAN = "plan"
    EXECUTE = "execute"
    VERIFY = "verify"


class PhaseStepType(str, Enum):
    DISCUSS = "discuss"
    RESEARCH = "research"
    PLAN = "plan"
    PLAN_CHECK = "plan_check"
    EXECUTE = "execute"
    VERIFY = "verify"
    ADVANCE = "advance"


class OrchestratorEventType(str, Enum):
    SESSION_INIT = "session_init"
    SESSION_COMPLETE = "session_complete"
    SESSION_ERROR = "session_error"
    ASSISTANT_TEXT = "assistant_text"
    TOOL_CALL = "tool_call"
    TOOL_PROGRESS = "tool_progress"
    COST_UPDATE = "cost_update"
    PHASE_START = "phase_start"
    PHASE_STEP_START = "phase_step_start"
    PHASE_STEP_COMPLETE = "phase_step_complete"
    PHASE_COMPLETE = "phase_complete"
    WAVE_START = "wave_start"
    WAVE_COMPLETE = "wave_complete"
    MILESTONE_START = "milestone_start"
    MILESTONE_COMPLETE = "milestone_complete"
    INIT_START = "init_start"
    INIT_STEP_START = "init_step_start"
    INIT_STEP_COMPLETE = "init_step_complete"
    INIT_COMPLETE = "init_complete"
    INIT_RESEARCH_SPAWN = "init_research_spawn"


OrchestratorEvent = dict[str, Any]


class TransportHandler(Protocol):
    def on_event(self, event: OrchestratorEvent) -> None: ...

    def close(self) -> None: ...


@dataclass(slots=True)
class MustHaveArtifact:
    path: str
    provides: str
    min_lines: int | None = None
    exports: list[str] = field(default_factory=list)
    contains: str | None = None


@dataclass(slots=True)
class MustHaveKeyLink:
    from_: str
    to: str
    via: str
    pattern: str | None = None


@dataclass(slots=True)
class MustHaves:
    truths: list[str] = field(default_factory=list)
    artifacts: list[MustHaveArtifact] = field(default_factory=list)
    key_links: list[MustHaveKeyLink] = field(default_factory=list)


@dataclass(slots=True)
class PlanFrontmatter:
    phase: str = ""
    plan: str = ""
    type: str = "execute"
    wave: int = 1
    depends_on: list[str] = field(default_factory=list)
    files_modified: list[str] = field(default_factory=list)
    autonomous: bool = True
    requirements: list[str] = field(default_factory=list)
    must_haves: MustHaves = field(default_factory=MustHaves)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PlanTask:
    type: str
    name: str
    files: list[str] = field(default_factory=list)
    read_first: list[str] = field(default_factory=list)
    action: str = ""
    verify: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    done: str = ""


@dataclass(slots=True)
class ParsedPlan:
    frontmatter: PlanFrontmatter
    objective: str
    execution_context: list[str]
    context_refs: list[str]
    tasks: list[PlanTask]
    raw: str


@dataclass(slots=True)
class SessionOptions:
    max_turns: int | None = None
    max_budget_usd: float | None = None
    model: str | None = None
    cwd: str | Path | None = None
    allowed_tools: list[str] | None = None


@dataclass(slots=True)
class SessionUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass(slots=True)
class PlanResultError:
    subtype: str
    messages: list[str]


@dataclass(slots=True)
class PlanResult:
    success: bool
    session_id: str = ""
    total_cost_usd: float = 0.0
    duration_ms: int = 0
    usage: SessionUsage = field(default_factory=SessionUsage)
    num_turns: int = 0
    error: PlanResultError | None = None


def event_type_name(value: Any) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)
