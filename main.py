"""GhostHands entry point."""

from __future__ import annotations

import argparse

from config import ensure_runtime_dirs


def main() -> None:
    parser = argparse.ArgumentParser(description="GhostHands")
    parser.add_argument("--demo-notepad", action="store_true", help="Run Phase 1 Notepad demo")
    parser.add_argument("--text", default="Hello from GhostHands", help="Text for Notepad demo")
    args = parser.parse_args()

    ensure_runtime_dirs()

    if args.demo_notepad:
        from agent.orchestrator import GhostHandsOrchestrator

        orch = GhostHandsOrchestrator()
        result = orch.run_notepad_demo(text=args.text)
        print(result.message)
        if result.output_path:
            print(f"Output: {result.output_path}")
        raise SystemExit(0 if result.ok else 1)

    from interface.app import run_app

    run_app()


if __name__ == "__main__":
    main()
