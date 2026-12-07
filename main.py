"""GhostHands entry point."""

from __future__ import annotations

from config import ensure_runtime_dirs
from interface.app import run_app


def main() -> None:
    ensure_runtime_dirs()
    run_app()


if __name__ == "__main__":
    main()
