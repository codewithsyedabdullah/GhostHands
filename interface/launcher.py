"""Start the best available UI: modern (customtkinter) with the classic Tk UI as fallback."""

from __future__ import annotations


def run_app() -> None:
    try:
        from interface.app import run_app as run_modern

        run_modern()
        return
    except ImportError as exc:
        print(f"[GhostHands] Modern UI unavailable ({exc}). Run: pip install customtkinter")
        print("[GhostHands] Starting the classic UI instead.")
    from interface.app_classic import run_app as run_classic

    run_classic()
