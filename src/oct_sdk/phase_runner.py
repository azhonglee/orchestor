from __future__ import annotations

from pathlib import Path
from typing import Any

from orchestrator import init as runtime_init
from orchestrator import phase as runtime_phase


class PhaseRunner:
    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).resolve()

    def describe_phase(self, phase_number: str) -> dict[str, Any]:
        return runtime_init.cmd_init_execute_phase(self.project_dir, str(phase_number))

    def plan_phase(self, phase_number: str) -> dict[str, Any]:
        return runtime_init.cmd_init_plan_phase(self.project_dir, str(phase_number))

    def verify_phase(self, phase_number: str) -> dict[str, Any]:
        return runtime_init.cmd_init_verify_work(self.project_dir, str(phase_number))

    def plan_index(self, phase_number: str) -> dict[str, Any]:
        return runtime_phase.phase_plan_index(self.project_dir, str(phase_number))

    def run(self, phase_number: str, *_: object, **__: object) -> dict[str, Any]:
        raise NotImplementedError(
            "Full phase execution parity is not implemented in this Python SDK slice."
        )
