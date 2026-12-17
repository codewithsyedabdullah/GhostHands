"""Post-action verification helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class VerificationResult:
    ok: bool
    message: str


def verify_file_exists(path: Path) -> VerificationResult:
    if path.exists() and path.is_file():
        return VerificationResult(ok=True, message=f"File exists: {path}")
    return VerificationResult(ok=False, message=f"File missing: {path}")


def verify_file_contains(path: Path, expected_text: str) -> VerificationResult:
    exists = verify_file_exists(path)
    if not exists.ok:
        return exists
    content = path.read_text(encoding="utf-8", errors="ignore")
    if expected_text in content:
        return VerificationResult(ok=True, message=f"File contains expected text: {path}")
    return VerificationResult(
        ok=False,
        message=f"File did not contain expected text. Got: {content[:120]!r}",
    )
