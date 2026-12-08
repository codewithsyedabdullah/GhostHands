"""OCR text extraction placeholder (Teammate 3: Perception).

Stub ready for RapidOCR or another OCR engine integration. No API keys or
secrets are required — returns an empty result when OCR is not configured,
so the agent never fails hard on missing text extraction.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class OCRResult:
    text: str
    confidence: float
    boxes: list[dict] | None = None

    def __post_init__(self) -> None:
        if self.boxes is None:
            self.boxes = []


def extract_text(image_path: str | Path) -> OCRResult:
    """Extract text from an image file.

    Returns an empty OCRResult when no OCR engine is configured. Safe to call
    anywhere — never raises.
    """
    path = Path(image_path)
    if not path.exists():
        return OCRResult(text="", confidence=0.0)
    try:
        return OCRResult(text="", confidence=0.0)
    except Exception:  # noqa: BLE001
        return OCRResult(text="", confidence=0.0)
