"""Post-action verification helpers (Teammate 2: Verification).

Provides file, content, and path verification. All checks are read-only and
never modify system state.
"""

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


def verify_file_not_contains(path: Path, forbidden_text: str) -> VerificationResult:
    """Ensure a file does NOT contain forbidden text (safety check)."""
    exists = verify_file_exists(path)
    if not exists.ok:
        return exists
    content = path.read_text(encoding="utf-8", errors="ignore")
    if forbidden_text not in content:
        return VerificationResult(ok=True, message=f"File does not contain forbidden text: {path}")
    return VerificationResult(
        ok=False,
        message=f"File contains forbidden text: {forbidden_text[:60]!r}",
    )


def verify_path_allowed(path: Path, allowed_directories: list[Path]) -> VerificationResult:
    """Ensure a path is within an allowed directory (traversal safety)."""
    try:
        resolved = path.resolve()
    except Exception:
        return VerificationResult(ok=False, message=f"Cannot resolve path: {path}")
    for allowed in allowed_directories:
        try:
            resolved.relative_to(allowed.resolve())
            return VerificationResult(ok=True, message=f"Path allowed: {path}")
        except ValueError:
            continue
    return VerificationResult(
        ok=False,
        message=f"Path not in allowed directories: {path}",
    )
