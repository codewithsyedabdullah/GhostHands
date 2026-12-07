"""Window detection for GhostHands (Teammate 3: Desktop Automation & Perception).

Lists active/top windows on Windows using pywinauto (UIA backend). Read-only
inspection — no window is modified.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class WindowInfo:
    """Information about a top-level window."""

    title: str
    class_name: str
    handle: int
    is_active: bool
    is_visible: bool


def get_top_windows() -> list[WindowInfo]:
    """Return all visible top-level windows."""
    try:
        from pywinauto import Desktop  # type: ignore
    except Exception:
        return []

    desktop = Desktop(backend="uia")
    windows: list[WindowInfo] = []
    try:
        all_wins = desktop.windows()
    except Exception:
        return []
    active_title = _active_window_title()
    for win in all_wins:
        try:
            title = win.window_text() or ""
            if not title:
                continue
            windows.append(
                WindowInfo(
                    title=title,
                    class_name=(win.class_name() or ""),
                    handle=int(win.handle or 0),
                    is_active=(title == active_title),
                    is_visible=win.is_visible(),
                )
            )
        except Exception:
            continue
    return windows


def find_window(title_substring: str) -> WindowInfo | None:
    """Find the first visible window whose title contains `title_substring`."""
    for win in get_top_windows():
        if title_substring.lower() in win.title.lower():
            return win
    return None


def _active_window_title() -> str:
    """Return the title of the foreground window, or empty string."""
    try:
        import win32gui  # type: ignore

        return win32gui.GetWindowText(win32gui.GetForegroundWindow()) or ""
    except Exception:
        return ""
