from __future__ import annotations

from collections.abc import Callable

from .types import OrchestratorEvent, TransportHandler


class OrchestratorEventStream:
    def __init__(self) -> None:
        self._listeners: list[Callable[[OrchestratorEvent], None]] = []
        self._transports: list[TransportHandler] = []

    def on(self, handler: Callable[[OrchestratorEvent], None]) -> None:
        self._listeners.append(handler)

    def add_transport(self, handler: TransportHandler) -> None:
        self._transports.append(handler)

    def remove_transport(self, handler: TransportHandler) -> None:
        self._transports = [transport for transport in self._transports if transport is not handler]

    def close_all(self) -> None:
        for transport in list(self._transports):
            try:
                transport.close()
            except Exception:
                pass
        self._transports.clear()

    def emit_event(self, event: OrchestratorEvent) -> None:
        for handler in list(self._listeners):
            try:
                handler(event)
            except Exception:
                pass

        for transport in list(self._transports):
            try:
                transport.on_event(event)
            except Exception:
                pass
