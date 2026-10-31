"""Ground-truth helpers: which window is the real target, what changed on screen, what is under the cursor.

Every mutating action (click, scroll, type, open_app) uses these so GhostHands can report what
REALLY happened instead of assuming success.
"""

from __future__ import annotations

import ctypes
import os
import platform
import threading
import time
from collections.abc import Callable
from typing import Any

_IS_WIN = platform.system().lower() == "windows"
_SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow"}
_SKIP_TITLES = {"program manager", "windows input experience", "microsoft text input application", "settings (background)"}


# --------------------------------------------------------------------------- windows

def _window_pid(hwnd: int) -> int:
    try:
        import win32process  # type: ignore

        return int(win32process.GetWindowThreadProcessId(hwnd)[1])
    except Exception:
        return 0


def is_own_window(hwnd: int) -> bool:
    """True for any window owned by this GhostHands process (orb, bar, overlay, settings)."""
    return bool(hwnd) and _window_pid(hwnd) == os.getpid()


def window_process_name(hwnd: int) -> str:
    """Lower-case exe stem (e.g. 'code', 'opencode', 'chrome') for a window, '' if unknown."""
    if not _IS_WIN or not hwnd:
        return ""
    try:
        pid = _window_pid(hwnd)
        if not pid:
            return ""
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.splitext(os.path.basename(buf.value))[0].lower()
        finally:
            k32.CloseHandle(h)
    except Exception:
        pass
    return ""


def _is_cloaked(hwnd: int) -> bool:
    try:
        cloaked = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        return bool(cloaked.value)
    except Exception:
        return False


def list_external_windows(limit: int = 20) -> list[dict[str, Any]]:
    """Visible, non-minimized top-level windows in Z-order (front first), excluding GhostHands & the shell."""
    out: list[dict[str, Any]] = []
    if not _IS_WIN:
        return out
    try:
        import win32con  # type: ignore
        import win32gui  # type: ignore

        def _cb(hwnd: int, _: Any) -> None:
            if len(out) >= limit or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
                return
            title = (win32gui.GetWindowText(hwnd) or "").strip()
            if not title or title.lower() in _SKIP_TITLES or is_own_window(hwnd) or _is_cloaked(hwnd):
                return
            if win32gui.GetClassName(hwnd) in _SHELL_CLASSES:
                return
            if win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
                return
            left, t, r, b = win32gui.GetWindowRect(hwnd)
            if (r - left) < 200 or (b - t) < 120:
                return
            out.append({"hwnd": int(hwnd), "title": title, "rect": (left, t, r, b), "process": window_process_name(hwnd)})

        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return out


def get_target_window() -> dict[str, Any] | None:
    """The window the user actually means: the foreground window, unless that's GhostHands itself
    (orb / command bar / settings) or the desktop shell - then the top-most external window."""
    if not _IS_WIN:
        return None
    try:
        import win32gui  # type: ignore

        fg = win32gui.GetForegroundWindow()
        if fg and not is_own_window(fg) and win32gui.GetClassName(fg) not in _SHELL_CLASSES:
            title = (win32gui.GetWindowText(fg) or "").strip()
            left, t, r, b = win32gui.GetWindowRect(fg)
            if (r - left) >= 120 and (b - t) >= 80:
                return {"hwnd": int(fg), "title": title, "rect": (left, t, r, b), "process": window_process_name(fg)}
    except Exception:
        pass
    wins = list_external_windows(limit=1)
    return wins[0] if wins else None


def activate_window(hwnd: int) -> bool:
    """Give a window real keyboard focus (restore + foreground with thread-attach trick). Returns success."""
    if not _IS_WIN or not hwnd:
        return False
    try:
        import win32api  # type: ignore
        import win32con  # type: ignore
        import win32gui  # type: ignore
        import win32process  # type: ignore

        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        fg = win32gui.GetForegroundWindow()
        fg_tid = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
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
        time.sleep(0.12)
        return win32gui.GetForegroundWindow() == hwnd
    except Exception:
        return False


def foreground_summary() -> dict[str, Any]:
    """Title + process of whatever is in front right now (even if it's GhostHands)."""
    info = {"title": "", "process": "", "hwnd": 0, "own": False}
    if not _IS_WIN:
        return info
    try:
        import win32gui  # type: ignore

        fg = win32gui.GetForegroundWindow()
        if fg:
            info.update(
                hwnd=int(fg),
                title=(win32gui.GetWindowText(fg) or "").strip(),
                process=window_process_name(fg),
                own=is_own_window(fg),
            )
    except Exception:
        pass
    return info


# --------------------------------------------------------------------------- pixels

