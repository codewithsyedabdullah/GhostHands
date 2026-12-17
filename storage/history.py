"""Action history storage for GhostHands."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class HistoryEntry:
    timestamp: str
    action_type: str
    status: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


class ActionHistory:
    def __init__(self) -> None:
        self._entries: list[HistoryEntry] = []

    def add(self, action_type: str, status: str, message: str, **details: Any) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now(UTC).isoformat(),
            action_type=action_type,
            status=status,
            message=message,
            details=details,
        )
        self._entries.append(entry)
        return entry

    def entries(self) -> list[HistoryEntry]:
        return list(self._entries)

    def clear(self) -> None:
        self._entries.clear()

    def to_dicts(self) -> list[dict[str, Any]]:
        return [asdict(e) for e in self._entries]

    def save_json(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dicts(), indent=2), encoding="utf-8")
        return path
