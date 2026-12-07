"""OCR text extraction placeholder for GhostHands (Teammate 3: Perception).

This is a stub ready for RapidOCR or another OCR engine integration. No API
keys or secrets are required — it returns an empty result when OCR is not
configured, so the agent never fails hard on missing text extraction.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class OCRResult:
    text: str
    confidence: float
    boxes: list[dict] = None  # type: ignore[assignment]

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
        # Placeholder: integrate RapidOCR / pytesseract here when available.
        # import rapidocr_onnxruntime as rapidocr
        # ocr = rapidocr.OCR()
        # result, _ = ocr(str(path))
        # text = "\n".join(r[1] for r in result or [])
        return OCRResult(text="", confidence=0.0)
    except Exception:  # noqa: BLE001
        return OCRResult(text="", confidence=0.0)
