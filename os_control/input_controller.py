"""DPI-aware Windows/Cross-platform Mouse, Keyboard, Scroll, and CF_DIB Clipboard Controller."""

from __future__ import annotations

import ctypes
import io
import platform
import time
from typing import Any

from dsa.graph import cubic_bezier_points
from dsa.levenshtein import best_fuzzy_match

_DPI_INITIALIZED = False


def _ensure_dpi_aware() -> None:
    """Ensure Windows reports true physical pixels so screenshots & clicks align 1:1."""
    global _DPI_INITIALIZED
    if _DPI_INITIALIZED or platform.system().lower() != "windows":
        return
    _DPI_INITIALIZED = True
    try:
        # Per-Monitor DPI Aware v2 (Windows 10/11)
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _primary_monitor_rect() -> tuple[int, int, int, int]:
    """Return (left, top, width, height) of the primary monitor matching mss screenshots."""
    _ensure_dpi_aware()
    try:
        import mss  # type: ignore

        with mss.mss() as sct:
            m = sct.monitors[1]
            return int(m["left"]), int(m["top"]), int(m["width"]), int(m["height"])
    except Exception:
        pass
    if platform.system().lower() == "windows":
        try:
            import win32api  # type: ignore

            return 0, 0, int(win32api.GetSystemMetrics(0)), int(win32api.GetSystemMetrics(1))
        except Exception:
            pass
    try:
        import pyautogui  # type: ignore

        w, h = pyautogui.size()
        return 0, 0, int(w), int(h)
    except Exception:
        return 0, 0, 1920, 1080


def _screen_size() -> tuple[int, int]:
    _, _, w, h = _primary_monitor_rect()
    return w, h


def _monitor_bounds() -> tuple[int, int, int, int]:
    """Primary-monitor origin plus patchable screen size for coordinate mapping."""
    left, top, _w, _h = _primary_monitor_rect()
    w, h = _screen_size()
    return left, top, w, h


def normalize_chord(chord: str) -> list[str]:
    """Convert 'primary+t' chords to OS-specific key lists."""
    primary = "command" if platform.system().lower() == "darwin" else "ctrl"
    parts = [p.strip().lower() for p in chord.split("+") if p.strip()]
    return [primary if p == "primary" else p for p in parts]


def _scale_xy(x: float, y: float, raw_pixels: bool = False) -> tuple[int, int]:
    """Map fractional (0..1), normalized (0..1000), or raw physical pixel coords to primary monitor pixels."""
    left, top, w, h = _monitor_bounds()
    fx, fy = float(x), float(y)
    if raw_pixels or fx > 1000.0 or fy > 1000.0:
        return (
            left + int(round(max(0.0, min(w - 1, fx - left)))),
            top + int(round(max(0.0, min(h - 1, fy - top)))),
        )
    if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0 and (fx > 0.0 or fy > 0.0):
        return left + int(round(fx * max(1, w - 1))), top + int(round(fy * max(1, h - 1)))
    px = left + int(round(max(0.0, min(1000.0, fx)) / 1000.0 * max(1, w - 1)))
    py = top + int(round(max(0.0, min(1000.0, fy)) / 1000.0 * max(1, h - 1)))
    return px, py


def norm_to_px(nx: float, ny: float) -> tuple[int, int]:
    """Strict 0..1000 normalized -> primary-monitor pixel conversion (no fraction/raw-pixel guessing)."""
    left, top, w, h = _primary_monitor_rect()
    fx = max(0.0, min(1000.0, float(nx)))
    fy = max(0.0, min(1000.0, float(ny)))
    return left + int(round(fx / 1000.0 * max(1, w - 1))), top + int(round(fy / 1000.0 * max(1, h - 1)))


def px_to_norm(px: float, py: float) -> tuple[int, int]:
    left, top, w, h = _primary_monitor_rect()
    return (
        int(round((float(px) - left) * 1000.0 / max(1, w - 1))),
        int(round((float(py) - top) * 1000.0 / max(1, h - 1))),
    )


