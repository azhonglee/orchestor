from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time

from ..command_refs import replace_command_references
from .common import emit_hook_context, read_project_config, read_stdin_payload

WARNING_THRESHOLD = 35
CRITICAL_THRESHOLD = 25
STALE_SECONDS = 60
DEBOUNCE_CALLS = 5


def _warn_path(session_id: str) -> Path:
    return Path(tempfile.gettempdir()) / f"claude-ctx-{session_id}-warned.json"


def _metrics_path(session_id: str) -> Path:
    return Path(tempfile.gettempdir()) / f"claude-ctx-{session_id}.json"


def main() -> int:
    data = read_stdin_payload()
    session_id = str(data.get("session_id") or "")
    if not session_id:
        return 0

    cwd = Path(str(data.get("cwd") or Path.cwd()))
    config = read_project_config(cwd)
    hook_config = config.get("hooks") if isinstance(config.get("hooks"), dict) else {}
    if hook_config.get("context_warnings") is False:
        return 0

    metrics_file = _metrics_path(session_id)
    if not metrics_file.exists():
        return 0

    try:
        metrics = json.loads(metrics_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0

    timestamp = int(metrics.get("timestamp") or 0)
    if timestamp and time.time() - timestamp > STALE_SECONDS:
        return 0

    remaining = metrics.get("remaining_percentage")
    used_pct = metrics.get("used_pct")
    if not isinstance(remaining, (int, float)) or remaining > WARNING_THRESHOLD:
        return 0

    warn_file = _warn_path(session_id)
    warn_state = {"callsSinceWarn": 0, "lastLevel": None}
    first_warn = True
    if warn_file.exists():
        first_warn = False
        try:
            loaded = json.loads(warn_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = {}
        if isinstance(loaded, dict):
            warn_state.update(loaded)

    warn_state["callsSinceWarn"] = int(warn_state.get("callsSinceWarn") or 0) + 1
    current_level = "critical" if remaining <= CRITICAL_THRESHOLD else "warning"
    severity_escalated = current_level == "critical" and warn_state.get("lastLevel") == "warning"
    if not first_warn and warn_state["callsSinceWarn"] < DEBOUNCE_CALLS and not severity_escalated:
        warn_file.write_text(json.dumps(warn_state, ensure_ascii=False), encoding="utf-8")
        return 0

    warn_state["callsSinceWarn"] = 0
    warn_state["lastLevel"] = current_level
    warn_file.write_text(json.dumps(warn_state, ensure_ascii=False), encoding="utf-8")

    is_orchestrator_active = cwd.joinpath(".planning", "STATE.md").exists()
    if current_level == "critical":
        if is_orchestrator_active:
            message = (
                f"CONTEXT CRITICAL: Usage at {used_pct}%. Remaining: {remaining}%. "
                "Context is nearly exhausted. Do NOT start new complex work or write handoff files — "
                "Orchestrator state is already tracked in STATE.md. Inform the user so they can run "
                "$oct-pause-work at the next natural stopping point."
            )
        else:
            message = (
                f"CONTEXT CRITICAL: Usage at {used_pct}%. Remaining: {remaining}%. "
                "Context is nearly exhausted. Inform the user that context is low and ask how they "
                "want to proceed. Do NOT autonomously save state or write handoff files unless the user asks."
            )
    else:
        if is_orchestrator_active:
            message = (
                f"CONTEXT WARNING: Usage at {used_pct}%. Remaining: {remaining}%. "
                "Context is getting limited. Avoid starting new complex work. If not between "
                "defined plan steps, inform the user so they can prepare to pause."
            )
        else:
            message = (
                f"CONTEXT WARNING: Usage at {used_pct}%. Remaining: {remaining}%. "
                "Be aware that context is getting limited. Avoid unnecessary exploration or "
                "starting new complex work."
            )

    message = replace_command_references(message, cwd=cwd)
    hook_event = "AfterTool" if os.environ.get("GEMINI_API_KEY") else "PostToolUse"
    return emit_hook_context(hook_event, message)


if __name__ == "__main__":
    raise SystemExit(main())
