"""Orchestrator for GhostHands.

Owns the agent lifecycle finite-state machine and the Observe ->
 Plan ->
Execute -> Verify -> Recover loop. Integrates the manual DSA engine:

- State Machine: enforces legal transitions among IDLE/PLANNING/OBSERVING/
  EXECUTING/VERIFYING/RECOVERING/PAUSED/COMPLETED/FAILED/STOPPED.
- Priority Queue: ready actions are prioritized (urgency, cost, retries).
- Task Manager: dependency graph + topological execution order.
- Action Stack: history for recovery/undo-where-safe.

No arbitrary code execution from model output; every action is schema-validated
before execution.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from agent.action_schema import Action
from agent.task_manager import Task, TaskManager
from algorithms.action_stack import ActionRecord, ActionStack
from algorithms.state_machine import AGENT_STATES, AGENT_TRANSITIONS, StateMachine
from config import RUNS_DIR, ensure_runtime_dirs
from execution.action_executor import ActionExecutor
from storage.history import ActionHistory
from verification.recovery import RecoveryPolicy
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
        self.action_stack = ActionStack()
        self.task_manager = TaskManager()
        self.fsm = StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")
        self.recovery = RecoveryPolicy()
        self._stop_requested = False
        self._paused = False

    # ------------------------------------------------------------------ #
    # Lifecycle control
    # ------------------------------------------------------------------ #
    def request_stop(self) -> None:
        self._stop_requested = True

    def pause(self) -> None:
        if self.fsm.can_transition("PAUSED"):
            self.fsm.transition("PAUSED")
            self._paused = True

    def resume(self) -> None:
        self._paused = False
        if self.fsm.current == "PAUSED":
            self.fsm.transition("EXECUTING")

    def _wait_if_paused(self) -> bool:
        while self._paused and not self._stop_requested:
            time.sleep(0.2)
        return self._stop_requested

    # ------------------------------------------------------------------ #
    # Phase 1 demo (real automation)
    # ------------------------------------------------------------------ #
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

        # Build a dependency graph of demo steps and execute in topo order.
        steps = [
            Task(id="s1", description="launch notepad", dependencies=[], priority=0.0),
            Task(id="s2", description="wait for window", dependencies=["s1"], priority=0.1),
            Task(id="s3", description="focus notepad", dependencies=["s2"], priority=0.2),
            Task(id="s4", description="new document", dependencies=["s3"], priority=0.3),
            Task(id="s5", description="type text", dependencies=["s4"], priority=0.4),
            Task(id="s6", description="save as", dependencies=["s5"], priority=0.5),
            Task(id="s7", description="verify file", dependencies=["s6"], priority=0.6),
        ]
        for t in steps:
            self.task_manager.add_task(t)

        action_map = {
            "s1": Action(id="s1", type="launch_app", target={"name": "notepad.exe"}, params={}),
            "s2": Action(id="s2", type="wait", target={}, params={"seconds": 1.8}),
            "s3": Action(id="s3", type="focus_window", target={"title": "Notepad"}, params={}, timeout_s=10),
            "s4": Action(id="s4", type="hotkey", target={}, params={"keys": ["ctrl", "n"]}),
            "s5": Action(id="s5", type="wait", target={}, params={"seconds": 0.8}),
            "s6": Action(id="s6", type="type_text", target={}, params={"text": text, "interval": 0.02}),
            "s7": Action(id="s7", type="hotkey", target={}, params={"keys": ["ctrl", "s"]}),
        }

        # Execute ready tasks in priority order respecting dependencies.
        executed = set()
        while True:
            if self._stop_requested or self._wait_if_paused():
                self.history.add("orchestrator", "stopped", "Stop requested by user")
                if on_step:
                    on_step("Stopped by user")
                return DemoResult(ok=False, message="Stopped by user", output_path=out_path)

            task = self.task_manager.next_ready_task()
            if task is None:
                break

            action = action_map.get(task.id)
            if action is None:
                self.task_manager.mark_completed(task.id)
                continue

            if on_step:
                on_step(f"Running {task.id}: {task.description}")
            result = self.executor.execute(action)
            ok = result.ok
            self.history.add(
                action.type,
                "success" if ok else "failed",
                result.message,
                action_id=action.id,
            )
            self.action_stack.push(
                ActionRecord(
                    action_id=action.id,
                    action_type=action.type,
                    status="success" if ok else "failed",
                    message=result.message,
                )
            )
            executed.add(task.id)
            if ok:
                self.task_manager.mark_completed(task.id)
            else:
                self.task_manager.mark_failed(task.id)
                if action.type == "focus_window":
                    if on_step:
                        on_step("Focus window failed, continuing")
                    self.task_manager.mark_completed(task.id)
                else:
                    return DemoResult(
                        ok=False, message=f"Step {task.id} failed: {result.message}", output_path=out_path
                    )

        # Fallback save flow if the file wasn't created.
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
                self.action_stack.push(
                    ActionRecord(
                        action_id=action.id,
                        action_type=action.type,
                        status="success" if result.ok else "failed",
                        message=result.message,
                    )
                )

        verification = verify_file_contains(out_path, text)
        self.history.add("verify_file", "success" if verification.ok else "failed", verification.message, path=str(out_path))
        self.action_stack.push(
            ActionRecord(
                action_id="verify",
                action_type="verify_file",
                status="success" if verification.ok else "failed",
                message=verification.message,
            )
        )

        # Cleanup: close Notepad.
        close = self.executor.execute(Action(id="s18", type="hotkey", target={}, params={"keys": ["alt", "f4"]}))
        self.history.add("hotkey", "success" if close.ok else "failed", "Requested Notepad close", action_id="s18")
        time.sleep(0.5)
        self.executor.execute(Action(id="s19", type="hotkey", target={}, params={"keys": ["alt", "n"]}))
        self.history.add("hotkey", "success", "Dismissed save prompt if present", action_id="s19")

        return DemoResult(ok=verification.ok, message=verification.message, output_path=out_path)
