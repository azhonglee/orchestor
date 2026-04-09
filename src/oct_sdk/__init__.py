from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from .api import Orchestrator
from .event_stream import OrchestratorEventStream
from .init_runner import InitRunner
from .phase_runner import PhaseRunner
from .plan_parser import extract_frontmatter, parse_plan, parse_plan_file, parse_tasks
from .session_runner import run_phase_step_session, run_plan_session
from .transports import CLITransport, WSTransport
from .types import (
    MustHaveArtifact,
    MustHaveKeyLink,
    MustHaves,
    ParsedPlan,
    PhaseStepType,
    PhaseType,
    PlanFrontmatter,
    PlanResult,
    PlanResultError,
    PlanTask,
    SessionOptions,
    SessionUsage,
    OrchestratorEvent,
    OrchestratorEventType,
    TransportHandler,
)

try:
    __version__ = version("orchestrator-local")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = [
    "CLITransport",
    "InitRunner",
    "MustHaveArtifact",
    "MustHaveKeyLink",
    "MustHaves",
    "ParsedPlan",
    "PhaseRunner",
    "PhaseStepType",
    "PhaseType",
    "PlanFrontmatter",
    "PlanResult",
    "PlanResultError",
    "PlanTask",
    "SessionOptions",
    "SessionUsage",
    "Orchestrator",
    "OrchestratorEvent",
    "OrchestratorEventStream",
    "OrchestratorEventType",
    "TransportHandler",
    "WSTransport",
    "__version__",
    "extract_frontmatter",
    "parse_plan",
    "parse_plan_file",
    "parse_tasks",
    "run_phase_step_session",
    "run_plan_session",
]
