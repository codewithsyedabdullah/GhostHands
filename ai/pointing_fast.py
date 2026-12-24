"""Fast unambiguous OCR label coordinate matcher (ported from GhostHands app/pointing.js).

Resolves exact normalized (0..1000) click coordinates locally in <1 ms when OCR
word boxes are available, skipping slow LLM coordinate-guessing round-trips.
"""

from __future__ import annotations

import re
from typing import Any

_CLEAN_RE = re.compile(r"[^a-z0-9]+")
_NOISE_LEAD_RE = re.compile(r"^(?:ii|ll|il|li|1)$")
_SUFFIX_RE = re.compile(r" (?:button|tab|link)$")


def _clean(text: str) -> str:
    return _CLEAN_RE.sub(" ", (text or "").lower()).strip()


def match_label_coords(
    words: list[dict[str, Any]],
    target: str,
    width: int,
    height: int,
    min_confidence: float = 0.78,
) -> tuple[int, int] | None:
    """Return normalized (x, y) in 0..1000 only if exactly one high-confidence label matches."""
    if not words or width <= 0 or height <= 0:
        return None
    full = re.sub(r"^the ", "", _clean(target))
    stripped = _SUFFIX_RE.sub("", full)
    if len(stripped) < 2 or any(ord(ch) > 127 for ch in target):
        return None
    accepted = {full, stripped}

    matches: list[tuple[int, int]] = []
    line: list[dict[str, Any]] = []

    for word in words:
        wtext = _clean(str(word.get("text") or ""))
        if wtext:
            line.append({**word, "text": wtext})
        # Flag bit 2 marks end-of-line (matching GhostHands's word.flags & 2 convention)
        if not (int(word.get("flags", 2)) & 2):
            continue
        if len(line) > 1 and float(line[0].get("confidence", 1.0)) < 0.65 and _NOISE_LEAD_RE.match(line[0]["text"]):
            line.pop(0)
        joined = " ".join(w["text"] for w in line)
        if joined in accepted and all(float(w.get("confidence", 1.0)) >= min_confidence for w in line):
            rects = [w["rect"] for w in line]
            left = rects[0]["left"]
            right = rects[-1]["right"]
            top = min(r["top"] for r in rects)
            bottom = max(r["bottom"] for r in rects)
            nx = round(500 * (left + right) / width)
            ny = round(500 * (top + bottom) / height)
            if 0 <= nx <= 1000 and 0 <= ny <= 1000:
                matches.append((nx, ny))
        line = []

    return matches[0] if len(matches) == 1 else None
