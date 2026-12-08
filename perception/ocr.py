"""OCR text extraction (Teammate 3: Perception).

Uses RapidOCR (ONNX, CPU-only) when it is installed:

    pip install -r requirements-optional.txt

Without it, `extract_text` returns an empty result instead of failing, so the
agent never hard-fails on missing text extraction.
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


_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        _engine = RapidOCR()
    return _engine


def is_ocr_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401  # type: ignore
    except Exception:
        return False
    return True


def extract_text(image_path: str | Path) -> OCRResult:
    """Extract text from an image file. Never raises."""
    path = Path(image_path)
    if not path.exists() or path.stat().st_size == 0:
        return OCRResult(text="", confidence=0.0)
    try:
        result, _ = _get_engine()(str(path))
    except Exception:  # noqa: BLE001
        return OCRResult(text="", confidence=0.0)
    if not result:
        return OCRResult(text="", confidence=0.0)

    lines: list[str] = []
    boxes: list[dict] = []
    scores: list[float] = []
    for box, text, score in result:
        lines.append(str(text))
        scores.append(float(score))
        boxes.append({"box": box, "text": str(text), "confidence": float(score)})
    confidence = sum(scores) / len(scores) if scores else 0.0
    return OCRResult(text="\n".join(lines), confidence=confidence, boxes=boxes)
