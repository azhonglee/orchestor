from __future__ import annotations

from pathlib import Path
from typing import Callable

from .event_stream import OrchestratorEventStream
from .init_runner import InitRunner
from .phase_runner import PhaseRunner
from .plan_parser import parse_plan, parse_plan_file
from .types import ParsedPlan, SessionOptions, OrchestratorEvent, TransportHandler


class Orchestrator:
    def __init__(
        self,
        project_dir: str | Path,
        *,
        model: str | None = None,
        max_budget_usd: float = 5.0,
        max_turns: int = 50,
        auto_mode: bool = False,
    ) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.default_model = model
        self.default_max_budget_usd = max_budget_usd
        self.default_max_turns = max_turns
        self.auto_mode = auto_mode
        self.event_stream = OrchestratorEventStream()
        self.init_runner = InitRunner(self.project_dir)
        self.phase_runner = PhaseRunner(self.project_dir)

    def on_event(self, handler: Callable[[OrchestratorEvent], None]) -> None:
        self.event_stream.on(handler)

    def add_transport(self, handler: TransportHandler) -> None:
        self.event_stream.add_transport(handler)

    def load_plan(self, plan_path: str | Path) -> ParsedPlan:
        plan_file = Path(plan_path)
        if not plan_file.is_absolute():
            plan_file = self.project_dir / plan_file
        return parse_plan_file(plan_file)

    def parse_plan(self, content: str) -> ParsedPlan:
        return parse_plan(content)

    def execute_plan(
        self,
        plan_path: str | Path,
        options: SessionOptions | None = None,
    ) -> None:
        self.load_plan(plan_path)
        raise NotImplementedError(
            "Orchestrator runtime execution parity is not implemented in this Python SDK slice."
        )
