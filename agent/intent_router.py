"""Simple rule-based intent router for Phase 1.

This converts natural/voice instructions into supported demo actions.
In later phases, the AI planner will replace/extend this.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Intent:
    name: str
    text: str
    supported: bool
    reason: str = ""


def parse_instruction(text: str) -> Intent:
    t = (text or "").strip().lower()
    if not t:
        return Intent(name="empty", text=text, supported=False, reason="Empty instruction.")

    notepad_keywords = ["notepad", "hello from ghosthands", "ghosthands"]
    type_keywords = ["type", "write", "open", "save", "demo"]
    if any(k in t for k in notepad_keywords) and any(k in t for k in type_keywords):
        return Intent(
            name="notepad_demo",
            text=text,
            supported=True,
            reason="Matched Notepad demo instruction.",
        )

    if "notepad" in t:
        return Intent(
            name="notepad_demo",
            text=text,
            supported=True,
            reason="Matched Notepad instruction.",
        )

    return Intent(
        name="unknown",
        text=text,
        supported=False,
        reason="No supported automation flow matched yet. AI planner will handle this in a later phase.",
    )
