"""GhostHands Per-App Notes.

Stores short user/built-in per-app rules (max 10 apps, 5 lines/app, 200 chars/line)
so the planner respects app-specific quirks (e.g., YouTube single 'f' fullscreen).
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

DEFAULT_APP_NOTES: dict[str, list[str]] = {
    "chrome": [
        "For YouTube or video fullscreen, press 'f' once; never click fullscreen AND press 'f'.",
        "Never re-press 'f' when the window is already fullscreen.",
        "Use F11 for general browser fullscreen.",
    ],
    "edge": [
        "For YouTube or video fullscreen, press 'f' once; never click fullscreen AND press 'f'.",
        "Never re-press 'f' when the window is already fullscreen.",
    ],
    "explorer": [
        "Use Ctrl+L to focus the File Explorer address bar.",
    ],
}

MAX_APPS = 10
MAX_LINES = 5
MAX_CHARS = 200


def _app_key(name: str) -> str:
    return (name or "").strip().lower().removesuffix(".exe").removesuffix(".app").strip()


class AppNotes:
    """Atomic JSON store for per-app automation hints."""

    def __init__(self, path: str | Path | None = None) -> None:
        if path is None:
            path = Path.home() / ".ghosthands" / "app_notes.json"
        self.path = Path(path).expanduser()

    def _read(self) -> dict[str, list[str]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            apps = raw.get("apps") if isinstance(raw, dict) else {}
            if isinstance(apps, dict):
                return {
                    str(k): [str(line)[:MAX_CHARS] for line in v[:MAX_LINES]]
                    for k, v in list(apps.items())[:MAX_APPS]
                    if isinstance(v, list)
                }
        except FileNotFoundError:
            pass
        except Exception:
            pass
        return {}

    def _write(self, apps: dict[str, list[str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix="app_notes.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "apps": apps}, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def add(self, app: str, line: str) -> list[str]:
        key = _app_key(app)
        clean = (line or "").strip()[:MAX_CHARS]
        if not key or not clean:
            raise ValueError("App name and note line must be non-empty.")
        data = self._read()
        lines = data.get(key, [])
        if clean not in lines:
            lines = (lines + [clean])[:MAX_LINES]
        data[key] = lines
        self._write(data)
        return lines

    def for_window_title(self, title: str) -> list[str]:
        low = (title or "").lower()
        notes: list[str] = []
        custom = self._read()
        for source in (DEFAULT_APP_NOTES, custom):
            for app, lines in source.items():
                if _app_key(app) and _app_key(app) in low:
                    for line in lines:
                        if line not in notes:
                            notes.append(line)
        return notes[:MAX_LINES]