def grab_gray(rect: tuple[int, int, int, int] | None = None, max_width: int = 320) -> Any | None:
    """Capture a screen region (default: primary monitor) as a small grayscale PIL image for diffing."""
    try:
        from PIL import Image  # type: ignore

        img = None
        try:
            import mss  # type: ignore

            with mss.mss() as sct:
                mon = sct.monitors[1]
                if rect is None:
                    box = dict(mon)
                else:
                    left = max(int(mon["left"]), int(rect[0]))
                    t = max(int(mon["top"]), int(rect[1]))
                    r = min(int(mon["left"] + mon["width"]), int(rect[2]))
                    b = min(int(mon["top"] + mon["height"]), int(rect[3]))
                    if r - left < 8 or b - t < 8:
                        return None
                    box = {"left": left, "top": t, "width": r - left, "height": b - t}
                raw = sct.grab(box)
                img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        except Exception:
            from PIL import ImageGrab  # type: ignore

            img = ImageGrab.grab(bbox=tuple(rect) if rect else None)
        if img is None:
            return None
        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, max(8, int(img.height * ratio))))
        return img.convert("L")
    except Exception:
        return None


def diff_ratio(a: Any, b: Any, threshold: int = 24) -> float:
    """Fraction of pixels whose gray value moved by more than `threshold` (0.0 identical .. 1.0 all different)."""
    if a is None or b is None:
        return 1.0
    try:
        from PIL import ImageChops  # type: ignore

        if a.size != b.size:
            b = b.resize(a.size)
        hist = ImageChops.difference(a, b).histogram()
        total = sum(hist)
        return sum(hist[threshold + 1:]) / float(max(1, total))
    except Exception:
        return 1.0


def detect_vertical_scroll(before: Any, after: Any, max_shift: int | None = None) -> dict[str, Any]:
    """Decide whether page content moved vertically between two gray frames.

    Returns {"changed": bool, "direction": "down"|"up"|None, "shift": int px (small-frame), "diff": float}.
    Robust to small animations: a real scroll is a clean vertical translation, not just 'pixels differ'.
    """
    res: dict[str, Any] = {"changed": False, "direction": None, "shift": 0, "diff": 0.0}
    if before is None or after is None:
        res["changed"] = True  # cannot tell -> do not claim failure
        res["unknown"] = True
        return res
    try:
        import numpy as np  # type: ignore

        a = np.asarray(before, dtype=np.float32)
        b = np.asarray(after.resize(before.size) if after.size != before.size else after, dtype=np.float32)
        h = a.shape[0]
        zero_err = float(np.mean(np.abs(a - b)))
        res["diff"] = round(diff_ratio(before, after), 4)
        if zero_err < 0.8 and res["diff"] < 0.004:
            return res
        max_shift = int(max_shift or max(4, h // 2))
        best_err, best_s = zero_err, 0
        for s in range(1, min(max_shift, h - 8) + 1):
            # content moved UP by s rows (scrolled down): after[:h-s] == before[s:]
            e_down = float(np.mean(np.abs(a[s:] - b[: h - s])))
            # content moved DOWN by s rows (scrolled up): after[s:] == before[:h-s]
            e_up = float(np.mean(np.abs(a[: h - s] - b[s:])))
            if e_down < best_err:
                best_err, best_s = e_down, s
            if e_up < best_err:
                best_err, best_s = e_up, -s
        if best_s != 0 and best_err < 0.72 * zero_err:
            res.update(changed=True, direction="down" if best_s > 0 else "up", shift=abs(best_s))
        elif zero_err > 6.0 or res["diff"] > 0.02:
            res["changed"] = True  # content changed but not as a clean scroll (page load, video, animation)
        return res
    except Exception:
        d = diff_ratio(before, after)
        res.update(changed=d > 0.006, diff=round(d, 4))
        return res


# --------------------------------------------------------------------------- UIA

def _run_with_timeout(fn: Callable[[], Any], timeout_s: float) -> Any:
    box: dict[str, Any] = {}

    def _w() -> None:
        try:
            box["v"] = fn()
        except Exception:
            box["v"] = None

    t = threading.Thread(target=_w, daemon=True)
    t.start()
    t.join(timeout=timeout_s)
    return box.get("v")


def element_at_point(px: int, py: int, timeout_s: float = 0.9) -> dict[str, str] | None:
    """Name/role of the UI Automation element under a screen pixel (what a click there would really hit)."""
    if not _IS_WIN:
        return None

    def _q() -> dict[str, str] | None:
        from pywinauto import Desktop  # type: ignore

        w = Desktop(backend="uia").from_point(int(px), int(py))
        if w is None:
            return None
        info = w.element_info
        return {"name": str(info.name or "").strip(), "role": str(info.control_type or "")}

    return _run_with_timeout(_q, timeout_s)


def wait_until(predicate: Callable[[], Any], timeout_s: float = 5.0, interval_s: float = 0.25) -> Any:
    """Poll `predicate` until it returns a truthy value or the timeout expires."""
    deadline = time.monotonic() + max(0.0, timeout_s)
    while True:
        val = predicate()
        if val:
            return val
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval_s)
