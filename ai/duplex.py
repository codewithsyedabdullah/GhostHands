"""GhostHands Duplex Session & Thread-Safe Event Bus."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class DuplexStatus(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    ACTING = "acting"
    SPEAKING = "speaking"
    ERROR = "error"


@dataclass(frozen=True)
class DuplexEvent:
    kind: str  # status | transcript | reply | action | pointer | confirm | level | error
    payload: dict[str, Any] = field(default_factory=dict)


class EventBus:
    """Thread-safe pub/sub bus connecting Voice, Orchestrator, and GhostHands Overlay UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: list[Callable[[DuplexEvent], None]] = []

    def subscribe(self, fn: Callable[[DuplexEvent], None]) -> Callable[[], None]:
        with self._lock:
            self._subs.append(fn)

        def _unsub() -> None:
            with self._lock:
                if fn in self._subs:
                    self._subs.remove(fn)

        return _unsub

    def emit(self, kind: str, **payload: Any) -> None:
        ev = DuplexEvent(kind=kind, payload=payload)
        with self._lock:
            subs = list(self._subs)
        for fn in subs:
            try:
                fn(ev)
            except Exception:
                pass
