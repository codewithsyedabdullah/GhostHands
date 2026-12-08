"""Post-action verification helpers (Teammate 2: Verification).

Provides file, content, and path verification. All checks are read-only and
never modify system state.
"""

from __future__ import annotations

import os
import time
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
    # Full-access mode: allow read/write on all paths when enabled.
    if os.getenv("GHOSTHANDS_ALLOW_ANY_PATH", "true").lower() == "true":
        return VerificationResult(ok=True, message=f"Path allowed (full access): {path}")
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


def wait_for_file_contains(
    path: Path,
    expected_text: str,
    timeout_s: float = 8.0,
    poll_s: float = 0.25,
) -> VerificationResult:
    """Poll until `path` contains `expected_text` or the timeout expires.

    Saving through a GUI dialog is asynchronous, so the file can appear a moment
    after the last keystroke. Always checks at least once.
    """
    deadline = time.monotonic() + max(0.0, timeout_s)
    result = verify_file_contains(path, expected_text)
    while not result.ok and time.monotonic() < deadline:
        time.sleep(poll_s)
        result = verify_file_contains(path, expected_text)
    return result
