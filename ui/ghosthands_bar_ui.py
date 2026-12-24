"""100% Pure-Python GhostHands UI (PySide6-Essentials) with GhostHands integration.

Fixes & Features:
- High-DPI safe scaling (PassThrough rounding + resizable scroll-wrapped Settings tabs).
- Non-modal Settings window: never blocks the bar and clicking Continue/Close NEVER quits the app.
- Always-on voice listening auto-started on launch (respects settings.always_listen).
- Dedicated vector Mic toggle button + live level-reactive waveform + clear transcription feedback.
- Full GhostHands pill bar (Dark / Light / Compact), reply & simulation strips,
  3-tab Settings dialog (Connection / Permissions / Preferences + Session activity 50 entries),
  Gemini Live toggle, and right-click switch between the full bar and a compact orb.
  The orb uses this same window, settings, orchestrator, voice listener and Live session;
  there is never a second UI or a second voice pipeline.
"""

from __future__ import annotations

import math
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ai.gemini_live import GeminiLiveSession, resolve_api_key
from ai.orchestrator import AgentOrchestrator
from ai.voice import (
    ContinuousVoiceListener,
    check_microphone,
    clean_transcript,
    strip_wake_word,
    transcribe_wav,
)
from base.activity import ActivityEntry, ActivityLog, StepRecord
from base.providers_catalog import (
    DEFAULT_MODELS,
    LIVE_MODELS,
    PROVIDER_BASE_URLS,
    PROVIDER_NAMES,
    REPLY_VOICES,
    REVIEW_MODES,
)
from os_control.screen_capture import capture_screen_base64
from settings_store import UserSettings, load_settings, save_settings
from ui.ghosthands_palette import GhostHandsPalette, get_ghosthands_palette


def _short_err(exc: Exception | str) -> str:
    msg = str(exc).strip() or "Error"
    low = msg.lower()
    if any(tok in low for tok in ("api_key_invalid", "api key not valid", "invalid api key")):
        return "Invalid API key — open Settings and paste a valid key."
    if any(tok in low for tok in ("1011", "internal error")):
        return "Gemini Live server error 1011 — reconnecting automatically."
    if "429" in low or "rate limit" in low or "quota" in low:
        return "Rate limit reached — backing off and retrying automatically."
    if "1006" in low or "connectionreset" in low or "timed out" in low:
        return "Connection interrupted — reconnecting automatically."
    if any(tok in low for tok in ("permission denied", "device unavailable", "invalid device")):
        return "Microphone unavailable — check Windows mic permissions."
    return msg if len(msg) <= 110 else msg[:107] + "…"


