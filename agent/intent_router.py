"""Intent router: quick check whether an instruction is understood offline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from agent.skills import parse_skills


@dataclass
class Intent:
    name: str
    text: str
    supported: bool
    reason: str = ""


def parse_instruction(text: str, llm_available: bool = False) -> Intent:
    t = (text or "").strip()
    if not t:
        return Intent(name="empty", text=text, supported=False, reason="Empty instruction.")

    parsed = parse_skills(t, Path("runs"))
    if parsed is not None:
        skill, _ = parsed
        name = "notepad_demo" if skill.name == "notepad_write" else skill.name
        return Intent(name=name, text=text, supported=True, reason=f"Matched skill: {skill.name}.")

    if llm_available:
        return Intent(name="llm", text=text, supported=True, reason="Will be planned by the LLM.")

    return Intent(
        name="unknown",
        text=text,
        supported=False,
        reason="Not understood offline. Add an API key in Settings for free-form commands.",
    )
