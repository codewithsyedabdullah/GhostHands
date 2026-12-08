"""Screen capture utilities using MSS."""

from __future__ import annotations

from pathlib import Path

from config import SCREENSHOTS_DIR, ensure_runtime_dirs


def capture_screenshot(name: str = "screenshot.png") -> Path:
    """Capture the primary screen and save it to runs/screenshots."""
    ensure_runtime_dirs()
    out = SCREENSHOTS_DIR / name
    try:
        import mss  # type: ignore

        with mss.mss() as sct:
            monitor = sct.monitors[1]
            shot = sct.grab(monitor)
            mss.tools.to_png(shot.rgb, shot.size, output=str(out))
        return out
    except Exception:
        # Fallback: create an empty marker file so callers have a path.
        out.write_bytes(b"")
        return out
