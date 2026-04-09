from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any


def read_stdin_payload() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
    except Exception:
        return {}
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def emit_hook_context(hook_event_name: str, message: str) -> int:
    payload = {
        "hookSpecificOutput": {
            "hookEventName": hook_event_name,
            "additionalContext": message,
        }
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    return 0


def read_json_file(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def read_project_config(cwd: Path | str) -> dict[str, Any]:
    return read_json_file(Path(cwd) / ".planning" / "config.json")


def detect_codex_dir(base_dir: Path) -> Path:
    configured = os.environ.get("CODEX_HOME")
    if configured:
        configured_dir = Path(configured).expanduser()
        if configured_dir.joinpath("orchestrator", "VERSION").exists():
            return configured_dir
    return base_dir / ".codex"
