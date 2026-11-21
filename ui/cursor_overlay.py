"""100% Python GhostHands-style On-Screen Companion Cursor & Drawing Overlay.

Full-screen transparent, click-through, non-activating overlay on Windows
(`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`)
using `SetWindowPos(..., SWP_NOACTIVATE)` so it NEVER steals focus or exits
fullscreen video players. Supports:
- Smooth DSA Cubic Bezier companion cursor + action pill
- Guide mode annotations: `draw_circle`, `draw_box`, `draw_arrow`, `draw_answer`
Gracefully no-ops in headless/non-GUI environments.
"""

from __future__ import annotations

import ctypes
import platform
import queue
import threading
import time
from typing import Any

from dsa.graph import cubic_bezier_points

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_WS_EX_NOACTIVATE = 0x08000000
_HWND_TOPMOST = -1
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040


class CompanionOverlay:
    """Thread-safe, click-through, non-activating GhostHands companion & drawing layer."""

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._started = False
        self._lock = threading.Lock()
        self._last_x = 400
        self._last_y = 300

    def _ensure_started(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
            t = threading.Thread(target=self._run_tk_loop, daemon=True)
            t.start()

    def _run_tk_loop(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            return

        try:
            root = tk.Tk()
        except Exception:
            return

        bg_key = "#010101"
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=bg_key)
        try:
            root.attributes("-transparentcolor", bg_key)
        except Exception:
            pass

        sw = root.winfo_screenwidth() or 1920
        sh = root.winfo_screenheight() or 1080
        root.geometry(f"{sw}x{sh}+0+0")
        root.update_idletasks()
        root.withdraw()

        is_win = platform.system().lower() == "windows"
        hwnd = 0
        if is_win:
            try:
                hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
                ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
                ctypes.windll.user32.SetWindowLongW(
                    hwnd,
                    _GWL_EXSTYLE,
                    ex_style | _WS_EX_LAYERED | _WS_EX_TRANSPARENT | _WS_EX_NOACTIVATE | _WS_EX_TOOLWINDOW,
                )
            except Exception:
                hwnd = 0

        canvas = tk.Canvas(root, width=sw, height=sh, bg=bg_key, highlightthickness=0)
        canvas.pack(fill="both", expand=True)

        pointer_items: list[int] = []
        annot_items: list[int] = []
        hide_after_id: list[str | None] = [None]

        def _show_noactivate() -> None:
            if is_win and hwnd:
                try:
                    ctypes.windll.user32.SetWindowPos(
                        hwnd,
                        _HWND_TOPMOST,
                        0,
                        0,
                        sw,
                        sh,
                        _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
                    )
                    return
                except Exception:
                    pass
            root.deiconify()

        def _clear_pointer() -> None:
            for item in pointer_items:
                canvas.delete(item)
            pointer_items.clear()

        def _clear_annots() -> None:
            for item in annot_items:
                canvas.delete(item)
            annot_items.clear()

        def _schedule_hide(ms: int = 2200) -> None:
            if hide_after_id[0]:
                root.after_cancel(hide_after_id[0])
            hide_after_id[0] = root.after(ms, _hide_all)

        def _hide_all() -> None:
            _clear_pointer()
            _clear_annots()
            root.withdraw()

        def _poll() -> None:
            try:
                while True:
                    cmd, payload = self._queue.get_nowait()
                    if cmd == "pointer":
                        px, py, label, pulse = payload
                        _show_noactivate()
                        _clear_pointer()
                        ring_col = "#34D399" if pulse else "#308CFF"
                        pointer_items.append(
                            canvas.create_oval(px - 14, py - 14, px + 14, py + 14, outline=ring_col, width=3)
                        )
                        pointer_items.append(
                            canvas.create_oval(px - 5, py - 5, px + 5, py + 5, fill="#66D7FF", outline="#FFFFFF", width=1)
                        )
                        if label:
                            txt = label[:34]
                            bw = max(90, len(txt) * 7 + 22)
                            lx = min(sw - bw - 10, max(10, px + 18))
                            ly = min(sh - 34, max(10, py - 14))
                            pointer_items.append(
                                canvas.create_rectangle(lx, ly, lx + bw, ly + 26, fill="#141923", outline=ring_col, width=1)
                            )
                            pointer_items.append(
                                canvas.create_text(
                                    lx + 10, ly + 13, anchor="w", text=txt, fill="#F1F5FF", font=("Segoe UI", 9, "bold")
                                )
                            )
                        _schedule_hide(2200)
                    elif cmd == "circle":
                        px, py, r, label = payload
                        _show_noactivate()
                        annot_items.append(
                            canvas.create_oval(px - r, py - r, px + r, py + r, outline="#F59E0B", width=3)
                        )
                        if label:
                            annot_items.append(
                                canvas.create_text(
                                    px, max(18, py - r - 12), text=label[:40], fill="#FDE68A", font=("Segoe UI", 10, "bold")
                                )
                            )
                        _schedule_hide(4500)
                    elif cmd == "box":
                        x1, y1, x2, y2, label = payload
                        _show_noactivate()
                        annot_items.append(
                            canvas.create_rectangle(x1, y1, x2, y2, outline="#38BDF8", width=3)
                        )
                        if label:
                            annot_items.append(
                                canvas.create_text(
                                    x1 + 4, max(14, y1 - 12), anchor="w", text=label[:40], fill="#BAE6FD", font=("Segoe UI", 10, "bold")
                                )
                            )
                        _schedule_hide(4500)
                    elif cmd == "arrow":
                        x1, y1, x2, y2, label = payload
                        _show_noactivate()
                        annot_items.append(
                            canvas.create_line(x1, y1, x2, y2, fill="#34D399", width=4, arrow="last", arrowshape=(14, 18, 6))
                        )
                        if label:
                            annot_items.append(
                                canvas.create_text(
                                    x1, max(16, y1 - 12), text=label[:40], fill="#A7F3D0", font=("Segoe UI", 10, "bold")
                                )
                            )
                        _schedule_hide(4500)
                    elif cmd == "answer":
                        text, px, py = payload
                        _show_noactivate()
                        lines = [text[i : i + 54] for i in range(0, min(len(text), 270), 54)] or [text]
                        bw, bh = 380, 26 + len(lines) * 20
                        ax = min(sw - bw - 16, max(16, px))
                        ay = min(sh - bh - 16, max(16, py))
                        annot_items.append(
                            canvas.create_rectangle(ax, ay, ax + bw, ay + bh, fill="#0F172A", outline="#308CFF", width=2)
                        )
                        annot_items.append(
                            canvas.create_text(
                                ax + 14,
                                ay + 14,
                                anchor="nw",
                                text="\n".join(lines),
                                fill="#F8FAFC",
                                font=("Segoe UI", 10),
                            )
                        )
                        _schedule_hide(5500)
                    elif cmd == "step":
                        px, py, num, label = payload
                        _show_noactivate()
                        annot_items.append(
                            canvas.create_oval(px - 14, py - 14, px + 14, py + 14, fill="#38BDF8", outline="#FFFFFF", width=2)
                        )
                        annot_items.append(
                            canvas.create_text(px, py, text=str(num), fill="#06101D", font=("Segoe UI", 10, "bold"))
                        )
                        if label:
                            annot_items.append(
                                canvas.create_text(
                                    px + 20, py, anchor="w", text=label[:40], fill="#F8FAFC", font=("Segoe UI", 10, "bold")
                                )
                            )
                        _schedule_hide(5500)
                    elif cmd == "ink":
                        pts, color, width = payload
                        if len(pts) >= 2:
                            _show_noactivate()
                            flat = [coord for pt in pts for coord in pt]
                            annot_items.append(
                                canvas.create_line(*flat, fill=color, width=width, smooth=True, capstyle="round")
                            )
                            _schedule_hide(5500)
                    elif cmd == "clear":
                        _hide_all()
            except queue.Empty:
                pass
            if is_win and annot_items:
                try:
                    if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
                        _hide_all()
                except Exception:
                    pass
            root.after(16, _poll)

        root.after(16, _poll)
        try:
            root.mainloop()
        except Exception:
            pass

    def fly_to(self, px: int, py: int, label: str = "") -> None:
        """Animate the companion cursor smoothly along a Bezier curve to (px, py)."""
        self._ensure_started()
        x0, y0 = self._last_x, self._last_y
        cx1 = x0 + (px - x0) * 0.35
        cy1 = y0 + (py - y0) * 0.1 - 30
        cx2 = x0 + (px - x0) * 0.75
        cy2 = y0 + (py - y0) * 0.9 + 20
        pts = cubic_bezier_points((x0, y0), (cx1, cy1), (cx2, cy2), (px, py), steps=10)
        for bx, by in pts:
            self._queue.put(("pointer", (bx, by, label, False)))
            time.sleep(0.012)
        self._last_x, self._last_y = px, py
        self._queue.put(("pointer", (px, py, label, True)))

    def draw_circle(self, px: int, py: int, r: int = 34, label: str = "") -> None:
        self._ensure_started()
        self._queue.put(("circle", (px, py, max(12, r), label)))

    def draw_box(self, x1: int, y1: int, x2: int, y2: int, label: str = "") -> None:
        self._ensure_started()
        self._queue.put(("box", (x1, y1, x2, y2, label)))

    def draw_arrow(self, x1: int, y1: int, x2: int, y2: int, label: str = "") -> None:
        self._ensure_started()
        self._queue.put(("arrow", (x1, y1, x2, y2, label)))

    def draw_answer(self, text: str, px: int = 80, py: int = 80) -> None:
        self._ensure_started()
        self._queue.put(("answer", (text, px, py)))

    def draw_step(self, px: int, py: int, step_num: int = 1, label: str = "") -> None:
        self._ensure_started()
        self._queue.put(("step", (px, py, step_num, label)))

    def draw_ink(self, pts: list[tuple[int, int]], color: str = "#FBBF24", width: int = 5) -> None:
        self._ensure_started()
        self._queue.put(("ink", (pts, color, max(2, width))))

    def hide(self) -> None:
        self._queue.put(("clear", None))


COMPANION = CompanionOverlay()