def cursor_pos() -> tuple[int, int] | None:
    """Current cursor position in physical pixels, or None when unavailable."""
    _ensure_dpi_aware()
    if platform.system().lower() == "windows":
        try:
            import win32api  # type: ignore

            x, y = win32api.GetCursorPos()
            return int(x), int(y)
        except Exception:
            pass
    try:
        import pyautogui  # type: ignore

        p = pyautogui.position()
        return int(p.x), int(p.y)
    except Exception:
        return None


def set_cursor(px: int, py: int) -> None:
    _ensure_dpi_aware()
    if platform.system().lower() == "windows":
        try:
            import win32api  # type: ignore

            win32api.SetCursorPos((int(px), int(py)))
            return
        except Exception:
            pass
    import pyautogui  # type: ignore

    pyautogui.moveTo(int(px), int(py))


def _native_move_and_click(px: int, py: int, button: str = "left", clicks: int = 1) -> None:
    _ensure_dpi_aware()
    if platform.system().lower() == "windows":
        try:
            import win32api  # type: ignore
            import win32con  # type: ignore

            m_left, m_top, w, h = _primary_monitor_rect()
            tx = int(max(m_left, min(m_left + w - 1, px)))
            ty = int(max(m_top, min(m_top + h - 1, py)))
            # Smooth short cubic Bezier glide so hover menus & web buttons register cleanly
            try:
                cur_x, cur_y = win32api.GetCursorPos()
                if abs(tx - cur_x) + abs(ty - cur_y) > 8:
                    mid1 = (cur_x + (tx - cur_x) * 0.35, cur_y + (ty - cur_y) * 0.15)
                    mid2 = (cur_x + (tx - cur_x) * 0.72, cur_y + (ty - cur_y) * 0.90)
                    for gx, gy in cubic_bezier_points((cur_x, cur_y), mid1, mid2, (tx, ty), steps=10):
                        win32api.SetCursorPos((int(gx), int(gy)))
                        time.sleep(0.008)
            except Exception:
                pass
            win32api.SetCursorPos((tx, ty))
            time.sleep(0.06)
            down_flag, up_flag = (
                (win32con.MOUSEEVENTF_RIGHTDOWN, win32con.MOUSEEVENTF_RIGHTUP)
                if button == "right"
                else (win32con.MOUSEEVENTF_LEFTDOWN, win32con.MOUSEEVENTF_LEFTUP)
            )
            for _ in range(max(1, clicks)):
                win32api.mouse_event(down_flag, 0, 0, 0, 0)
                time.sleep(0.035)
                win32api.mouse_event(up_flag, 0, 0, 0, 0)
                if clicks > 1:
                    time.sleep(0.06)
            return
        except Exception:
            pass

    import pyautogui  # type: ignore

    pyautogui.moveTo(px, py, duration=0.06)
    time.sleep(0.03)
    pyautogui.click(px, py, clicks=clicks, button=button)


def _find_uia_target(target: str) -> tuple[int, int] | None:
    """Locate a named button/tab/link/control via foreground UIA (exact -> word -> substring -> strict fuzzy)."""
    import re

    from os_control.screen_capture import list_ui_elements

    controls = list_ui_elements(timeout_s=1.5, limit=80)
    if not controls:
        return None
    q = target.strip().lower()
    if not q:
        return None
    # 1. Exact case-insensitive match
    for c in controls:
        if c["name"].strip().lower() == q:
            return int(c["x"]), int(c["y"])
    # 2. Whole-word match
    wb = re.compile(rf"\b{re.escape(q)}\b", re.I)
    for c in controls:
        if wb.search(c["name"]):
            return int(c["x"]), int(c["y"])
    # 3. Substring match
    for c in controls:
        if q in c["name"].lower():
            return int(c["x"]), int(c["y"])
    # 4. Strict fuzzy match only for longer labels
    if len(q) >= 5:
        best = best_fuzzy_match(target, [c["name"] for c in controls], max_distance=2)
        if best:
            for c in controls:
                if c["name"] == best:
                    return int(c["x"]), int(c["y"])
    return None


