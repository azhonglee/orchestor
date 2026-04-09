from __future__ import annotations

from pathlib import Path
from typing import Any

from orchestrator import init as runtime_init


class InitRunner:
    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).resolve()

    def new_project_info(self) -> dict[str, Any]:
        return runtime_init.cmd_init_new_project(self.project_dir)

    def resume_info(self) -> dict[str, Any]:
        return runtime_init.cmd_init_resume(self.project_dir)

    def progress(self) -> dict[str, Any]:
        return runtime_init.cmd_init_progress(self.project_dir)

    def run(self, input_text: str) -> dict[str, Any]:
        raise NotImplementedError(
            "Init workflow session parity is not implemented in this Python SDK slice."
        )
