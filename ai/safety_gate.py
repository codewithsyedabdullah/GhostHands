"""GhostHands Safety Gate & Redaction.

Checks every action before execution:
1. Hard-deny dangerous shell commands (rm -rf, del /f, format C:, diskpart, reg delete, etc.).
2. Confirm risky UI actions (Shift+Delete, Ctrl+Enter/Alt+S send shortcuts, clicking
   buttons named Delete/Send/Pay/Purchase/Submit/Remove) when `confirmations=True`.
3. Redact sensitive tokens/API keys from logs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_DENY_SHELL = re.compile(
    r"(rm\s+-[a-z]*r[a-z]*f|rm\s+-[a-z]*f[a-z]*r|\bmkfs\b|\bdd\s+if=|:\(\)\s*\{|"
    r"curl[^|]*\|\s*(ba|z)?sh|wget[^|]*\|\s*(ba|z)?sh|"
    r"\b(format|diskpart|bcdedit|vssadmin\s+delete|cipher\s+/w)\b|"
    r"\b(del|erase|rd|rmdir)\s+/[a-z]*[fsq]|"
    r"\breg(?:\.exe)?\s+(?:delete|import|restore)\b|"
    r"\b(stop-computer|restart-computer|clear-disk|format-volume|remove-partition)\b|"
    r"\bpowershell(?:\.exe)?\s+(?:-\w+\s+)*-e(?:nc(?:odedcommand)?)?\s)",
    re.I,
)

_RISKY_ELEMENT_WORDS = re.compile(
    r"\b(delete|remove|erase|trash|empty|send|submit|pay|purchase|buy\s+now|checkout|confirm\s+order|transfer)\b",
    re.I,
)

_CONFIRM_CHORDS = {
    frozenset({"shift", "delete"}),
    frozenset({"shift", "forwarddelete"}),
    frozenset({"ctrl", "enter"}),
    frozenset({"ctrl", "return"}),
    frozenset({"alt", "s"}),
}

_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|Bearer\s+[A-Za-z0-9._-]{12,}|(?<=://)[^\s/@:]+:[^\s/@]+(?=@))",
    re.I,
)


@dataclass(frozen=True)
class SafetyVerdict:
    decision: str  # allow | confirm | deny
    reason: str = ""


def redact_sensitive(text: str) -> str:
    """Mask API keys and bearer tokens before logging or displaying."""
    return _SECRET_RE.sub("[REDACTED]", text or "")


def _parse_chord(chord: str) -> frozenset[str]:
    parts = [p.strip().lower() for p in (chord or "").split("+") if p.strip()]
    norm = {"control": "ctrl", "primary": "ctrl", "option": "alt", "win": "cmd"}
    return frozenset(norm.get(p, p) for p in parts)


class SafetyGate:
    """Evaluates each planned step against GhostHands-style deny and confirm rules."""

    def check_step(
        self,
        step: dict[str, Any],
        element_map: dict[int, dict[str, Any]] | None = None,
        confirmations: bool = True,
    ) -> SafetyVerdict:
        act = str(step.get("action") or "").lower()

        if act == "run_shell":
            cmd = str(step.get("command") or step.get("text") or "")
            if _DENY_SHELL.search(cmd):
                return SafetyVerdict("deny", f"Blocked dangerous shell command: {redact_sensitive(cmd[:80])}")

        if act == "type":
            txt = str(step.get("text") or "")
            if _DENY_SHELL.search(txt):
                return SafetyVerdict("deny", "Blocked typing destructive shell command.")

        if not confirmations:
            return SafetyVerdict("allow")

        if act == "press":
            chord = _parse_chord(str(step.get("text") or ""))
            if chord in _CONFIRM_CHORDS:
                return SafetyVerdict("confirm", f"Shortcut '{step.get('text')}' may delete or send.")

        if act in {"click", "double_click", "right_click", "click_element"}:
            target_label = str(step.get("target") or step.get("label") or step.get("name") or "")
            eid = step.get("element_id")
            if eid is not None and element_map and int(eid) in element_map:
                target_label = f"{target_label} {element_map[int(eid)].get('name', '')}".strip()
            if target_label and _RISKY_ELEMENT_WORDS.search(target_label):
                return SafetyVerdict("confirm", f"Risky click target '{target_label}' requires confirmation.")

        return SafetyVerdict("allow")