class _CommandLineEdit(QLineEdit):
    """Command input with Up/Down recall of previously submitted prompts."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.history: list[str] = []
        self._cursor = -1
        self._draft = ""

    def remember(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        if not self.history or self.history[0] != clean:
            self.history.insert(0, clean)
            del self.history[50:]
        self._cursor = -1
        self._draft = ""

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.history:
            if self._cursor < 0:
                self._draft = self.text()
            if key == Qt.Key.Key_Up:
                self._cursor = min(len(self.history) - 1, self._cursor + 1)
            else:
                self._cursor -= 1
            self.setText(self.history[self._cursor] if self._cursor >= 0 else self._draft)
            self.setCursorPosition(len(self.text()))
            event.accept()
            return
        super().keyPressEvent(event)


_VOICE_THRESHOLDS = {"low": 800.0, "balanced": 420.0, "high": 220.0}


def _find_logo_path() -> Path | None:
    root = Path(__file__).resolve().parent.parent
    for name in ("logo_256.png", "logo.png", "logo.ico"):
        cand = root / "assets" / name
        if cand.exists():
            return cand
    return None


class GhostHandsLogoWidget(QWidget):
    """Renders the user's real GhostHands logo (assets/logo_256.png / logo.png)."""

    def __init__(self, size: int = 38, cut_color: str = "#0B0F19", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._cut_color = cut_color
        self._pixmap: QPixmap | None = None
        lp = _find_logo_path()
        if lp is not None:
            pm = QPixmap(str(lp))
            if not pm.isNull():
                # Cache the scaled pixmap once so every repaint is a cheap blit.
                dpr = self.devicePixelRatioF() or 1.0
                self._pixmap = pm.scaled(
                    int(size * dpr),
                    int(size * dpr),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._pixmap.setDevicePixelRatio(dpr)
        self.setFixedSize(size, size)

    def set_cut_color(self, hex_color: str) -> None:
        self._cut_color = hex_color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = float(self._size)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, s, s), s * 0.24, s * 0.24)
        p.setClipPath(clip)
        if self._pixmap is not None:
            p.drawPixmap(QRectF(0, 0, s, s).toRect(), self._pixmap)
        else:
            grad = QLinearGradient(0, 0, s, s)
            grad.setColorAt(0.0, QColor("#6366F1"))
            grad.setColorAt(1.0, QColor("#22D3EE"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRect(QRectF(0, 0, s, s))


class _OrbModeButton(QPushButton):
    """Compact circular control used by the bar window's orb presentation."""

    double_clicked = Signal()

    def __init__(self, palette: GhostHandsPalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette = palette
        self._level = 0.0
        self.setFixedSize(76, 76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Drag to move · Click to open the bar · Double-click for Settings")
        self._drag_origin: QPoint | None = None
        self._window_origin: QPoint | None = None
        self._dragged = False
        self._hovered = False
        self._phase = 0.0
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(220)
        self._click_timer.timeout.connect(self.clicked.emit)
        self._anim = QTimer(self)
        self._anim.setInterval(50)
        self._anim.timeout.connect(self._tick)
        self._pixmap: QPixmap | None = None
        lp = _find_logo_path()
        if lp is not None:
            pm = QPixmap(str(lp))
            if not pm.isNull():
                self._pixmap = pm

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))
        self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.12) % (2.0 * math.pi)
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        if not self._anim.isActive():
            self._anim.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._anim.stop()
        super().hideEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self._drag_origin = event.globalPosition().toPoint()
        self._window_origin = self.window().frameGeometry().topLeft()
        self._dragged = False
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is None or self._window_origin is None:
            return
        if not event.buttons() & Qt.MouseButton.LeftButton:
            return
        delta = event.globalPosition().toPoint() - self._drag_origin
        if not self._dragged and abs(delta.x()) + abs(delta.y()) < 5:
            return
        self._dragged = True
        self.window().move(self._window_origin + delta)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        if not self._dragged:
            self._click_timer.start()
        self._drag_origin = None
        self._window_origin = None
        self._dragged = False
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self._click_timer.stop()
        self.double_clicked.emit()
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(0, 0, 76, 76)
        breathe = 0.5 + 0.5 * math.sin(self._phase)
        glow = QColor(self.palette.accent)
        glow.setAlpha(int(35 + 55 * max(self._level, breathe * 0.25)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        glow_pad = 1.0 + self._level * 7.0 + breathe * 1.5
        p.drawEllipse(box.adjusted(glow_pad, glow_pad, -glow_pad, -glow_pad))
        grad = QLinearGradient(0, 0, 76, 76)
        grad.setColorAt(0.0, QColor(self.palette.accent_end))
        grad.setColorAt(1.0, QColor(self.palette.accent))
        halo = 1.0 + self._level * 5.0 + (1.0 if self._hovered else 0.0)
        p.setBrush(grad)
        p.drawEllipse(box.adjusted(halo, halo, -halo, -halo))
        if self._pixmap is not None:
            inner = box.adjusted(11, 11, -11, -11)
            clip = QPainterPath()
            clip.addEllipse(inner)
            p.setClipPath(clip)
            p.drawPixmap(inner.toRect(), self._pixmap)


class _VectorIconButton(QPushButton):
    """Clean custom-painted vector icon button (sliders, chevron, close)."""

    def __init__(self, kind: str, palette: GhostHandsPalette, size: int = 30, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.palette = palette
        self._hovered = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if self._hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.palette.accent_soft))
            p.drawEllipse(QRectF(1, 1, w - 2, h - 2))

        col = QColor(self.palette.text if self._hovered else self.palette.text_muted)
        p.setPen(QPen(col, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        cx, cy = w / 2.0, h / 2.0

        if self.kind == "sliders":
            p.drawLine(int(cx - 7), int(cy - 3.5), int(cx + 7), int(cy - 3.5))
            p.drawLine(int(cx - 7), int(cy + 3.5), int(cx + 7), int(cy + 3.5))
            p.setBrush(QColor(self.palette.bg))
            p.drawEllipse(QRectF(cx - 4.5, cy - 6.0, 5.0, 5.0))
            p.drawEllipse(QRectF(cx + 0.5, cy + 1.0, 5.0, 5.0))
        elif self.kind == "chevron_up":
            p.drawLine(int(cx - 4.5), int(cy + 2), int(cx), int(cy - 2.5))
            p.drawLine(int(cx), int(cy - 2.5), int(cx + 4.5), int(cy + 2))
        elif self.kind == "chevron_down":
            p.drawLine(int(cx - 4.5), int(cy - 2), int(cx), int(cy + 2.5))
            p.drawLine(int(cx), int(cy + 2.5), int(cx + 4.5), int(cy - 2))
        elif self.kind == "close":
            p.drawLine(int(cx - 4), int(cy - 4), int(cx + 4), int(cy + 4))
            p.drawLine(int(cx + 4), int(cy - 4), int(cx - 4), int(cy + 4))


class _MicToggleButton(QPushButton):
    """Dedicated always-on voice Mic toggle button with live audio-level halo."""

    def __init__(self, palette: GhostHandsPalette, size: int = 36, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette = palette
        self._listening = False
        self._level = 0.0
        self._phase = 0.0
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.setInterval(50)

    def set_listening(self, on: bool) -> None:
        self._listening = on
        if on:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._level = 0.0
        self.update()

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))
        self.update()

    def _tick(self) -> None:
        if self._listening:
            self._phase = (self._phase + 0.22) % (2.0 * math.pi)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0

        if self._listening:
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            halo = QColor(self.palette.accent)
            halo.setAlpha(int(45 + 65 * max(pulse * 0.5, self._level)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            r = min(w, h) / 2.0
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

            inner = QLinearGradient(4, 4, w - 4, h - 4)
            inner.setColorAt(0.0, QColor(self.palette.accent))
            inner.setColorAt(1.0, QColor(self.palette.accent_end))
            p.setBrush(inner)
            ir = r - 4.0
            p.drawEllipse(QRectF(cx - ir, cy - ir, ir * 2, ir * 2))
            fg = QColor("#FFFFFF")
        else:
            p.setPen(QPen(QColor(self.palette.border), 1.2))
            p.setBrush(QColor(self.palette.surface))
            p.drawEllipse(QRectF(3, 3, w - 6, h - 6))
            fg = QColor(self.palette.text_muted)

        p.setPen(QPen(fg, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Mic capsule
        p.drawRoundedRect(QRectF(cx - 3.2, cy - 7.5, 6.4, 9.8), 3.2, 3.2)
        # Mic arc + stand
        p.drawArc(QRectF(cx - 5.8, cy - 3.0, 11.6, 8.8), 0, -180 * 16)
        p.drawLine(int(cx), int(cy + 5.8), int(cx), int(cy + 8.5))
        p.drawLine(int(cx - 3.2), int(cy + 8.5), int(cx + 3.2), int(cy + 8.5))


class _GhostHandsSendButton(QPushButton):
    """Circular coral-vermilion Send / Active waveform button."""

    def __init__(self, palette: GhostHandsPalette, size: int = 36, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette = palette
        self._busy = False
        self._phase = 0.0
        self._hovered = False
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.setInterval(50)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def set_busy(self, on: bool) -> None:
        self._busy = on
        if on:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        if self._busy:
            self._phase = (self._phase + 0.35) % (2.0 * math.pi)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        inset = 3.0 if self._pressed else (1.0 if self._hovered else 2.0)
        if self._hovered:
            halo = QColor(self.palette.accent)
            halo.setAlpha(70)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QRectF(0, 0, w, h))
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor(self.palette.accent))
        grad.setColorAt(1.0, QColor(self.palette.accent_end))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(QRectF(inset, inset, w - inset * 2, h - inset * 2))

        p.setPen(QPen(QColor("#FFFFFF"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        cx, cy = w / 2.0, h / 2.0
        if self._busy:
            for i in range(-2, 3):
                dx = i * 4.0
                amp = 2.5 + 3.8 * abs(math.sin(self._phase + i * 0.8))
                p.drawLine(int(cx + dx), int(cy - amp), int(cx + dx), int(cy + amp))
        else:
            p.drawLine(int(cx), int(cy + 5.5), int(cx), int(cy - 5.5))
            p.drawLine(int(cx - 4.5), int(cy - 1.0), int(cx), int(cy - 5.5))
            p.drawLine(int(cx + 4.5), int(cy - 1.0), int(cx), int(cy - 5.5))


class _StopButton(QPushButton):
    """High-contrast circular Stop button (shown while busy or in Gemini Live)."""

    def __init__(self, palette: GhostHandsPalette, size: int = 34, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette = palette
        self._hovered = False
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        inset = 3.5 if self._pressed else (1.0 if self._hovered else 2.0)
        if self._hovered:
            halo = QColor(self.palette.stop_bg)
            halo.setAlpha(75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QRectF(0, 0, w, h))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.palette.stop_bg))
        p.drawEllipse(QRectF(inset, inset, w - inset * 2, h - inset * 2))
        p.setBrush(QColor(self.palette.stop_fg))
        sq = w * 0.28
        p.drawRoundedRect(QRectF((w - sq) / 2, (h - sq) / 2, sq, sq), 2.5, 2.5)


class _UISignals(QObject):
    reply = Signal(str)
    status = Signal(str, bool)  # text, is_active
    level = Signal(float)
    mic_state = Signal(bool)
    activity_updated = Signal()
    overlay_visible = Signal(bool, object)
    live_state = Signal(str, str)


class GhostHandsSettingsWindow(QWidget):
    """Non-modal, resizable, high-DPI-safe 3-tab Settings & Activity window."""

    saved = Signal(str)  # emits chosen theme name ("dark" | "light")
    quit_requested = Signal()
    activity_updated = Signal()
    perm_checked = Signal(object, bool, str)

    def __init__(
        self,
        settings: UserSettings,
        activity: ActivityLog,
        palette: GhostHandsPalette,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.activity = activity
        self.palette = palette
        self.setWindowTitle("GhostHands · Settings")
        lp = _find_logo_path()
        if lp is not None:
            self.setWindowIcon(QIcon(str(lp)))
        self.setMinimumSize(500, 440)
        self.resize(580, 560)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.perm_checked.connect(self._apply_perm_result)
        self._activity_refresh_timer = QTimer(self)
        self._activity_refresh_timer.setSingleShot(True)
        self._activity_refresh_timer.setInterval(180)
        self._activity_refresh_timer.timeout.connect(self._refresh_activity_now)
        self._apply_qss()
        self._build()

    def _apply_qss(self) -> None:
        pal = self.palette
        self.setStyleSheet(f"""
            QWidget#settingsRoot {{ background: {pal.bg}; color: {pal.text}; font-family: 'Segoe UI', sans-serif; }}
            QLabel {{ color: {pal.text}; font-size: 12.5px; background: transparent; }}
            QLabel[muted="true"] {{ color: {pal.text_muted}; font-size: 11px; }}
            QLabel[accent="true"] {{ color: {pal.accent_text}; font-size: 12px; font-weight: 600; }}
            QLineEdit, QComboBox {{
                background: {pal.surface};
                color: {pal.text};
                border: 1px solid {pal.border};
                border-radius: 10px;
                padding: 7px 11px;
                font-size: 12.5px;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox QAbstractItemView {{
                background: {pal.surface};
                color: {pal.text};
                border: 1px solid {pal.border};
                border-radius: 8px;
                selection-background-color: {pal.accent};
                selection-color: #FFFFFF;
                padding: 4px;
                outline: none;
            }}
            QCheckBox {{ color: {pal.text}; font-size: 12.5px; spacing: 8px; background: transparent; }}
            QPushButton#tabBtn {{
                background: transparent;
                color: {pal.text_muted};
                border: none;
                border-radius: 9px;
                padding: 8px 12px;
                font-size: 12.5px;
                font-weight: 600;
            }}
            QPushButton#tabBtn:checked {{
                background: {pal.tab_active};
                color: {pal.accent_text};
            }}
            QPushButton#ghostBtn {{
                background: transparent;
                color: {pal.text};
                border: 1px solid {pal.border};
                border-radius: 9px;
                padding: 6px 12px;
                font-size: 12px;
            }}
            QPushButton#primaryBtn {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {pal.accent}, stop:1 {pal.accent_end});
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                padding: 9px 22px;
                font-size: 13px;
                font-weight: 700;
            }}
            QFrame#card {{
                background: {pal.surface};
                border: 1px solid {pal.border};
                border-radius: 12px;
            }}
            QFrame#tabTrack {{
                background: {pal.tab_track};
                border-radius: 11px;
            }}
            QScrollArea {{ border: none; background: transparent; }}
            QWidget#scrollBody {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {pal.border}; border-radius: 4px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QPushButton#tabBtn:hover {{ color: {pal.text}; }}
            QPushButton#ghostBtn:hover {{ border: 1px solid {pal.accent}; }}
            QPushButton#primaryBtn:hover {{ border: 1px solid {pal.accent_end}; }}
        """)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        inner.setObjectName("scrollBody")
        sa = QScrollArea()
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sa.setWidgetResizable(True)
        sa.setWidget(inner)
        return sa

    def _build(self) -> None:
        self.setObjectName("settingsRoot")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(GhostHandsLogoWidget(36, self.palette.bg))
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel("GhostHands Settings")
        t.setStyleSheet("font-size: 17px; font-weight: 800;")
        sub = QLabel("Configure your connection, voice, and desktop access. You can keep using the bar while this is open.")
        sub.setProperty("muted", True)
        sub.setWordWrap(True)
        col.addWidget(t)
        col.addWidget(sub)
        hdr.addLayout(col, 1)
        quit_btn = QPushButton("Quit App")
        quit_btn.setObjectName("ghostBtn")
        quit_btn.clicked.connect(self.quit_requested.emit)
        hdr.addWidget(quit_btn)
        root.addLayout(hdr)

        # Segmented tabs
        track = QFrame()
        track.setObjectName("tabTrack")
        t_lay = QHBoxLayout(track)
        t_lay.setContentsMargins(4, 4, 4, 4)
        t_lay.setSpacing(4)
        self._tab_btns: list[QPushButton] = []
        for idx, label in enumerate(("Connection", "Permissions", "Preferences")):
            b = QPushButton(label)
            b.setObjectName("tabBtn")
            b.setCheckable(True)
            b.setChecked(idx == 0)
            b.clicked.connect(lambda _c=False, i=idx: self._switch_tab(i))
            t_lay.addWidget(b, 1)
            self._tab_btns.append(b)
        root.addWidget(track)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._wrap_scroll(self._build_connection_tab()))
        self.stack.addWidget(self._wrap_scroll(self._build_permissions_tab()))
        self.stack.addWidget(self._wrap_scroll(self._build_preferences_tab()))
        root.addWidget(self.stack, 1)

        # Footer — clicking Done/Close ONLY hides settings, NEVER quits app!
        foot = QHBoxLayout()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("ghostBtn")
        close_btn.clicked.connect(self.hide)
        save_btn = QPushButton("Save && Apply")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save_and_apply)
        foot.addWidget(close_btn)
        foot.addStretch(1)
        foot.addWidget(save_btn)
        root.addLayout(foot)

    def _switch_tab(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self._tab_btns):
            b.setChecked(i == idx)
        if idx == 2:
            self._activity_refresh_timer.stop()
            self._refresh_activity_now()

    def _build_connection_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 6, 6, 6)
        lay.setSpacing(10)

        lbl_p = QLabel("Provider")
        lbl_p.setStyleSheet("font-weight: 700;")
        lay.addWidget(lbl_p)
        self.provider_cb = QComboBox()
        for pid, pname in PROVIDER_NAMES.items():
            self.provider_cb.addItem(pname, pid)
        p_idx = self.provider_cb.findData(getattr(self.settings, "provider", "gemini") or "gemini")
        if p_idx >= 0:
            self.provider_cb.setCurrentIndex(p_idx)
        self.provider_cb.currentIndexChanged.connect(self._on_provider_changed)
        lay.addWidget(self.provider_cb)

        lbl_k = QLabel("API key")
        lbl_k.setStyleSheet("font-weight: 700;")
        lay.addWidget(lbl_k)
        k_row = QHBoxLayout()
        self.key_ed = QLineEdit(getattr(self.settings, "api_key", ""))
        self.key_ed.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_ed.setPlaceholderText("Paste your API key (saved locally)")
        eye = QPushButton("Show")
        eye.setObjectName("ghostBtn")
        eye.setCheckable(True)
        eye.toggled.connect(
            lambda on: (
                self.key_ed.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password),
                eye.setText("Hide" if on else "Show"),
            )
        )
        k_row.addWidget(self.key_ed, 1)
        k_row.addWidget(eye)
        lay.addLayout(k_row)
        self.key_status_lbl = QLabel("")
        self.key_status_lbl.setProperty("muted", True)
        self.key_ed.textChanged.connect(self._update_key_status)
        self._update_key_status()
        lay.addWidget(self.key_status_lbl)

        lbl_m = QLabel("Model")
        lbl_m.setStyleSheet("font-weight: 700;")
        lay.addWidget(lbl_m)
        self.model_cb = QComboBox()
        self.model_cb.setEditable(True)
        lay.addWidget(self.model_cb)

        card = QFrame()
        card.setObjectName("card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(14, 12, 14, 12)
        c_lay.setSpacing(8)
        self.always_listen_chk = QCheckBox("Always listen for voice automatically")
        self.always_listen_chk.setChecked(bool(getattr(self.settings, "always_listen", True)))
        c_lay.addWidget(self.always_listen_chk)

        self.speak_chk = QCheckBox("Speak replies (Gemini Live / TTS)")
        self.speak_chk.setChecked(bool(getattr(self.settings, "speak_replies", False)))
        c_lay.addWidget(self.speak_chk)

        v_row = QHBoxLayout()
        v_row.addWidget(QLabel("Gemini Live voice"))
        self.voice_cb = QComboBox()
        for v in REPLY_VOICES["gemini"]:
            self.voice_cb.addItem(v or "Puck (default)", v or "Puck")
        saved_v = getattr(self.settings, "reply_voice", "Puck") or "Puck"
        vi = self.voice_cb.findData(saved_v)
        if vi >= 0:
            self.voice_cb.setCurrentIndex(vi)
        v_row.addWidget(self.voice_cb, 1)
        c_lay.addLayout(v_row)
        self.live_vision_chk = QCheckBox("Include live screen vision in Gemini Live")
        self.live_vision_chk.setChecked(bool(getattr(self.settings, "live_vision", True)))
        c_lay.addWidget(self.live_vision_chk)
        lay.addWidget(card)

        w_row = QHBoxLayout()
        w_row.addWidget(QLabel("Local Whisper model"))
        self.whisper_cb = QComboBox()
        for wm in ("tiny", "base", "small", "medium", "whisper-1"):
            self.whisper_cb.addItem(wm, wm)
        wi = self.whisper_cb.findData(getattr(self.settings, "whisper_model", "base") or "base")
        if wi >= 0:
            self.whisper_cb.setCurrentIndex(wi)
        w_row.addWidget(self.whisper_cb, 1)
        lay.addLayout(w_row)

        sens_row = QHBoxLayout()
        sens_row.addWidget(QLabel("Mic sensitivity"))
        self.sensitivity_cb = QComboBox()
        for label, key in (
            ("Low · noisy room", "low"),
            ("Balanced · recommended", "balanced"),
            ("High · quiet room", "high"),
        ):
            self.sensitivity_cb.addItem(label, key)
        si = self.sensitivity_cb.findData(getattr(self.settings, "voice_sensitivity", "balanced") or "balanced")
        if si >= 0:
            self.sensitivity_cb.setCurrentIndex(si)
        sens_row.addWidget(self.sensitivity_cb, 1)
        lay.addLayout(sens_row)

        wake_card = QFrame()
        wake_card.setObjectName("card")
        wc_lay = QVBoxLayout(wake_card)
        wc_lay.setContentsMargins(14, 10, 14, 10)
        wc_lay.setSpacing(6)
        self.wake_chk = QCheckBox('Require wake word (recommended · ignore TV / background speech)')
        self.wake_chk.setChecked(bool(getattr(self.settings, "require_wake_word", False)))
        wc_lay.addWidget(self.wake_chk)
        wake_row = QHBoxLayout()
        wake_row.addWidget(QLabel("Wake phrase"))
        self.wake_ed = QLineEdit(getattr(self.settings, "wake_word", "hey ghosthands") or "hey ghosthands")
        self.wake_ed.setPlaceholderText("hey ghosthands")
        wake_row.addWidget(self.wake_ed, 1)
        wc_lay.addLayout(wake_row)
        lay.addWidget(wake_card)

        test_btn = QPushButton("Check configuration")
        test_btn.setObjectName("ghostBtn")
        test_btn.clicked.connect(self._check_connection_config)
        lay.addWidget(test_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.config_status_lbl = QLabel("")
        self.config_status_lbl.setProperty("muted", True)
        self.config_status_lbl.setWordWrap(True)
        lay.addWidget(self.config_status_lbl)

        lay.addStretch(1)
        self._on_provider_changed()
        return w

    def _update_key_status(self, *_args) -> None:
        key = self.key_ed.text().strip()
        if not key:
            self.key_status_lbl.setText("No key saved — locally hosted providers can work without one.")
        else:
            masked = key[:4] + "…" + key[-4:] if len(key) > 10 else "••••"
            self.key_status_lbl.setText(f"Key saved locally ({masked}) · hidden from git")

    def _check_connection_config(self) -> None:
        pid = str(self.provider_cb.currentData() or "gemini")
        key = self.key_ed.text().strip()
        model = self.model_cb.currentText().strip()
        local = pid in {"ollama", "studio", "minicpm"}
        problems: list[str] = []
        if not local and not key:
            problems.append("add an API key for this provider")
        if key and len(key) < 12:
            problems.append("API key looks too short")
        if not model:
            problems.append("choose or type a model")
        from base.providers_catalog import is_live_only_model

        if problems:
            self.config_status_lbl.setText("⚠ " + "; ".join(problems) + ".")
            self.config_status_lbl.setStyleSheet(f"color: {self.palette.warn}; font-size: 11px;")
            return
        hint = (
            "✓ Ready. This is a Live model — click 'Live' on the bar for real-time voice + vision."
            if is_live_only_model(model)
            else "✓ Configuration looks good. Click Save & Apply."
        )
        self.config_status_lbl.setText(hint)
        self.config_status_lbl.setStyleSheet(f"color: {self.palette.ok}; font-size: 11px;")

    def _on_provider_changed(self) -> None:
        pid = str(self.provider_cb.currentData() or "gemini")
        self.model_cb.clear()
        for m in LIVE_MODELS.get(pid, ()):
            self.model_cb.addItem(m)
        default_m = DEFAULT_MODELS.get(pid, "")
        if default_m and self.model_cb.findText(default_m) < 0:
            self.model_cb.addItem(default_m)
        saved_m = getattr(self.settings, "model", "") or default_m
        self.model_cb.setCurrentText(saved_m if getattr(self.settings, "provider", "") == pid else default_m)

    def _build_permissions_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 6, 6, 6)
        lay.setSpacing(10)

        intro = QLabel("Check access on this computer. Screen and microphone tests stay local.")
        intro.setProperty("muted", True)
        intro.setWordWrap(True)
        lay.addWidget(intro)

        self.perm_desktop_lbl = QLabel("✓ Ready")
        self.perm_screen_lbl = QLabel("Not checked")
        self.perm_mic_lbl = QLabel("Not checked")

        for title, desc, status_lbl, cb in (
            ("Desktop control", "Standard apps only. Windows protects elevated windows.", self.perm_desktop_lbl, None),
            ("Screen capture", "Read your screen to locate controls.", self.perm_screen_lbl, self._test_screen),
            ("Microphone", "Allow always-on voice commands.", self.perm_mic_lbl, self._test_mic),
        ):
            card = QFrame()
            card.setObjectName("card")
            r = QHBoxLayout(card)
            r.setContentsMargins(14, 10, 14, 10)
            col = QVBoxLayout()
            tl = QLabel(title)
            tl.setStyleSheet("font-weight: 700;")
            dl = QLabel(desc)
            dl.setProperty("muted", True)
            dl.setWordWrap(True)
            col.addWidget(tl)
            col.addWidget(dl)
            r.addLayout(col, 1)
            r.addWidget(status_lbl)
            if cb:
                btn = QPushButton("Test")
                btn.setObjectName("ghostBtn")
                btn.clicked.connect(cb)
                r.addWidget(btn)
            lay.addWidget(card)

        check_all = QPushButton("Check all permissions")
        check_all.setObjectName("ghostBtn")
        check_all.clicked.connect(lambda: (self._test_screen(), self._test_mic()))
        lay.addWidget(check_all)
        lay.addStretch(1)
        return w

    def _apply_perm_result(self, lbl: QLabel, ok: bool, msg: str = "") -> None:
        lbl.setText("✓ Ready" if ok else ("Check mic" if "mic" in msg.lower() else "Unavailable"))
        lbl.setToolTip(msg)
        lbl.setStyleSheet(f"color: {self.palette.ok if ok else self.palette.warn}; font-weight: 600;")

    def _test_screen(self) -> None:
        self.perm_screen_lbl.setText("Checking…")

        def _worker() -> None:
            try:
                ok = capture_screen_base64() is not None
                msg = "Screen capture works." if ok else "Screen capture unavailable."
            except Exception as exc:
                ok, msg = False, _short_err(exc)
            self.perm_checked.emit(self.perm_screen_lbl, ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _test_mic(self) -> None:
        self.perm_mic_lbl.setText("Checking…")

        def _worker() -> None:
            try:
                ok, msg = check_microphone()
            except Exception as exc:
                ok, msg = False, _short_err(exc)
            self.perm_checked.emit(self.perm_mic_lbl, ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _build_preferences_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 6, 6, 6)
        lay.setSpacing(10)

        sim_card = QFrame()
        sim_card.setObjectName("card")
        s_lay = QVBoxLayout(sim_card)
        s_lay.setContentsMargins(14, 12, 14, 12)
        s_lay.setSpacing(8)
        self.sim_chk = QCheckBox("Simulate actions (preview only without executing)")
        self.sim_chk.setChecked(bool(self.activity.simulation))
        self.sim_chk.toggled.connect(lambda on: setattr(self.activity, "simulation", bool(on)))
        s_lay.addWidget(self.sim_chk)

        self.act_header = QLabel("Session activity · 0")
        self.act_header.setProperty("accent", True)
        s_lay.addWidget(self.act_header)

        self.act_body = QWidget()
        self.act_body_lay = QVBoxLayout(self.act_body)
        self.act_body_lay.setContentsMargins(2, 2, 2, 2)
        self.act_body_lay.setSpacing(5)
        s_lay.addWidget(self.act_body)

        clear_btn = QPushButton("Clear activity")
        clear_btn.setObjectName("ghostBtn")
        clear_btn.clicked.connect(lambda: (self.activity.clear(), self._refresh_activity_ui()))
        s_lay.addWidget(clear_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(sim_card)

        rm_row = QHBoxLayout()
        rm_row.addWidget(QLabel("Action review mode"))
        self.review_cb = QComboBox()
        for m in REVIEW_MODES:
            self.review_cb.addItem(m.title(), m)
        saved_mode = getattr(self.settings, "mode", "drive") or "drive"
        mi = self.review_cb.findData(saved_mode)
        if mi >= 0:
            self.review_cb.setCurrentIndex(mi)
        rm_row.addWidget(self.review_cb, 1)
        lay.addLayout(rm_row)

        th_row = QHBoxLayout()
        th_row.addWidget(QLabel("Appearance"))
        self.theme_cb = QComboBox()
        self.theme_cb.addItem("Dark · Obsidian", "dark")
        self.theme_cb.addItem("Light · Warm Cream", "light")
        ti = self.theme_cb.findData(self.palette.name)
        if ti >= 0:
            self.theme_cb.setCurrentIndex(ti)
        th_row.addWidget(self.theme_cb, 1)
        lay.addLayout(th_row)

        lay.addStretch(1)
        return w

    def _refresh_activity_ui(self) -> None:
        """Coalesce bursts of activity updates into one smooth UI refresh."""
        if not self._activity_refresh_timer.isActive():
            self._activity_refresh_timer.start()

    def _refresh_activity_now(self) -> None:
        entries = self.activity.entries()
        self.act_header.setText(f"Session activity · {len(entries)}")
        while self.act_body_lay.count():
            item = self.act_body_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not entries:
            empty = QLabel("Actions will appear here as you use GhostHands.")
            empty.setProperty("muted", True)
            self.act_body_lay.addWidget(empty)
            return
        for e in entries[:30]:
            lbl = QLabel(f"{e.status} · {len(e.steps)} steps — {e.format_summary()}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {self.palette.text_muted}; font-size: 11px;")
            self.act_body_lay.addWidget(lbl)

    def _save_and_apply(self) -> None:
        pid = str(self.provider_cb.currentData() or "gemini")
        self.settings.provider = pid
        self.settings.base_url = PROVIDER_BASE_URLS.get(pid, self.settings.base_url)
        self.settings.api_key = self.key_ed.text().strip()
        self.settings.model = self.model_cb.currentText().strip() or DEFAULT_MODELS.get(pid, "gemini-4-live")
        self.settings.always_listen = self.always_listen_chk.isChecked()
        self.settings.continuous_listening = self.always_listen_chk.isChecked()
        self.settings.speak_replies = self.speak_chk.isChecked()
        self.settings.whisper_model = str(self.whisper_cb.currentData() or "base")
        self.settings.voice_sensitivity = str(self.sensitivity_cb.currentData() or "balanced")
        self.settings.require_wake_word = self.wake_chk.isChecked()
        self.settings.wake_word = self.wake_ed.text().strip().lower() or "hey ghosthands"
        self.settings.reply_voice = str(self.voice_cb.currentData() or "Puck")
        self.settings.live_vision = self.live_vision_chk.isChecked()
        chosen_mode = str(self.review_cb.currentData() or "drive").lower()
        if chosen_mode in {"drive", "dry_run", "guide"}:
            self.settings.mode = chosen_mode
        save_settings(self.settings)
        self.saved.emit(str(self.theme_cb.currentData() or "dark"))
        self.hide()

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.hide()


class GhostHandsBarWindow(QWidget):
    """Floating GhostHands command bar with always-on voice."""

    def __init__(self, theme_mode: str = "dark", orb_mode: bool = False) -> None:
        super().__init__()
        self.settings = load_settings()
        self.activity = ActivityLog()
        self.orchestrator = AgentOrchestrator(self.settings)
        self.palette = get_ghosthands_palette(theme_mode)

        self.signals = _UISignals()
        self.signals.reply.connect(self._show_reply)
        self.signals.status.connect(self._set_status)
        self.signals.level.connect(self._on_audio_level)
        self.signals.mic_state.connect(self._on_mic_state)
        self.signals.activity_updated.connect(self._sync_task_strip)
        self.signals.overlay_visible.connect(self._on_overlay_visibility)
        self.signals.live_state.connect(self._on_live_state)
        self._mic_retries = 0
        self._user_muted = False
        self._elapsed_started = 0.0
        self._last_submit_at = 0.0
        self._last_status_text = ""
        self._pending_status: tuple[str, bool] | None = None
        self._level_target = 0.0
        self._level_display = 0.0
        self._live_dots = 0
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.timeout.connect(self._tick_busy_elapsed)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(25)
        self._status_timer.timeout.connect(self._flush_status)
        self._level_timer = QTimer(self)
        self._level_timer.setInterval(50)
        self._level_timer.timeout.connect(self._tick_level)
        self._live_pulse_timer = QTimer(self)
        self._live_pulse_timer.setInterval(550)
        self._live_pulse_timer.timeout.connect(self._tick_live_pulse)
        self._reply_timer = QTimer(self)
        self._reply_timer.setSingleShot(True)
        self._reply_timer.timeout.connect(self._clear_transient_reply)

        self.listener = ContinuousVoiceListener()
        self._live_session: GeminiLiveSession | None = None
        self._live_state = "off"
        self._settings_win: GhostHandsSettingsWindow | None = None
        self._busy = False
        self._compact = False
        self._orb_mode = False
        self._bg_hidden = False
        self._drag_pos: QPoint | None = None
        self._tray: QSystemTrayIcon | None = None
        self._orb_drag_origin: QPoint | None = None
        self._orb_window_origin: QPoint | None = None
        self._orb_dragged = False
        self.orchestrator.bus.subscribe(self._on_bus_event)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._build_ui()
        self._position_side_dock()
        self._setup_tray()

        if orb_mode:
            self._set_orb_mode(True)

        # Always-on listening auto-start shortly after paint so window opens instantly
        if bool(getattr(self.settings, "always_listen", True)):
            QTimer.singleShot(350, self._start_voice)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 18)
        outer.setSpacing(0)

        self.card = QFrame()
        self.card.setObjectName("ghosthandsCard")
        self.card.setCursor(Qt.CursorShape.OpenHandCursor)
        # No QGraphicsDropShadowEffect on interactive parent — keeps all buttons crisp & clickable on Windows Qt6

        c_lay = QVBoxLayout(self.card)
        c_lay.setContentsMargins(14, 10, 12, 10)
        c_lay.setSpacing(8)

        # Main pill row
        top = QHBoxLayout()
        top.setSpacing(9)
        self.logo = GhostHandsLogoWidget(36, self.palette.bg)
        top.addWidget(self.logo)

        mid = QVBoxLayout()
        mid.setSpacing(3)
        self.input_ed = _CommandLineEdit()
        self.input_ed.setPlaceholderText("Ask GhostHands… (↑/↓ history · Ctrl+Enter to send)")
        self.input_ed.setMinimumHeight(34)
        self.input_ed.returnPressed.connect(self._submit_text)
        self.subtitle_lbl = QLabel(self._default_subtitle())
        mid.addWidget(self.input_ed)
        mid.addWidget(self.subtitle_lbl)
        top.addLayout(mid, 1)

        self.compact_lbl = QLabel("Listening")
        self.compact_lbl.setStyleSheet("font-weight: 600; font-size: 13px;")
        self.compact_lbl.setVisible(False)
        top.addWidget(self.compact_lbl)

        self.settings_btn = _VectorIconButton("sliders", self.palette, 30)
        self.settings_btn.setToolTip("Settings && Activity (non-blocking)")
        self.settings_btn.clicked.connect(self._open_settings)
        top.addWidget(self.settings_btn)

        self.mic_btn = QPushButton("● Talk")
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.setMinimumHeight(34)
        self.mic_btn.setToolTip("Click to toggle always-on voice listening")
        self.mic_btn.clicked.connect(self._toggle_voice)
        top.addWidget(self.mic_btn)

        self.live_btn = QPushButton("Live")
        self.live_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.live_btn.setMinimumHeight(34)
        self.live_btn.setToolTip("Start/Stop Gemini Live real-time voice + vision")
        self.live_btn.clicked.connect(self._toggle_gemini_live)
        top.addWidget(self.live_btn)

        self.send_btn = _GhostHandsSendButton(self.palette, 34)
        self.send_btn.setToolTip("Send typed command")
        self.send_btn.clicked.connect(self._submit_text)
        top.addWidget(self.send_btn)

        self.stop_btn = _StopButton(self.palette, 34)
        self.stop_btn.setToolTip("Stop active task / Gemini Live")
        self.stop_btn.setVisible(False)
        self.stop_btn.clicked.connect(self._stop_active)
        top.addWidget(self.stop_btn)

        self.chevron_btn = _VectorIconButton("chevron_up", self.palette, 26)
        self.chevron_btn.setToolTip("Compact mode")
        self.chevron_btn.clicked.connect(self._toggle_compact)
        top.addWidget(self.chevron_btn)

        c_lay.addLayout(top)

        # Simulation / Task strip
        self.task_strip = QLabel("")
        self.task_strip.setVisible(False)
        c_lay.addWidget(self.task_strip)

        # Reply strip
        self.reply_row = QFrame()
        self.reply_row.setVisible(False)
        r_lay = QHBoxLayout(self.reply_row)
        r_lay.setContentsMargins(6, 7, 4, 2)
        self.reply_lbl = QLabel("")
        self.reply_lbl.setWordWrap(True)
        self._reply_opacity = QGraphicsOpacityEffect(self.reply_lbl)
        self._reply_opacity.setOpacity(1.0)
        self.reply_lbl.setGraphicsEffect(self._reply_opacity)
        self._reply_anim = QPropertyAnimation(self._reply_opacity, b"opacity", self)
        self._reply_anim.setDuration(160)
        close_r = _VectorIconButton("close", self.palette, 22)
        close_r.clicked.connect(lambda: (self.reply_row.setVisible(False), self.adjustSize()))
        r_lay.addWidget(self.reply_lbl, 1)
        r_lay.addWidget(close_r)
        c_lay.addWidget(self.reply_row)

        outer.addWidget(self.card)

        self.orb_btn = _OrbModeButton(self.palette)
        self.orb_btn.setVisible(False)
        self.orb_btn.clicked.connect(self._exit_orb_mode)
        self.orb_btn.double_clicked.connect(self._open_settings)
        outer.addWidget(self.orb_btn, 0, Qt.AlignmentFlag.AlignCenter)

        self._apply_theme()
        self.setFixedWidth(540)
        self.adjustSize()

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._submit_text)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self._toggle_gemini_live)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self._toggle_voice)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self._open_settings)
        QShortcut(QKeySequence("Escape"), self, activated=self._stop_active)

    def _default_subtitle(self) -> str:
        prov = PROVIDER_NAMES.get(self.settings.provider, self.settings.provider or "Local").split("·")[0].strip()
        mic_state = "Listening" if self.listener.is_running else "Mic off"
        live_tag = " · Live" if self._live_state in {"connecting", "live", "reconnecting"} else ""
        return f"● {prov} · {self.settings.model or 'local'} · {mic_state}{live_tag}"

    def _apply_theme(self) -> None:
        pal = self.palette
        self.card.setStyleSheet(f"""
            QFrame#ghosthandsCard {{
                background: {pal.bg};
                border: 1px solid {pal.border};
                border-radius: 30px;
            }}
            QLineEdit {{
                background: {pal.input_bg};
                color: {pal.text};
                border: 1px solid {pal.border};
                border-radius: 15px;
                padding: 5px 13px;
                font-size: 13px;
            }}
            QLineEdit:hover {{ border: 1px solid {pal.accent_soft}; }}
            QLineEdit:focus {{ border: 1px solid {pal.accent}; }}
            QLabel {{ color: {pal.text}; font-size: 12.5px; background: transparent; }}
        """)
        self.logo.set_cut_color(pal.bg)
        active = self._busy or self._live_state in {"connecting", "live", "reconnecting"}
        self.subtitle_lbl.setStyleSheet(
            f"color: {pal.accent_text if active else pal.text_muted}; font-size: 11px; padding-left: 4px;"
        )
        self._last_status_text = ""
        self.reply_row.setStyleSheet(f"border-top: 1px solid {pal.border};")
        self.task_strip.setStyleSheet(f"color: {pal.accent_text}; font-size: 11px; font-weight: 600; padding-left: 4px;")
        for w in (self.settings_btn, self.send_btn, self.stop_btn, self.chevron_btn, self.orb_btn):
            w.palette = pal
            w.update()
        self._style_talk_btn(self.listener.is_running)
        self._style_live_btn(self._live_state)

    def _place_side_dock(self) -> None:
        scr = QApplication.primaryScreen()
        if scr:
            geo = scr.availableGeometry()
            margin = 16
            self.move(
                geo.x() + geo.width() - self.width() - margin,
                geo.y() + geo.height() - self.height() - margin,
            )

    def _position_side_dock(self) -> None:
        self._place_side_dock()

    def _set_orb_mode(self, enabled: bool) -> None:
        """Switch this same window between the full bar and its compact orb presentation."""
        if self._orb_mode == enabled:
            return
        self._orb_mode = enabled
        self.card.setVisible(not enabled)
        self.orb_btn.setVisible(enabled)
        self.setFixedWidth(108 if enabled else 540)
        self.adjustSize()
        self._place_side_dock()

    def _toggle_orb_mode(self) -> None:
        self._set_orb_mode(not self._orb_mode)

    def _exit_orb_mode(self) -> None:
        self._set_orb_mode(False)

    def _on_bus_event(self, ev) -> None:
        if getattr(ev, "kind", "") == "overlay_visibility":
            payload = ev.payload or {}
            want = bool(payload.get("visible", True))
            ack = payload.get("ack")
            self.signals.overlay_visible.emit(want, ack)

    def _on_overlay_visibility(self, visible: bool, ack=None) -> None:
        try:
            if self._bg_hidden:
                self.hide()
                return
            if visible:
                self.show()
            else:
                self.hide()
                QApplication.processEvents()
        finally:
            if ack is not None:
                try:
                    ack.set()
                except Exception:
                    pass

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self)
        lp = _find_logo_path()
        if lp is not None:
            tray.setIcon(QIcon(str(lp)))
        tray.setToolTip("GhostHands (running in background)")
        menu = QMenu()
        act_show = menu.addAction("Show / Hide GhostHands")
        act_mic = menu.addAction("Toggle Always-On Mic")
        act_set = menu.addAction("Settings…")
        menu.addSeparator()
        act_quit = menu.addAction("Quit GhostHands")
        act_show.triggered.connect(self._toggle_background_mode)
        act_mic.triggered.connect(self._toggle_voice)
        act_set.triggered.connect(self._open_settings)
        act_quit.triggered.connect(self._quit_app)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self._toggle_background_mode() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()
        self._tray = tray

    def _toggle_background_mode(self) -> None:
        self._bg_hidden = not self._bg_hidden
        if self._bg_hidden:
            self.hide()
            if self._tray:
                self._tray.showMessage("GhostHands", "Running in background. Voice listening is still active.", QSystemTrayIcon.MessageIcon.Information, 2200)
        else:
            self.show()
            self.raise_()

    def _toggle_compact(self) -> None:
        self._compact = not self._compact
        for w in (self.input_ed, self.subtitle_lbl, self.send_btn):
            w.setVisible(not self._compact)
        for w in (self.mic_btn, self.live_btn, self.settings_btn):
            w.setVisible(True)
        self.compact_lbl.setVisible(self._compact)
        self.chevron_btn.kind = "chevron_down" if self._compact else "chevron_up"
        self.chevron_btn.setToolTip("Expand bar" if self._compact else "Compact mode")
        self.chevron_btn.update()
        self.setFixedWidth(380 if self._compact else 540)
        self.adjustSize()

    def _sync_task_strip(self) -> None:
        if self.activity.simulation:
            self.task_strip.setText("Simulation · Preview only (no desktop actions executed)")
            self.task_strip.setVisible(True)
        else:
            self.task_strip.setVisible(False)
        if self._settings_win is not None and self._settings_win.isVisible():
            self._settings_win.activity_updated.emit()
        self.adjustSize()

    def _tick_busy_elapsed(self) -> None:
        if self._busy and self._elapsed_started:
            secs = int(time.monotonic() - self._elapsed_started)
            self._last_status_text = f"● Working… {secs}s"
            self.subtitle_lbl.setText(self._last_status_text)
            self.subtitle_lbl.setStyleSheet(
                f"color: {self.palette.accent_text}; font-size: 11px; padding-left: 4px;"
            )

    def _set_status(self, text: str, active: bool) -> None:
        """Coalesce rapid status messages to avoid Qt layout/paint thrash."""
        self._pending_status = (text, active)
        if not self._status_timer.isActive():
            self._status_timer.start()

    def _flush_status(self) -> None:
        pending = self._pending_status
        self._pending_status = None
        if pending is None:
            return
        text, active = pending
        self.send_btn.set_busy(active)
        want_stop = active or self._live_state in {"connecting", "live", "reconnecting"}
        if self.stop_btn.isVisible() != want_stop:
            self.stop_btn.setVisible(want_stop)
            self.adjustSize()
        if text != self._last_status_text:
            self._last_status_text = text
            self.subtitle_lbl.setText(text)
            self.subtitle_lbl.setStyleSheet(
                f"color: {self.palette.accent_text if active else self.palette.text_muted}; font-size: 11px; padding-left: 4px;"
            )
            if self._tray is not None:
                self._tray.setToolTip(f"GhostHands · {text[:80]}")
        if active and self._busy and text.startswith("● Working"):
            if not self._elapsed_timer.isActive():
                self._elapsed_started = time.monotonic()
                self._elapsed_timer.start(1000)
        else:
            self._elapsed_timer.stop()
            self._elapsed_started = 0.0

    def _on_audio_level(self, lv: float) -> None:
        self._level_target = max(0.0, min(1.0, float(lv)))
        if not self._level_timer.isActive():
            self._level_timer.start()

    def _tick_level(self) -> None:
        self._level_display += (self._level_target - self._level_display) * 0.32
        if abs(self._level_target - self._level_display) < 0.005:
            self._level_display = self._level_target
            self._level_timer.stop()
        self.orb_btn.set_level(self._level_display)
        if self._live_state in {"connecting", "live", "reconnecting"} or not self.listener.is_running or self._busy:
            return
        # Hysteresis prevents rapid "Listening"/"Hearing" flicker near the threshold.
        current = self.mic_btn.text()
        if current != "◉ Hearing" and self._level_display > 0.16:
            self.mic_btn.setText("◉ Hearing")
        elif current != "● Listening" and self._level_display < 0.11:
            self.mic_btn.setText("● Listening")

    def _style_talk_btn(self, listening: bool, label: str | None = None) -> None:
        pal = self.palette
        if listening:
            self.mic_btn.setText(label or "● Listening")
            self.mic_btn.setStyleSheet(
                f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {pal.accent}, stop:1 {pal.accent_end});"
                " color: #0B0F19; border: none; border-radius: 17px; padding: 0 14px; font-weight: 800; font-size: 12px; }"
                " QPushButton:hover { border: 1px solid rgba(255,255,255,140); }"
                " QPushButton:pressed { border: 2px solid rgba(255,255,255,190); }"
            )
        else:
            self.mic_btn.setText(label or "○ Talk")
            self.mic_btn.setStyleSheet(
                f"QPushButton {{ background: {pal.surface}; color: {pal.text};"
                f" border: 1px solid {pal.border}; border-radius: 17px; padding: 0 14px; font-weight: 700; font-size: 12px; }}"
                f" QPushButton:hover {{ border: 1px solid {pal.accent}; background: {pal.surface_alt}; }}"
                f" QPushButton:pressed {{ border: 2px solid {pal.accent}; }}"
            )

    def _style_live_btn(self, state: str) -> None:
        pal = self.palette
        styles = {
            "live": (
                "■ Live On",
                "QPushButton { background: #EF4444; color: #FFFFFF; border: none;"
                " border-radius: 17px; padding: 0 12px; font-weight: 800; font-size: 12px; }",
                "Gemini Live active — click to stop (Ctrl+L). Typed commands go straight to Live.",
            ),
            "connecting": (
                "◌ Connecting",
                "QPushButton { background: #D97706; color: #FFFFFF; border: none;"
                " border-radius: 17px; padding: 0 12px; font-weight: 700; font-size: 12px; }",
                "Connecting to Gemini Live… (Ctrl+L to cancel)",
            ),
            "reconnecting": (
                "↻ Reconnecting",
                "QPushButton { background: #D97706; color: #FFFFFF; border: none;"
                " border-radius: 17px; padding: 0 12px; font-weight: 700; font-size: 12px; }",
                "Connection dropped — automatically reconnecting (Ctrl+L to stop)",
            ),
            "error": (
                "↻ Retry Live",
                "QPushButton { background: #DC2626; color: #FFFFFF; border: none;"
                " border-radius: 17px; padding: 0 12px; font-weight: 800; font-size: 12px; }",
                "Live stopped — click to retry with a fresh session",
            ),
        }
        label, qss, tip = styles.get(
            state,
            (
                "Live",
                f"QPushButton {{ background: {pal.surface}; color: {pal.accent_text};"
                f" border: 1px solid {pal.border}; border-radius: 17px; padding: 0 12px; font-weight: 700; font-size: 12px; }}"
                f" QPushButton:hover {{ border: 1px solid {pal.accent}; }}",
                "Start Gemini Live real-time voice + vision (Ctrl+L)",
            ),
        )
        self.live_btn.setText(label)
        self.live_btn.setStyleSheet(qss + " QPushButton:pressed { border: 2px solid rgba(255,255,255,170); }")
        self.live_btn.setToolTip(tip)
        self.orb_btn.setToolTip(f"GhostHands · {label}")
        if state in {"connecting", "reconnecting"}:
            self._live_dots = 0
            if not self._live_pulse_timer.isActive():
                self._live_pulse_timer.start()
        else:
            self._live_pulse_timer.stop()

    def _tick_live_pulse(self) -> None:
        if self._live_state not in {"connecting", "reconnecting"}:
            self._live_pulse_timer.stop()
            return
        self._live_dots = (self._live_dots + 1) % 4
        dots = "." * self._live_dots
        base = "◌ Connecting" if self._live_state == "connecting" else "↻ Reconnecting"
        self.live_btn.setText(base + dots)

    def _on_live_state(self, state: str, message: str = "") -> None:
        """React to GeminiLiveSession state changes so the UI never shows a dead 'Live On'."""
        if (
            state != "off"
            and self._live_session is not None
            and getattr(self._live_session, "stop_event", None) is not None
            and self._live_session.stop_event.is_set()
        ):
            return
        self._live_state = state
        self._style_live_btn(state)
        if state == "live":
            self._style_talk_btn(True, "● Live Mic")
            self.compact_lbl.setText("Live")
            self.signals.status.emit(f"Live · {message[:60]}" if message else "Live · Speak anytime", True)
        elif state == "connecting":
            self._style_talk_btn(True, "◌ Live Mic")
            self.signals.status.emit("Live · Connecting…", True)
        elif state == "reconnecting":
            self._style_talk_btn(True, "↻ Live Mic")
            self.signals.status.emit("Live · Reconnecting…", True)
        elif state == "error":
            self.signals.reply.emit(f"Live error: {_short_err(message)}")
            self.signals.status.emit("Live paused — click Retry Live", False)
            self._style_talk_btn(self.listener.is_running)
            if bool(getattr(self.settings, "always_listen", True)) and not self._user_muted:
                self._start_voice()
        else:
            self._style_talk_btn(self.listener.is_running)
            self.compact_lbl.setText("Listening" if self.listener.is_running else "Mic off")
            self.signals.status.emit(self._default_subtitle(), False)

    def _on_mic_state(self, running: bool) -> None:
        live_busy = self._live_state in {"connecting", "live", "reconnecting"}
        if live_busy:
            return
        if running:
            self._mic_retries = 0
        elif not self._user_muted and bool(getattr(self.settings, "always_listen", True)) and self._mic_retries < 5:
            self._mic_retries += 1
            QTimer.singleShot(2500, self._retry_voice)
        self._style_talk_btn(running)
        self.compact_lbl.setText("Listening" if running else "Mic off")
        if not self._busy and not live_busy:
            self._set_status(self._default_subtitle(), False)

    def _retry_voice(self) -> None:
        if self._user_muted or self._is_live_active() or self.listener.is_running:
            return
        if not bool(getattr(self.settings, "always_listen", True)):
            return
        if self._mic_retries <= 5:
            self._start_voice()

    def _show_reply(self, text: str) -> None:
        self.reply_lbl.setText(text)
        is_error = text.lower().startswith(("error:", "live error:", "mic error:", "voice error:")) or "⚠" in text
        self.reply_lbl.setStyleSheet(
            f"color: {self.palette.warn if is_error else self.palette.text}; font-size: 12px; background: transparent;"
        )
        was_visible = self.reply_row.isVisible()
        self.reply_row.setVisible(bool(text.strip()))
        if text.strip():
            self._reply_anim.stop()
            self._reply_anim.setStartValue(0.35 if was_visible else 0.0)
            self._reply_anim.setEndValue(1.0)
            self._reply_anim.start()
        if text.startswith("Sent to Live:") or text.startswith("Live settings applied"):
            self._reply_timer.start(4000)
        else:
            self._reply_timer.stop()
        self.adjustSize()

    def _clear_transient_reply(self) -> None:
        self.reply_row.setVisible(False)
        self.adjustSize()

    def _is_live_active(self) -> bool:
        return self._live_state in {"connecting", "live", "reconnecting"} and self._live_session is not None

    def _apply_voice_sensitivity(self) -> None:
        key = str(getattr(self.settings, "voice_sensitivity", "balanced") or "balanced").lower()
        self.listener.speech_threshold = _VOICE_THRESHOLDS.get(key, 420.0)

    def _start_voice(self) -> None:
        if self.listener.is_running:
            return
        if self._is_live_active():
            return
        self._apply_voice_sensitivity()
        try:
            self.listener.start(
                on_utterance=self._on_voice_wav,
                on_speech_start=lambda: None if self._busy else self.signals.status.emit("● Hearing you…", True),
                on_error=lambda e: (
                    self.signals.mic_state.emit(False),
                    self.signals.status.emit(f"Mic error: {_short_err(e)}", False),
                ),
                on_level=lambda lv: self.signals.level.emit(lv),
            )
            self.signals.mic_state.emit(self.listener.is_running)
        except Exception as exc:
            self.signals.mic_state.emit(False)
            self.signals.status.emit(f"Mic error: {_short_err(exc)}", False)

    def _toggle_voice(self) -> None:
        if self._is_live_active():
            self._user_muted = True
            self._stop_live_session()
            self.signals.status.emit(self._default_subtitle(), False)
            return
        if self.listener.is_running:
            self._user_muted = True
            self.listener.stop()
            self.signals.mic_state.emit(False)
        else:
            self._user_muted = False
            self._mic_retries = 0
            self._start_voice()

    def _on_voice_wav(self, wav_bytes: bytes) -> None:
        if self._busy or self._is_live_active():
            return
        self.signals.status.emit("● Transcribing…", True)
        try:
            text = transcribe_wav(
                wav_bytes,
                base_url=self.settings.base_url,
                api_key=self.settings.api_key,
                language=getattr(self.settings, "voice_language", "en"),
                whisper_model=getattr(self.settings, "whisper_model", "base"),
            )
        except Exception as exc:
            print(f"[Voice] Transcription error: {exc}")
            self.signals.reply.emit(f"Voice error: {_short_err(exc)}")
            self.signals.status.emit(self._default_subtitle(), False)
            return
        clean = clean_transcript(text or "")
        if not clean:
            self.signals.status.emit(self._default_subtitle(), False)
            return
        if bool(getattr(self.settings, "require_wake_word", False)):
            command = strip_wake_word(clean, getattr(self.settings, "wake_word", "hey ghosthands"))
            if command is None:
                self.signals.status.emit(self._default_subtitle(), False)
                return
            clean = command.strip()
            if not clean:
                self.signals.status.emit("● Waiting for a command…", False)
                return
        self.signals.reply.emit(f"Heard: {clean}")
        self._run_prompt_async(clean)

    def _submit_text(self) -> None:
        prompt = self.input_ed.text().strip()
        now = time.monotonic()
        if not prompt or self._busy or now - self._last_submit_at < 0.18:
            return
        self._last_submit_at = now
        self.input_ed.clear()
        self.input_ed.remember(prompt)
        if self._is_live_active() and self._live_session is not None:
            # Send through the single Live WebSocket — never start a competing REST task.
            self._live_session.send_text(prompt)
            self.signals.reply.emit(f"Sent to Live: {prompt}")
            self.signals.status.emit("Live · Sending…", True)
            self.activity.record(
                ActivityEntry(
                    status="Live",
                    provider="gemini-live",
                    elapsed_ms=0,
                    steps=[StepRecord(action="live_text", state="Sent", ms=0)],
                )
            )
            self.signals.activity_updated.emit()
            return
        self._run_prompt_async(prompt)

    def _run_prompt_async(self, prompt: str) -> None:
        self._busy = True
        self.signals.status.emit("● Working…", True)

        def _worker() -> None:
            t0 = time.monotonic()
            try:
                if self.activity.simulation:
                    self.activity.record(
                        ActivityEntry(
                            status="Simulated",
                            provider="local",
                            elapsed_ms=int((time.monotonic() - t0) * 1000),
                            steps=[StepRecord(action="preview", state="Simulated", ms=0)],
                        )
                    )
                    self.signals.reply.emit(f"[Simulation] Would run: {prompt}")
                else:
                    res = self.orchestrator.run_task(
                        prompt,
                        use_vision=True,
                        on_status=lambda m: self.signals.status.emit(f"● {m}", True),
                    )
                    elapsed = int((time.monotonic() - t0) * 1000)
                    steps = [
                        StepRecord(action=str(s.get("action") or "step"), state="Done", ms=0)
                        for s in (res.get("steps") or [])
                    ]
                    self.activity.record(
                        ActivityEntry(
                            status="Done",
                            provider=str(res.get("mode") or self.settings.provider),
                            elapsed_ms=elapsed,
                            steps=steps,
                        )
                    )
                    self.signals.reply.emit(str(res.get("reply") or "Done."))
            except Exception as exc:
                elapsed = int((time.monotonic() - t0) * 1000)
                self.activity.record(
                    ActivityEntry(
                        status="Error",
                        provider=str(self.settings.provider),
                        elapsed_ms=elapsed,
                        hint=_short_err(exc),
                    )
                )
                self.signals.reply.emit(f"Error: {_short_err(exc)}")
            finally:
                self._busy = False
                self.signals.status.emit(self._default_subtitle(), False)
                self.signals.activity_updated.emit()

        threading.Thread(target=_worker, daemon=True).start()

    def _stop_live_session(self) -> None:
        if self._live_session is not None:
            self._live_session.stop()
            self._live_session = None
        self._live_state = "off"
        self._style_live_btn("off")

    def _start_live_session(self) -> None:
        key = resolve_api_key(self.settings)
        if not key:
            self.signals.reply.emit("Set your Gemini API key in Settings first.")
            return
        self._stop_live_session()
        if self.listener.is_running:
            self.listener.stop()
            self.signals.mic_state.emit(False)

        live_model = self.settings.model or "gemini-live-1"
        chosen_voice = str(getattr(self.settings, "reply_voice", "Puck") or "Puck")
        self._live_state = "connecting"
        self._style_live_btn("connecting")
        self.signals.status.emit("Live · Connecting…", True)
        self._live_session = GeminiLiveSession(
            settings=self.settings,
            api_key=key,
            model=live_model,
            voice=chosen_voice,
            enable_vision=bool(getattr(self.settings, "live_vision", True)),
            on_status=lambda m: self.signals.status.emit(f"Live · {m[:60]}", True),
            on_transcript=lambda role, t: self.signals.reply.emit(f"{role}: {t}"),
            on_state=lambda state, msg: self.signals.live_state.emit(state, msg),
        )
        self._live_session.orchestrator.bus.subscribe(self._on_bus_event)
        self._live_session.start_background()

    def _toggle_gemini_live(self) -> None:
        if self._live_state in {"connecting", "live", "reconnecting"}:
            self._stop_live_session()
            if bool(getattr(self.settings, "always_listen", True)):
                self._start_voice()
            self.signals.status.emit(self._default_subtitle(), False)
            return
        self._start_live_session()

    def _stop_active(self) -> None:
        self._stop_live_session()
        self._busy = False
        self.signals.status.emit(self._default_subtitle(), False)

    def _open_settings(self) -> None:
        if self._settings_win is None:
            self._settings_win = GhostHandsSettingsWindow(self.settings, self.activity, self.palette)
            self._settings_win.saved.connect(self._on_settings_saved)
            self._settings_win.quit_requested.connect(self._quit_app)
            self._settings_win.activity_updated.connect(self._settings_win._refresh_activity_ui)
        self._settings_win.show()
        self._settings_win.raise_()
        self._settings_win.activateWindow()

    def _on_settings_saved(self, theme_name: str) -> None:
        was_live = self._live_state in {"connecting", "live", "reconnecting"}
        self.settings = load_settings()
        if self._settings_win is not None:
            self._settings_win.settings = self.settings
        self.orchestrator.update_settings(self.settings)
        self._apply_voice_sensitivity()
        self.palette = get_ghosthands_palette(theme_name)
        self._apply_theme()
        if self._settings_win is not None:
            self._settings_win.palette = self.palette
            self._settings_win._apply_qss()
        from base.providers_catalog import is_live_only_model

        if was_live:
            self._start_live_session()
            self._show_reply("Live settings applied — reconnected with your new model, voice and vision choice.")
            return
        if is_live_only_model(self.settings.model):
            if self.listener.is_running:
                self.listener.stop()
                self.signals.mic_state.emit(False)
            self._show_reply(f"{self.settings.model} is ready — click 'Live' on the bar to talk (local REST paused to prevent collisions).")
        elif bool(getattr(self.settings, "always_listen", True)) and not self._is_live_active():
            self._start_voice()
        elif self.listener.is_running:
            self.listener.stop()
            self.signals.mic_state.emit(False)
        self.signals.status.emit(self._default_subtitle(), False)
        self._sync_task_strip()

    def _quit_app(self) -> None:
        if self._live_session is not None:
            self._live_session.stop()
        if self.listener.is_running:
            self.listener.stop()
        if self._settings_win is not None:
            self._settings_win.hide()
        if self._tray is not None:
            self._tray.hide()
        app = QApplication.instance()
        if app:
            app.quit()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        act_mic = menu.addAction("Mute Always-On Mic" if self.listener.is_running else "Enable Always-On Mic")
        live_on = self._is_live_active()
        act_live = menu.addAction("Stop Gemini Live" if live_on else "Start Gemini Live")
        act_set = menu.addAction("Settings && Activity…")
        act_theme = menu.addAction("Switch to Light Theme" if self.palette.name == "dark" else "Switch to Dark Theme")
        act_bg = menu.addAction("Show GhostHands" if self._bg_hidden else "Hide to Background (keep listening)")
        act_orb = menu.addAction("Show Full Bar" if self._orb_mode else "Switch to Orb")
        menu.addSeparator()
        act_quit = menu.addAction("Quit GhostHands")
        chosen = menu.exec(event.globalPos())
        if chosen == act_mic:
            self._toggle_voice()
        elif chosen == act_live:
            self._toggle_gemini_live()
        elif chosen == act_set:
            self._open_settings()
        elif chosen == act_theme:
            self.palette = get_ghosthands_palette("light" if self.palette.name == "dark" else "dark")
            self._apply_theme()
        elif chosen == act_bg:
            self._toggle_background_mode()
        elif chosen == act_orb:
            self._toggle_orb_mode()
        elif chosen == act_quit:
            self._quit_app()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)


def launch_ghosthands_bar_ui(theme_mode: str = "dark", orb_mode: bool = False) -> None:
    """Launch the GhostHands bar (or its compact orb presentation) with one shared session."""
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    lp = _find_logo_path()
    if lp is not None:
        app.setWindowIcon(QIcon(str(lp)))
    win = GhostHandsBarWindow(theme_mode=theme_mode, orb_mode=orb_mode)
    if lp is not None:
        win.setWindowIcon(QIcon(str(lp)))
    win.show()
    sys.exit(app.exec())