def preview_point(x: float | None = None, y: float | None = None, label: str = "Pointing", target: str | None = None) -> tuple[int, int] | None:
    """Fly the GhostHands-style companion cursor to (x, y) or UIA target without clicking."""
    from ui.cursor_overlay import COMPANION

    if target and str(target).strip():
        hit = _find_uia_target(str(target))
        if hit is not None:
            COMPANION.fly_to(hit[0], hit[1], label=label or str(target))
            return hit
    if x is not None and y is not None:
        px, py = _scale_xy(x, y)
        COMPANION.fly_to(px, py, label=label)
        return px, py
    return None


def click(
    x: float | None = None,
    y: float | None = None,
    button: str = "left",
    clicks: int = 1,
    target: str | None = None,
    label: str = "",
    raw_pixels: bool = False,
) -> None:
    from ui.cursor_overlay import COMPANION

    # If target is given, check for an exact UIA control match first (100% DPI-proof dead center!)
    if target and str(target).strip():
        hit = _find_uia_target(str(target))
        if hit is not None and (x is None or y is None or str(target).strip().lower() != ""):
            # Only override explicit (x, y) if the UIA match is strong/real
            if x is None or y is None:
                COMPANION.fly_to(hit[0], hit[1], label=label or f"Click {target}")
                _native_move_and_click(hit[0], hit[1], button=button, clicks=clicks)
                return

    if x is not None and y is not None:
        px, py = _scale_xy(x, y, raw_pixels=raw_pixels)
        COMPANION.fly_to(px, py, label=label or (str(target) if target else "Clicking"))
        _native_move_and_click(px, py, button=button, clicks=clicks)
        return

    import pyautogui  # type: ignore

    pyautogui.click(clicks=clicks, button=button)


def move(x: float, y: float) -> None:
    px, py = _scale_xy(x, y)
    if platform.system().lower() == "windows":
        try:
            import win32api  # type: ignore

            win32api.SetCursorPos((px, py))
            return
        except Exception:
            pass
    import pyautogui  # type: ignore

    pyautogui.moveTo(px, py, duration=0.1)


def drag_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 20,
) -> None:
    """Drag along a smooth cubic Bezier curve in pixel space."""
    import pyautogui  # type: ignore

    pts = cubic_bezier_points(p0, p1, p2, p3, steps=steps)
    if not pts:
        return
    pyautogui.moveTo(pts[0][0], pts[0][1])
    pyautogui.mouseDown()
    try:
        for px, py in pts[1:]:
            pyautogui.moveTo(px, py, duration=0.008)
    finally:
        pyautogui.mouseUp()


def type_text(text: str, interval: float = 0.01) -> None:
    import pyautogui  # type: ignore

    pyautogui.write(text, interval=interval)


def press_chord(chord: str) -> None:
    import pyautogui  # type: ignore

    keys = normalize_chord(chord)
    if len(keys) == 1:
        pyautogui.press(keys[0])
    elif keys:
        pyautogui.hotkey(*keys)


def scroll(dy: int, px: int | None = None, py: int | None = None) -> None:
    """Send mouse-wheel input. Windows routes the wheel to the window UNDER THE CURSOR,
    so callers should pass (px, py) over the content they want to scroll."""
    _ensure_dpi_aware()
    amount = int(dy)
    if px is not None and py is not None:
        try:
            set_cursor(int(px), int(py))
            time.sleep(0.05)
        except Exception:
            pass
    if platform.system().lower() == "windows":
        try:
            import win32api  # type: ignore
            import win32con  # type: ignore

            # Positive dy means scroll DOWN (negative WHEEL_DELTA on Windows)
            # 1 standard notch = 120 units; scale ~1.2 so dy=400 scrolls ~4 smooth notches
            wheel_delta = int(-amount * 1.2)
            if amount != 0 and abs(wheel_delta) < 120:
                wheel_delta = -120 if amount > 0 else 120
            # Send in chunks of 120 so apps with smooth-scrolling handle it accurately
            step = 120 if wheel_delta >= 0 else -120
            remaining = abs(wheel_delta)
            while remaining >= 120:
                win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, step, 0)
                remaining -= 120
                time.sleep(0.015)
            if remaining > 0:
                win32api.mouse_event(
                    win32con.MOUSEEVENTF_WHEEL, 0, 0, remaining if wheel_delta >= 0 else -remaining, 0
                )
            return
        except Exception:
            pass
    import pyautogui  # type: ignore

    pyautogui.scroll(-amount)


