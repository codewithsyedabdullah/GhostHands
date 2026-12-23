"""Window control helpers (Windows-focused)."""

from __future__ import annotations

import time


def wait_for_window(title_substring: str, timeout_s: float = 10.0, poll_s: float = 0.25):
    """Return a pywinauto Desktop window wrapper matching title substring, or None."""
    try:
        from pywinauto import Desktop  # type: ignore
    except Exception:
        return None

    end = time.time() + timeout_s
    title_substring = title_substring.lower()
    while time.time() < end:
        try:
            windows = Desktop(backend="uia").windows()
            for win in windows:
                try:
                    title = (win.window_text() or "").lower()
                except Exception:
                    continue
                if title_substring in title:
                    return win
        except Exception:
            pass
        time.sleep(poll_s)
    return None


def focus_window(title_substring: str, timeout_s: float = 10.0) -> bool:
    win = wait_for_window(title_substring, timeout_s=timeout_s)
    if not win:
        return False
    try:
        win.set_focus()
        return True
    except Exception:
        try:
            win.minimize()
            win.restore()
            win.set_focus()
            return True
        except Exception:
            return False
