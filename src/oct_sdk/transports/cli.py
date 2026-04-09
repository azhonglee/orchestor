from __future__ import annotations

from datetime import datetime
from typing import Any, TextIO

from ..types import event_type_name


def _format_time(timestamp: str) -> str:
    try:
        normalized = timestamp.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized).strftime("%H:%M:%S")
    except ValueError:
        return "??:??:??"


def _truncate(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value
    return value[: max_length - 1] + "..."


def _usd(value: float) -> str:
    return f"${value:.2f}"


class CLITransport:
    def __init__(self, out: TextIO | None = None) -> None:
        import sys

        self._out = out or sys.stdout
        self._running_cost_usd = 0.0

    def on_event(self, event: dict[str, Any]) -> None:
        try:
            self._out.write(self._format_event(event) + "\n")
        except Exception:
            pass

    def close(self) -> None:
        return None

    def _format_event(self, event: dict[str, Any]) -> str:
        event_type = event_type_name(event.get("type"))
        timestamp = _format_time(str(event.get("timestamp", "")))

        if event_type == "session_init":
            tools = event.get("tools") or []
            return (
                f"[{timestamp}] [INIT] Session started - model: {event.get('model')}, "
                f"tools: {len(tools)}, cwd: {event.get('cwd')}"
            )

        if event_type == "session_complete":
            duration_ms = float(event.get("durationMs", 0))
            return (
                f"[{timestamp}] [OK] Session complete - cost: {_usd(float(event.get('totalCostUsd', 0)))}, "
                f"turns: {int(event.get('numTurns', 0))}, duration: {duration_ms / 1000:.1f}s"
            )

        if event_type == "session_error":
            errors = ", ".join(str(item) for item in (event.get("errors") or []))
            return (
                f"[{timestamp}] [ERROR] Session failed - subtype: {event.get('errorSubtype')}, "
                f"errors: [{errors}]"
            )

        if event_type == "assistant_text":
            return f"[{timestamp}] {_truncate(str(event.get('text', '')), 200)}"

        if event_type == "tool_call":
            return (
                f"[{timestamp}] [TOOL] {event.get('toolName')}("
                f"{_truncate(str(event.get('input', {})), 80)})"
            )

        if event_type == "phase_start":
            return f"=== Orchestrator :: PHASE {event.get('phaseNumber')}: {event.get('phaseName')} ==="

        if event_type == "phase_complete":
            return (
                f"[{timestamp}] [PHASE] Phase {event.get('phaseNumber')} complete - success: {event.get('success')}, "
                f"cost: {_usd(float(event.get('totalCostUsd', 0)))}, running: {_usd(self._running_cost_usd)}"
            )

        if event_type == "phase_step_start":
            return f"> {event.get('step')}"

        if event_type == "phase_step_complete":
            marker = "OK" if event.get("success") else "FAIL"
            return f"[{marker}] {event.get('step')} ({int(event.get('durationMs', 0))}ms)"

        if event_type == "wave_start":
            return f"[WAVE] Wave {event.get('waveNumber')} ({event.get('planCount')} plans)"

        if event_type == "wave_complete":
            return (
                f"[{timestamp}] [WAVE] Wave {event.get('waveNumber')} complete - "
                f"{event.get('successCount')} success, {event.get('failureCount')} failed, "
                f"{int(event.get('durationMs', 0))}ms"
            )

        if event_type == "cost_update":
            self._running_cost_usd += float(event.get("sessionCostUsd", 0))
            return (
                f"[{timestamp}] Cost: session {_usd(float(event.get('sessionCostUsd', 0)))}, "
                f"running {_usd(self._running_cost_usd)}"
            )

        if event_type == "milestone_start":
            return f"=== Orchestrator Milestone ({event.get('phaseCount')} phases) ==="

        if event_type == "milestone_complete":
            return (
                f"[{timestamp}] [MILESTONE] complete - success: {event.get('success')}, "
                f"cost: {_usd(float(event.get('totalCostUsd', 0)))}, running: {_usd(self._running_cost_usd)}"
            )

        if event_type == "init_research_spawn":
            return f"[INIT] Spawning {event.get('sessionCount')} researchers"

        return f"[{timestamp}] [EVENT] {event_type}"
