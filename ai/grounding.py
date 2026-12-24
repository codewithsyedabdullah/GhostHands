"""GhostHands Deixis & Multi-Format Coordinate Grounder."""

from __future__ import annotations

import re
from typing import Any

from os_control.input_controller import _screen_size

_DEICTIC_RE = re.compile(r"\b(this|that|here|there|it)\b", re.I)


def has_deixis(text: str) -> bool:
    """Return True if the user's spoken/typed command uses a pointer reference ('this', 'here')."""
    return bool(_DEICTIC_RE.search(text or ""))


def current_cursor_norm() -> tuple[int, int]:
    """Return current OS mouse cursor position in 0..1000 normalized coordinates."""
    w, h = _screen_size()
    try:
        import ctypes
        from ctypes import wintypes

        pt = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            nx = int(round(max(0, min(w - 1, pt.x)) * 1000 / max(1, w - 1)))
            ny = int(round(max(0, min(h - 1, pt.y)) * 1000 / max(1, h - 1)))
            return nx, ny
    except Exception:
        pass
    return 500, 500


def normalize_point(x: float, y: float, frame_w: int = 0, frame_h: int = 0) -> tuple[int, int]:
    """Normalize 0..1, 0..1000, or pixel coordinates into 0..1000 space."""
    fx, fy = float(x), float(y)
    if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0 and (fx != 0.0 or fy != 0.0):
        return int(round(fx * 1000)), int(round(fy * 1000))
    if fx > 1000.0 or fy > 1000.0:
        w = frame_w or _screen_size()[0]
        h = frame_h or _screen_size()[1]
        return int(round(fx * 1000 / max(1, w))), int(round(fy * 1000 / max(1, h)))
    return int(round(max(0.0, min(1000.0, fx)))), int(round(max(0.0, min(1000.0, fy))))


def nearest_element_to_cursor(
    elements: list[dict[str, Any]],
    cursor_norm: tuple[int, int] | None = None,
    max_dist: int = 140,
) -> dict[str, Any] | None:
    """Find the UIA element closest to the user's cursor for deictic commands ('click this')."""
    if not elements:
        return None
    cx, cy = cursor_norm or current_cursor_norm()
    best: dict[str, Any] | None = None
    best_d2 = max_dist * max_dist
    for el in elements:
        ex, ey = int(el.get("nx", 500)), int(el.get("ny", 500))
        d2 = (ex - cx) ** 2 + (ey - cy) ** 2
        if d2 <= best_d2:
            best_d2 = d2
            best = el
    return best
