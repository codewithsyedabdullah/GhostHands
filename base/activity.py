"""Session activity log (pure-Python port of GhostHands app/activity.js).

Keeps the last 50 requests in memory with step actions, durations, verification
counts, and optional provider-reported token/cost totals. Never stores user
prompts or screenshots.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

MAX_ACTIVITY_ENTRIES = 50


@dataclass
class StepRecord:
    action: str
    state: str = "Done"
    ms: int = 0
    duration_ms: int | None = None
    check_ms: int | None = None
    sequence_sent: int | None = None
    sequence_total: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "state": self.state,
            "ms": self.ms,
            "duration": self.duration_ms,
            "checkMs": self.check_ms,
            "sequence": (
                {"sent": self.sequence_sent, "total": self.sequence_total}
                if self.sequence_total is not None
                else None
            ),
        }


@dataclass
class ActivityEntry:
    status: str
    provider: str = "local"
    at_ms: int = field(default_factory=lambda: int(time.time() * 1000))
    elapsed_ms: int | None = None
    first_dispatch_ms: int | None = None
    steps: list[StepRecord] = field(default_factory=list)
    discarded: int = 0
    tokens: int | None = None
    usd: float | None = None
    hint: str = ""

    def format_summary(self) -> str:
        verified = sum(1 for s in self.steps if s.state == "Verified")
        replans = sum(1 for s in self.steps if s.state == "Replanning")
        parts = [self.provider]
        if self.elapsed_ms is not None:
            parts.append(f"{self.elapsed_ms / 1000.0:.1f} s")
        if self.first_dispatch_ms is not None:
            parts.append(f"First dispatch {self.first_dispatch_ms} ms")
        if verified:
            parts.append(f"{verified} verified")
        if replans:
            parts.append(f"{replans} replanned")
        if self.discarded:
            parts.append(f"{self.discarded} skipped")
        if self.tokens is not None:
            parts.append(f"{self.tokens:,} tokens")
        if self.usd is not None:
            parts.append(f"${self.usd:.6f}")
        return " · ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "provider": self.provider,
            "at": self.at_ms,
            "elapsed": self.elapsed_ms,
            "firstDispatch": self.first_dispatch_ms,
            "steps": [s.to_dict() for s in self.steps],
            "discarded": self.discarded,
            "tokens": self.tokens,
            "usd": self.usd,
            "hint": self.hint,
        }


class ActivityLog:
    """Thread-safe in-memory log of the last 50 session requests."""

    def __init__(self, max_entries: int = MAX_ACTIVITY_ENTRIES) -> None:
        self._max = max(1, int(max_entries))
        self._lock = threading.Lock()
        self._entries: list[ActivityEntry] = []
        self.simulation: bool = False
        self.work_scope: str = ""

    def record(self, entry: ActivityEntry) -> None:
        with self._lock:
            self._entries.insert(0, entry)
            if len(self._entries) > self._max:
                self._entries = self._entries[: self._max]

    def entries(self) -> list[ActivityEntry]:
        with self._lock:
            return list(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "simulation": self.simulation,
                "scope": self.work_scope,
                "entries": [e.to_dict() for e in self._entries],
            }
