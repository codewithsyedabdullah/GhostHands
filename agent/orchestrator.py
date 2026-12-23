"""Minimal orchestrator for Phase 1 demo flow."""

from __future__ import annotations

import time
from collections.abc import Callable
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
        self._paused = False

    def request_stop(self) -> None:
        self._stop_requested = True

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def _wait_if_paused(self) -> bool:
        while self._paused and not self._stop_requested:
            time.sleep(0.2)
        return self._stop_requested

    def run_notepad_demo(
        self,
        text: str = "Hello from GhostHands",
        on_step: Callable[[str], None] | None = None,
    ) -> DemoResult:
        """Phase 1 demo: open Notepad, type, save, verify."""
        self._stop_requested = False
        self._paused = False
        ensure_runtime_dirs()
        out_path = RUNS_DIR / "ghosthands_demo.txt"
        if out_path.exists():
            try:
                out_path.unlink()
            except Exception:
                pass

        steps = [
            Action(id="s1", type="launch_app", target={"name": "notepad.exe"}, params={}),
            Action(id="s2", type="wait", target={}, params={"seconds": 1.8}),
            Action(id="s3", type="focus_window", target={"title": "Notepad"}, params={}, timeout_s=10),
            Action(id="s4", type="wait", target={}, params={"seconds": 0.4}),
            # Ensure a fresh document (avoids typing into an existing/recovered file)
            Action(id="s5", type="hotkey", target={}, params={"keys": ["ctrl", "n"]}),
            Action(id="s6", type="wait", target={}, params={"seconds": 0.8}),
            Action(id="s7", type="type_text", target={}, params={"text": text, "interval": 0.02}),
            Action(id="s8", type="wait", target={}, params={"seconds": 0.3}),
            # Open Save As dialog (works for new untitled docs in classic/Win11 Notepad)
            Action(id="s9", type="hotkey", target={}, params={"keys": ["ctrl", "s"]}),
            Action(id="s10", type="wait", target={}, params={"seconds": 1.5}),
            # Select existing filename text then type full path
            Action(id="s11", type="hotkey", target={}, params={"keys": ["ctrl", "a"]}),
            Action(id="s12", type="type_text", target={}, params={"text": str(out_path), "interval": 0.01}),
            Action(id="s13", type="wait", target={}, params={"seconds": 0.3}),
            Action(id="s14", type="hotkey", target={}, params={"keys": ["enter"]}),
            Action(id="s15", type="wait", target={}, params={"seconds": 0.8}),
            # If overwrite confirmation appears, confirm (safe because we target our own demo file)
            Action(id="s16", type="hotkey", target={}, params={"keys": ["alt", "y"]}),
            Action(id="s17", type="wait", target={}, params={"seconds": 1.2}),
        ]

        for action in steps:
            if self._stop_requested or self._wait_if_paused():
                self.history.add(action.type, "stopped", "Stop requested by user", action_id=action.id)
                if on_step:
                    on_step(f"Stopped at {action.id}")
                return DemoResult(ok=False, message="Stopped by user", output_path=out_path)

            if on_step:
                on_step(f"Running {action.id}: {action.type}")
            result = self.executor.execute(action)
            self.history.add(
                action.type,
                "success" if result.ok else "failed",
                result.message,
                action_id=action.id,
            )
            if not result.ok:
                # Focus may fail on some systems but Notepad can still be foreground.
                if action.type == "focus_window":
                    if on_step:
                        on_step("Focus window failed, continuing")
                    continue
                return DemoResult(ok=False, message=f"Step {action.id} failed: {result.message}", output_path=out_path)

        # Fallback for environments where first save flow behaved differently.
        if not out_path.exists():
            if on_step:
                on_step("Fallback: retrying Save As flow")
            fallback = [
                Action(id="f1", type="hotkey", target={}, params={"keys": ["ctrl", "shift", "s"]}),
                Action(id="f2", type="wait", target={}, params={"seconds": 1.2}),
                Action(id="f3", type="hotkey", target={}, params={"keys": ["ctrl", "a"]}),
                Action(id="f4", type="type_text", target={}, params={"text": str(out_path), "interval": 0.01}),
                Action(id="f5", type="hotkey", target={}, params={"keys": ["enter"]}),
                Action(id="f6", type="wait", target={}, params={"seconds": 0.8}),
                Action(id="f7", type="hotkey", target={}, params={"keys": ["alt", "y"]}),
                Action(id="f8", type="wait", target={}, params={"seconds": 1.0}),
            ]
            for action in fallback:
                if self._stop_requested:
                    return DemoResult(ok=False, message="Stopped by user", output_path=out_path)
                result = self.executor.execute(action)
                self.history.add(action.type, "success" if result.ok else "failed", result.message, action_id=action.id)

        verification = verify_file_contains(out_path, text)
        self.history.add("verify_file", "success" if verification.ok else "failed", verification.message, path=str(out_path))

        # Cleanup: close Notepad. If save prompt appears due to timing, do not overwrite unexpectedly.
        close = self.executor.execute(Action(id="s18", type="hotkey", target={}, params={"keys": ["alt", "f4"]}))
        self.history.add("hotkey", "success" if close.ok else "failed", "Requested Notepad close", action_id="s18")
        time.sleep(0.5)
        # If "Do you want to save changes" prompt appears, choose Don't Save (Alt+N) for classic dialogs;
        # on Win11 this may vary, but file is already verified.
        self.executor.execute(Action(id="s19", type="hotkey", target={}, params={"keys": ["alt", "n"]}))
        self.history.add("hotkey", "success", "Dismissed save prompt if present", action_id="s19")

        return DemoResult(ok=verification.ok, message=verification.message, output_path=out_path)
