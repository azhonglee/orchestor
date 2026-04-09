from __future__ import annotations

from .types import ParsedPlan, PlanResult, SessionOptions


def run_plan_session(
    plan: ParsedPlan,
    *,
    options: SessionOptions | None = None,
) -> PlanResult:
    raise NotImplementedError(
        "Orchestrator runtime execution parity is not implemented in this Python SDK slice."
    )


def run_phase_step_session(
    prompt: str,
    *,
    options: SessionOptions | None = None,
) -> PlanResult:
    raise NotImplementedError(
        "Orchestrator runtime execution parity is not implemented in this Python SDK slice."
    )
