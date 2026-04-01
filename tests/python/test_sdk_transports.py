from __future__ import annotations

from io import StringIO

from symphony_sdk.event_stream import SymphonyEventStream
from symphony_sdk.transports.cli import CLITransport
from symphony_sdk.transports.ws import WSTransport


class _CaptureTransport:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []
        self.closed = False

    def on_event(self, event: dict[str, object]) -> None:
        self.events.append(event)

    def close(self) -> None:
        self.closed = True


def test_event_stream_fanout_reaches_listeners_and_transports() -> None:
    stream = SymphonyEventStream()
    transport = _CaptureTransport()
    seen: list[dict[str, object]] = []

    stream.on(seen.append)
    stream.add_transport(transport)
    stream.emit_event(
        {
            "type": "session_init",
            "timestamp": "2026-03-29T10:00:00Z",
            "sessionId": "sess-1",
            "model": "claude-sonnet",
            "tools": ["Read", "Write"],
            "cwd": "/tmp/project",
        }
    )

    assert seen == transport.events
    assert seen[0]["type"] == "session_init"


def test_cli_transport_formats_core_events() -> None:
    out = StringIO()
    transport = CLITransport(out)

    transport.on_event(
        {
            "type": "session_init",
            "timestamp": "2026-03-29T14:30:45.123Z",
            "sessionId": "sess-1",
            "model": "claude-sonnet",
            "tools": ["Read", "Write", "Bash"],
            "cwd": "/tmp/project",
        }
    )
    transport.on_event(
        {
            "type": "cost_update",
            "timestamp": "2026-03-29T14:30:45.123Z",
            "sessionId": "sess-1",
            "sessionCostUsd": 1.25,
            "cumulativeCostUsd": 1.25,
        }
    )
    transport.on_event(
        {
            "type": "session_complete",
            "timestamp": "2026-03-29T14:30:45.123Z",
            "sessionId": "sess-1",
            "success": True,
            "totalCostUsd": 1.25,
            "durationMs": 45600,
            "numTurns": 12,
        }
    )

    lines = out.getvalue().strip().splitlines()
    assert lines[0] == "[14:30:45] [INIT] Session started - model: claude-sonnet, tools: 3, cwd: /tmp/project"
    assert lines[1] == "[14:30:45] Cost: session $1.25, running $1.25"
    assert lines[2] == "[14:30:45] [OK] Session complete - cost: $1.25, turns: 12, duration: 45.6s"


def test_cli_transport_fallback_for_unknown_events() -> None:
    out = StringIO()
    transport = CLITransport(out)

    transport.on_event(
        {
            "type": "unknown_event",
            "timestamp": "2026-03-29T14:30:45.123Z",
            "sessionId": "sess-1",
        }
    )

    assert out.getvalue().strip() == "[14:30:45] [EVENT] unknown_event"


def test_ws_transport_close_is_safe_without_optional_dependency() -> None:
    transport = WSTransport(port=8765)
    transport.close()
