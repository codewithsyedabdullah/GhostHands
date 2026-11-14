"""Voice approval matcher (port of GhostHands app/controls/answer.js)."""

from __future__ import annotations

import re
import unicodedata

REFUSALS = frozenset({
    "no",
    "cancel",
    "stop",
    "dont",
    "no thanks",
    "dont do it",
    "non",
    "annuler",
    "annule",
    "arrête",
    "refuser",
})


def _bare(text: str) -> str:
    norm = unicodedata.normalize("NFKC", str(text or "")).lower()
    norm = norm.replace("’", "").replace("'", "")
    norm = re.sub(r"[^\w]+", " ", norm, flags=re.UNICODE)
    return norm.strip()


def spoken_answer(text: str, yes: str = "Allow once", no: str = "Cancel") -> bool | None:
    """Match a short spoken approval/refusal.

    'Allow' only counts as the whole sentence. Saying no is intentionally easier.
    Returns True (approved), False (refused), or None (unrecognized).
    """
    said = _bare(text)
    if not said:
        return None
    if said == _bare(no) or said in REFUSALS:
        return False
    if said == _bare(yes) or said == "allow":
        return True
    return None
