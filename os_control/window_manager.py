"""Fast, reliable window enumeration, fullscreen detection, and foreground focus manager."""

from __future__ import annotations

import threading
from typing import Any

from dsa.levenshtein import best_fuzzy_match


def list_windows(timeout_s: float = 1.5) -> list[dict[str, Any]]:
    """List visible top-level windows without blocking the UI thread."""
    result: list[dict[str, Any]] = []

    def _worker() -> None:
        try:
            import win32gui  # type: ignore

            def _enum_cb(hwnd: int, _: Any) -> None:
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd).strip()
                    if title:
                        result.append({"hwnd": hwnd, "title": title})

            win32gui.EnumWindows(_enum_cb, None)
        except Exception:
            pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=timeout_s)
    return result


def get_foreground_window_info(timeout_s: float = 1.0) -> dict[str, Any]:
    """Return foreground window title, rect, monitor rect, and true fullscreen status."""
    info: dict[str, Any] = {
        "hwnd": 0,
        "title": "",
        "rect": (0, 0, 0, 0),
        "monitor": (0, 0, 0, 0),
        "is_fullscreen": False,
    }

    def _worker() -> None:
        try:
            import win32api  # type: ignore
            import win32gui  # type: ignore

            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return
            title = (win32gui.GetWindowText(hwnd) or "").strip()
            rect = win32gui.GetWindowRect(hwnd)
            info["hwnd"] = int(hwnd)
            info["title"] = title
            info["rect"] = tuple(int(v) for v in rect)

            hmon = win32api.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            mon_info = win32api.GetMonitorInfo(hmon)
            mrect = tuple(int(v) for v in mon_info["Monitor"])
            info["monitor"] = mrect

            wl, wt, wr, wb = info["rect"]
            ml, mt, mr, mb = mrect
            if (mr - ml) > 0 and (mb - mt) > 0:
                info["is_fullscreen"] = (
                    wl <= ml + 2 and wt <= mt + 2 and wr >= mr - 2 and wb >= mb - 2
                )
        except Exception:
            pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=timeout_s)
    return info


def find_window(query: str, timeout_s: float = 1.5) -> dict[str, Any] | None:
    """Find a visible window matching `query` by substring or fuzzy match."""
    windows = list_windows(timeout_s=timeout_s)
    if not windows:
        return None
    q = query.strip().lower()
    exact = next((w for w in windows if q in w["title"].lower()), None)
    if exact is not None:
        return exact
    best = best_fuzzy_match(query, [w["title"] for w in windows], max_distance=6)
    if best:
        return next((w for w in windows if w["title"] == best), None)
    return None


def focus_window(query: str, timeout_s: float = 1.5) -> str | None:
    """Bring the matching window reliably to the foreground on Windows."""
    exact = find_window(query, timeout_s=timeout_s)
    if exact is None:
        return None

    try:
        import win32api  # type: ignore
        import win32con  # type: ignore
        import win32gui  # type: ignore
        import win32process  # type: ignore

        hwnd = exact["hwnd"]
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

        fg_hwnd = win32gui.GetForegroundWindow()
        fg_tid, _ = win32process.GetWindowThreadProcessId(fg_hwnd) if fg_hwnd else (0, 0)
        cur_tid = win32api.GetCurrentThreadId()
        attached = False
        try:
            if fg_tid and fg_tid != cur_tid:
                win32process.AttachThreadInput(fg_tid, cur_tid, True)
                attached = True
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        finally:
            if attached:
                win32process.AttachThreadInput(fg_tid, cur_tid, False)
        return exact["title"]
    except Exception:
        return exact["title"]