def copy_image_to_clipboard(image: Any) -> bool:
    """Copy a PIL Image to the Windows clipboard as CF_DIB for instant Ctrl+V paste."""
    if platform.system().lower() != "windows":
        return False
    try:
        import win32clipboard  # type: ignore

        output = io.BytesIO()
        image.convert("RGB").save(output, "BMP")
        data = output.getvalue()[14:]  # Strip 14-byte BMP file header -> CF_DIB
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
        finally:
            win32clipboard.CloseClipboard()
        return True
    except Exception:
        return False


def wait(seconds: float) -> None:
    time.sleep(max(0.0, min(15.0, float(seconds))))


def draw_circle_overlay(x: float, y: float, r: int = 34, label: str = "") -> None:
    from ui.cursor_overlay import COMPANION

    px, py = _scale_xy(x, y)
    COMPANION.draw_circle(px, py, r=r, label=label)


def draw_box_overlay(x1: float, y1: float, x2: float, y2: float, label: str = "") -> None:
    from ui.cursor_overlay import COMPANION

    px1, py1 = _scale_xy(x1, y1)
    px2, py2 = _scale_xy(x2, y2)
    COMPANION.draw_box(px1, py1, px2, py2, label=label)


def draw_arrow_overlay(x1: float, y1: float, x2: float, y2: float, label: str = "") -> None:
    from ui.cursor_overlay import COMPANION

    px1, py1 = _scale_xy(x1, y1)
    px2, py2 = _scale_xy(x2, y2)
    COMPANION.draw_arrow(px1, py1, px2, py2, label=label)


def draw_answer_overlay(text: str, x: float = 60, y: float = 60) -> None:
    from ui.cursor_overlay import COMPANION

    px, py = _scale_xy(x, y)
    COMPANION.draw_answer(text, px=px, py=py)


def draw_text_overlay(text: str, x: float = 500, y: float = 180) -> None:
    """Float click-through text over ANY window (e.g., upper-center above head in Camera)."""
    from ui.cursor_overlay import COMPANION

    px, py = _scale_xy(x, y)
    COMPANION.draw_answer(str(text or "").strip(), px=px, py=py)


def clear_overlay() -> None:
    from ui.cursor_overlay import COMPANION

    COMPANION.hide()


class KillSwitch:
    """GhostHands-style Esc-twice (<1.0s) kill switch on Windows."""

    def __init__(self, window_s: float = 1.0) -> None:
        self._window_s = window_s
        self._last_esc = 0.0
        self._was_down = False
        self.triggered = False

    def poll(self) -> bool:
        if self.triggered:
            return True
        if platform.system().lower() != "windows":
            return False
        try:
            down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
            now = time.monotonic()
            if down and not self._was_down:
                if (now - self._last_esc) <= self._window_s:
                    self.triggered = True
                self._last_esc = now
            self._was_down = down
        except Exception:
            pass
        return self.triggered


def draw_step_overlay(x: float, y: float, step_num: int = 1, label: str = "") -> None:
    from ui.cursor_overlay import COMPANION

    px, py = _scale_xy(x, y)
    COMPANION.draw_step(px, py, step_num=step_num, label=label)


def draw_ink_overlay(points: list[list[float]] | list[tuple[float, float]], color: str = "#FBBF24", width: int = 5) -> None:
    from ui.cursor_overlay import COMPANION

    scaled = [_scale_xy(float(pt[0]), float(pt[1])) for pt in (points or []) if len(pt) >= 2]
    if len(scaled) >= 2:
        COMPANION.draw_ink(scaled, color=color, width=width)


def clear_drawings() -> None:
    from ui.cursor_overlay import COMPANION

    COMPANION.hide()


def click_exact_element(name: str, button: str = "left", clicks: int = 1) -> tuple[int, int] | None:
    """Find a visible Windows UIA control by exact/substring name and click its exact center."""
    hit = _find_uia_target(name)
    if hit is None:
        return None
    from ui.cursor_overlay import COMPANION

    COMPANION.fly_to(hit[0], hit[1], label=f"Click {name}")
    _native_move_and_click(hit[0], hit[1], button=button, clicks=clicks)
    return hit
