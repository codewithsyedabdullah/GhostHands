"""Fast screen capture and numbered UIA Element Table inspector (with Password-Field & Private-App protection)."""

from __future__ import annotations

import base64
import io
import re
import threading
from typing import Any

from os_control.input_controller import _screen_size

_PASSWORD_HINT_RE = re.compile(r"\b(password|passcode|pin|secret|token)\b", re.I)


def _is_password_control(name: str, ctrl: Any = None) -> bool:
    """Return True if a UIA control is a password/secret field (never read or drawn over)."""
    if ctrl is not None:
        try:
            info = getattr(ctrl, "element_info", None)
            if info is not None and bool(getattr(info, "is_password", False)):
                return True
            aid = str(getattr(info, "automation_id", "") or "")
            if aid and _PASSWORD_HINT_RE.search(aid):
                return True
        except Exception:
            pass
    return bool(name and _PASSWORD_HINT_RE.search(name))


def _apply_private_mask(img: Any, private_app: str) -> Any:
    """Black out everything outside windows matching `private_app` (GhostHands Private Mode)."""
    app_q = (private_app or "").strip().lower()
    if not app_q:
        return img
    try:
        import win32gui  # type: ignore
        from PIL import Image

        rects: list[tuple[int, int, int, int]] = []

        def _cb(hwnd: int, _: Any) -> None:
            if win32gui.IsWindowVisible(hwnd):
                title = (win32gui.GetWindowText(hwnd) or "").lower()
                if app_q in title:
                    rects.append(win32gui.GetWindowRect(hwnd))

        win32gui.EnumWindows(_cb, None)
        masked = Image.new("RGB", img.size, (0, 0, 0))
        sw, sh = _screen_size()
        sx = img.width / float(max(1, sw))
        sy = img.height / float(max(1, sh))
        for left, t, r, b in rects:
            box = (
                max(0, int(left * sx)),
                max(0, int(t * sy)),
                min(img.width, int(r * sx)),
                min(img.height, int(b * sy)),
            )
            if box[2] > box[0] and box[3] > box[1]:
                crop = img.crop(box)
                masked.paste(crop, (box[0], box[1]))
        return masked
    except Exception:
        return img


def capture_screen_base64(max_width: int = 1280, private_app: str = "") -> str | None:
    """Capture primary monitor and return a JPEG data URL, or None if headless."""
    img = None
    try:
        import mss  # type: ignore
        from PIL import Image

        with mss.mss() as sct:
            raw = sct.grab(sct.monitors[1])
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    except Exception:
        try:
            from PIL import ImageGrab

            img = ImageGrab.grab()
        except Exception:
            return None

    if img is None:
        return None

    if private_app:
        img = _apply_private_mask(img, private_app)

    if img.width > max_width:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, max(1, int(img.height * ratio))))

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _annotate_live_frame(img: Any, mon_left: int, mon_top: int, mon_w: int, mon_h: int, draw_ruler: bool = True, draw_cursor: bool = True) -> Any:
    """Draw ultra-subtle 0..1000 border ruler ticks & current cursor dot on the frame sent to Gemini Live."""
    try:
        from PIL import ImageDraw

        draw = ImageDraw.Draw(img, "RGBA")
        w, h = img.size
        if draw_ruler:
            tick_col = (0, 229, 255, 190)
            bg_col = (0, 0, 0, 145)
            for v in range(100, 1000, 100):
                px = int(round(v / 1000.0 * w))
                py = int(round(v / 1000.0 * h))
                # Top ruler tick
                draw.rectangle([px - 12, 0, px + 14, 12], fill=bg_col)
                draw.line([(px, 0), (px, 14)], fill=tick_col, width=1)
                draw.text((px - 10, 1), str(v), fill=tick_col)
                # Left ruler tick
                draw.rectangle([0, py - 6, 24, py + 7], fill=bg_col)
                draw.line([(0, py), (14, py)], fill=tick_col, width=1)
                draw.text((2, py - 5), str(v), fill=tick_col)
        if draw_cursor:
            try:
                import ctypes
                from ctypes import wintypes

                pt = wintypes.POINT()
                if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    cx = int(round((pt.x - mon_left) / float(max(1, mon_w)) * w))
                    cy = int(round((pt.y - mon_top) / float(max(1, mon_h)) * h))
                    if 0 <= cx < w and 0 <= cy < h:
                        draw.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], outline=(255, 64, 96, 235), width=2)
                        draw.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=(255, 255, 255, 255))
            except Exception:
                pass
    except Exception:
        pass
    return img


