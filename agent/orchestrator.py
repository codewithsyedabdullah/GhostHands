"""Minimal orchestrator for Phase 1 demo flow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from agent.action_schema import Action
from config import RUNS_DIR, ensure_runtime_dirs
from execution.action_executor import ActionExecutor
from storage.history import ActionHistory
from verification.verifier import verify_file_contains


@dataclass
class DemoResult:
    ok: bool
    message: str
    output_path: Path | None = None


class GhostHandsOrchestrator:
    def __init__(self) -> None:
        self.executor = ActionExecutor()
        self.history = ActionHistory()
        self._stop_requested = False

    def request_stop(self) -> None:
        self._stop_requested = True

    def run_notepad_demo(self, text: str = "Hello from GhostHands") -> DemoResult:
        """Phase 1 demo: open Notepad, type, save, verify."""
        self._stop_requested = False
        ensure_runtime_dirs()
        out_path = RUNS_DIR / "ghosthands_demo.txt"
        if out_path.exists():
            out_path.unlink()

        steps = [
            Action(id="s1", type="launch_app", target={"name": "notepad.exe"}, params={}),
            Action(id="s2", type="wait", target={}, params={"seconds": 1.2}),
            Action(id="s3", type="focus_window", target={"title": "Notepad"}, params={}),
            Action(id="s4", type="type_text", target={}, params={"text": text, "interval": 0.02}),
            Action(id="s5", type="hotkey", target={}, params={"keys": ["ctrl", "s"]}),
            Action(id="s6", type="wait", target={}, params={"seconds": 1.0}),
            Action(id="s7", type="type_text", target={}, params={"text": str(out_path), "interval": 0.01}),
            Action(id="s8", type="hotkey", target={}, params={"keys": ["enter"]}),
            Action(id="s9", type="wait", target={}, params={"seconds": 1.0}),
        ]

        for action in steps:
            if self._stop_requested:
                self.history.add(action.type, "stopped", "Stop requested by user", action_id=action.id)
                return DemoResult(ok=False, message="Stopped by user", output_path=out_path)
            result = self.executor.execute(action)
            self.history.add(action.type, "success" if result.ok else "failed", result.message, action_id=action.id)
            if not result.ok:
                return DemoResult(ok=False, message=f"Step {action.id} failed: {result.message}", output_path=out_path)

        verification = verify_file_contains(out_path, text)
        self.history.add("verify_file", "success" if verification.ok else "failed", verification.message, path=str(out_path))

        # Cleanup: try to close Notepad without saving prompt interference
        self.executor.execute(Action(id="s10", type="hotkey", target={}, params={"keys": ["alt", "f4"]}))
        self.history.add("hotkey", "success", "Requested Notepad close", action_id="s10")

        return DemoResult(ok=verification.ok, message=verification.message, output_path=out_path)
