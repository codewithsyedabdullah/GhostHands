"""Pure-Python GhostHands color system matching assets/logo.png (violet -> cyan-teal)."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor


@dataclass(frozen=True)
class GhostHandsPalette:
    name: str
    bg: str
    surface: str
    surface_alt: str
    input_bg: str
    border: str
    text: str
    text_muted: str
    accent: str
    accent_end: str
    accent_soft: str
    accent_text: str
    stop_bg: str
    stop_fg: str
    ok: str
    warn: str
    err: str
    tab_track: str
    tab_active: str

    def q(self, attr: str) -> QColor:
        return QColor(getattr(self, attr))


DARK_GHOSTHANDS = GhostHandsPalette(
    name="dark",
    bg="#0B0F19",
    surface="#131A29",
    surface_alt="#1C2538",
    input_bg="#101624",
    border="rgba(148,163,184,48)",
    text="#F8FAFC",
    text_muted="#94A3B8",
    accent="#22D3EE",
    accent_end="#6366F1",
    accent_soft="rgba(34,211,238,32)",
    accent_text="#67E8F9",
    stop_bg="#F8FAFC",
    stop_fg="#0B0F19",
    ok="#34D399",
    warn="#FBBF24",
    err="#F87171",
    tab_track="#111827",
    tab_active="#1E293B",
)

LIGHT_GHOSTHANDS = GhostHandsPalette(
    name="light",
    bg="#F8FAFC",
    surface="#FFFFFF",
    surface_alt="#EEF2F7",
    input_bg="#FFFFFF",
    border="rgba(51,65,85,38)",
    text="#0F172A",
    text_muted="#475569",
    accent="#0EA5E9",
    accent_end="#6366F1",
    accent_soft="rgba(14,165,233,24)",
    accent_text="#0284C7",
    stop_bg="#0F172A",
    stop_fg="#F8FAFC",
    ok="#059669",
    warn="#D97706",
    err="#DC2626",
    tab_track="#E2E8F0",
    tab_active="#FFFFFF",
)


def get_ghosthands_palette(mode: str = "dark") -> GhostHandsPalette:
    return LIGHT_GHOSTHANDS if str(mode).lower() == "light" else DARK_GHOSTHANDS