def capture_screen_jpeg_bytes(
    max_width: int = 1440,
    quality: int = 82,
    private_app: str = "",
    draw_ruler: bool = True,
    draw_cursor: bool = True,
) -> bytes | None:
    """Single-pass crisp JPEG capture with optional 0..1000 border ruler & cursor dot for Gemini Live."""
    from os_control.input_controller import _primary_monitor_rect

    mon_left, mon_top, mon_w, mon_h = _primary_monitor_rect()
    img = None
    try:
        import mss  # type: ignore
        from PIL import Image

        with mss.mss() as sct:
            mon = sct.monitors[1]
            mon_left, mon_top = int(mon["left"]), int(mon["top"])
            mon_w, mon_h = int(mon["width"]), int(mon["height"])
            raw = sct.grab(mon)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    except Exception:
        try:
            from PIL import ImageGrab

            img = ImageGrab.grab()
            mon_w, mon_h = img.size
        except Exception:
            return None

    if img is None:
        return None
    if private_app:
        img = _apply_private_mask(img, private_app)
    if img.width > max_width:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, max(1, int(img.height * ratio))))
    img = img.convert("RGB")
    if draw_ruler or draw_cursor:
        img = _annotate_live_frame(img, mon_left, mon_top, mon_w, mon_h, draw_ruler=draw_ruler, draw_cursor=draw_cursor)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


_INTERACTIVE_ROLES = frozenset({
    "Button", "TabItem", "ListItem", "MenuItem", "Hyperlink",
    "Edit", "ComboBox", "CheckBox", "RadioButton", "TreeItem", "SplitButton",
})


def list_ui_elements(timeout_s: float = 1.5, limit: int = 80, private_app: str = "") -> list[dict[str, Any]]:
    """Inspect real foreground window UIA controls inside a hard-timeout daemon thread.

    Skips GhostHands' own windows, skips password fields, prioritizes interactive roles,
    and normalizes coordinates relative to the primary monitor rect.
    """
    from os_control.input_controller import _primary_monitor_rect

    elements: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int]] = set()
    mon_left, mon_top, sw, sh = _primary_monitor_rect()
    app_q = (private_app or "").strip().lower()

    def _worker() -> None:
        try:
            from pywinauto import Desktop  # type: ignore

            desk = Desktop(backend="uia")
            win = None
            try:
                import win32gui  # type: ignore

                fg_hwnd = win32gui.GetForegroundWindow()
                try:
                    from os_control import verify as _verify

                    if fg_hwnd and _verify.is_own_window(fg_hwnd):
                        # GhostHands' orb/bar has focus: inspect the app the user actually means instead
                        tgt = _verify.get_target_window()
                        fg_hwnd = tgt["hwnd"] if tgt else 0
                except Exception:
                    pass
                if fg_hwnd:
                    fg_title = (win32gui.GetWindowText(fg_hwnd) or "")
                    if "ghosthands" not in fg_title.lower():
                        win = desk.window(handle=fg_hwnd)
            except Exception:
                pass
            if win is None:
                win = desk.top_window()
            wtitle = (win.window_text() or "").lower()
            if "ghosthands" in wtitle:
                return
            if app_q and app_q not in wtitle:
                return

            preferred: list[dict[str, Any]] = []
            others: list[dict[str, Any]] = []
            for ctrl in win.descendants():
                if len(preferred) >= limit:
                    break
                name = (ctrl.window_text() or "").strip()
                if not name or _is_password_control(name, ctrl):
                    continue
                rect = ctrl.rectangle()
                rw = rect.right - rect.left
                rh = rect.bottom - rect.top
                if rw <= 0 or rh <= 0:
                    continue
                cx = int((rect.left + rect.right) / 2)
                cy = int((rect.top + rect.bottom) / 2)
                rel_x = cx - mon_left
                rel_y = cy - mon_top
                if rel_x < 0 or rel_y < 0 or rel_x > sw or rel_y > sh:
                    continue
                nx = int(round(rel_x * 1000 / max(1, sw)))
                ny = int(round(rel_y * 1000 / max(1, sh)))
                dedup_key = (name[:48].lower(), nx // 8, ny // 8)
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                role = str(ctrl.element_info.control_type or "")
                entry = {
                    "name": name[:96], "role": role, "x": cx, "y": cy, "nx": nx, "ny": ny,
                    "l": int(rect.left), "t": int(rect.top), "r": int(rect.right), "b": int(rect.bottom),
                }
                if role in _INTERACTIVE_ROLES:
                    preferred.append(entry)
                elif len(others) < limit // 2:
                    others.append(entry)

            combined = (preferred + others)[:limit]
            for idx, entry in enumerate(combined, start=1):
                entry["id"] = idx
                elements.append(entry)
        except Exception:
            pass

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    thread.join(timeout=max(0.25, timeout_s))
    return elements


def frame_diff_ratio(b64_a: str | None, b64_b: str | None) -> float:
    """GhostHands change-gated frame diff (0.0 = identical, 1.0 = completely different)."""
    if not b64_a or not b64_b:
        return 1.0
    try:
        from PIL import Image, ImageChops

        def _decode(data_url: str):
            raw = data_url.split(",", 1)[1] if "," in data_url else data_url
            return Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB").resize((160, 90))

        im1 = _decode(b64_a)
        im2 = _decode(b64_b)
        diff = ImageChops.difference(im1, im2)
        pixels = list(diff.getdata())
        changed = sum(1 for r, g, b in pixels if (r + g + b) > 36)
        return changed / float(max(1, len(pixels)))
    except Exception:
        return 1.0
