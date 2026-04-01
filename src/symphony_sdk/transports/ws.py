from __future__ import annotations


class WSTransport:
    def __init__(self, port: int) -> None:
        self.port = port
        self._closed = False

    def start(self) -> None:
        raise RuntimeError(
            "WebSocket transport requires optional runtime support that is not included in this Python SDK slice."
        )

    def on_event(self, event: dict[str, object]) -> None:
        return None

    def close(self) -> None:
        self._closed = True
