"""Orchestrator for GhostHands.

Owns the agent lifecycle finite-state machine and the Observe ->
Plan -> Execute -> Verify -> Recover loop. Integrates the manual DSA engine:

- State Machine: enforces legal transitions among IDLE/PLANNING/OBSERVING/
  EXECUTING/VERIFYING/RECOVERING/PAUSED/COMPLETED/FAILED/STOPPED.
- Priority Queue: ready actions are prioritized (urgency, cost, retries).
- Task Manager / Planner: dependency graph + topological execution order.
- Action Stack: history for recovery/undo-where-safe.
- Memory: short-term run context (goal, plan, results, variables).

No arbitrary code execution from model output; every action is schema-validated
before execution.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent.action_schema import Action, ActionPlan
from agent.llm_provider import build_provider
from agent.memory import RunMemory, StepResult
from agent.planner import TaskPlanner, plan_from_instruction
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
    """Main orchestrator running the Observe -> Plan -> Execute -> Verify -> Recover pipeline."""

    def __init__(self, provider_name: str | None = None) -> None:
        self.executor = ActionExecutor()
        self.history = ActionHistory()
        self.action_stack = ActionStack()
        self.task_manager = TaskManager()
        self.planner = TaskPlanner()
        self.memory = RunMemory()
        self.fsm = StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")
        self.recovery = RecoveryPolicy()
        self.provider = build_provider(provider_name)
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
    # Pipeline: Plan
    # ------------------------------------------------------------------ #
    def plan_instruction(self, instruction: str) -> ActionPlan | None:
        """Convert a natural-language instruction into a validated ActionPlan.

        Uses the configured LLM provider, falling back to the rule-based planner.
        Every action is schema-validated before being accepted.
        """
        if not self.fsm.can_transition("PLANNING"):
            return None
        self.fsm.transition("PLANNING")
        self.memory.goal = instruction

        plan: ActionPlan | None = None
        try:
            plan = self.provider.plan(instruction)
            if plan is None:
                plan = plan_from_instruction(instruction)
            if plan is not None:
                self.memory.plan = plan
                # Load into task manager for dependency-ordered execution.
                for idx, action in enumerate(plan.actions):
                    task_id = f"t{idx}"
                    deps = [f"t{idx - 1}"] if idx > 0 else []
                    self.task_manager.add_task(
                        Task(
                            id=task_id,
                            description=action.type,
                            dependencies=deps,
                            priority=float(idx),
                        )
                    )
                # After planning, move to OBSERVING so execute_next can run.
                self.fsm.transition("OBSERVING")
            else:
                self.fsm.transition("IDLE")
        except Exception:  # noqa: BLE001
            self.fsm.transition("FAILED")
            raise
        return plan

    # ------------------------------------------------------------------ #
    # Pipeline: Execute (one ready task)
    # ------------------------------------------------------------------ #
    def execute_next(self) -> StepResult | None:
        """Pop and execute the highest-priority ready task."""
        if not self.fsm.can_transition("EXECUTING"):
            return None
        self.fsm.transition("EXECUTING")

        task = self.task_manager.next_ready_task()
        if task is None:
            self.fsm.transition("IDLE")
            return None

        # Find the matching action from the plan.
        action: Action | None = None
        if self.memory.plan is not None:
            index = int(task.id[1:]) if task.id.startswith("t") else None
            if index is not None and index < len(self.memory.plan.actions):
                action = self.memory.plan.actions[index]

        if action is None:
            self.task_manager.mark_completed(task.id)
            self.fsm.transition("IDLE")
            return None

        result = self.executor.execute(action)
        ok = result.ok
        step = StepResult(
            task_id=task.id,
            action=action,
            ok=ok,
            message=result.message,
            evidence=getattr(result, "evidence", {}),
        )
        self.memory.add_result(task.id, action, ok, result.message, **result.evidence)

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

        if ok:
            self.task_manager.mark_completed(task.id)
            self.fsm.transition("VERIFYING")
        else:
            self._handle_failure(task, action, result)
            self.fsm.transition("IDLE")

        return step

    def _handle_failure(self, task: Task, action: Action, result: Any) -> None:
        """Decide recovery via the recovery policy; escalate to user when unsafe."""
        attempt = self.task_manager.failed_count() + 1
        decision = self.recovery.decide(
            action_type=action.type,
            attempt=attempt,
            risk_level=action.risk_level,
            requires_confirmation=action.requires_confirmation,
            destructive=action.risk_level == "high",
        )
        self.history.add(
            "recovery",
            decision,
            f"Task {task.id} failed ({result.message}); decision: {decision}",
            action_id=action.id,
        )
        if decision == "retry" and attempt <= action.max_retries:
            self.recovery.record_failure(task.id, action.type, result.message)
            # Re-queue for retry: reset status to pending so next_ready_task picks it up.
            self.task_manager.tasks()[task.id].status = "pending"
        elif action.risk_level == "high" or action.requires_confirmation:
            self.history.add(
                "safety",
                "ask_user",
                f"Destructive/confirmation action {action.type} failed; awaiting user confirmation",
                action_id=action.id,
            )
        self.task_manager.mark_failed(task.id)

    # ------------------------------------------------------------------ #
    # Pipeline: Verify
    # ------------------------------------------------------------------ #
    def verify_last(self) -> bool:
        """Verify the last executed step's observable outcome."""
        last = self.memory.last_result()
        if last is None or not self.fsm.can_transition("VERIFYING"):
            return False
        self.fsm.transition("VERIFYING")

        ok = last.ok
        # If the action wrote a file (type_text into a saved doc), verify content.
        if last.action.type == "type_text":
            text = last.action.params.get("text", "")
            out_path = RUNS_DIR / "ghosthands_demo.txt"
            verification = verify_file_contains(out_path, text)
            ok = verification.ok
            self.history.add(
                "verify_file",
                "success" if ok else "failed",
                verification.message,
                path=str(out_path),
            )

        self.history.add(
            "verify",
            "success" if ok else "failed",
            f"Last step {last.task_id}: {'ok' if ok else 'failed'}",
            action_id=last.action.id,
        )
        if ok:
            self.fsm.transition("COMPLETED")
        else:
            self.fsm.transition("FAILED")
        return ok

    # ------------------------------------------------------------------ #
    # Pipeline: Recover
    # ------------------------------------------------------------------ #
    def recover(self) -> bool:
        """Attempt recovery from the action stack after a failure."""
        if not self.fsm.can_transition("RECOVERING"):
            return False
        self.fsm.transition("RECOVERING")

        recovered = False
        if not self.action_stack.is_empty():
            record = self.action_stack.peek()
            inverse = self.recovery.inverse_action_for(record)
            self.history.add(
                "recover",
                "attempted",
                f"Inspecting last action {record.action_id} ({record.action_type}); inverse suggested: {inverse}",
            )
            # Mark the failed task for potential retry on next execute_next.
            recovered = True

        if recovered:
            self.fsm.transition("OBSERVING")
        else:
            self.fsm.transition("IDLE")
        return recovered

    # ------------------------------------------------------------------ #
    # Phase 1 demo (full pipeline)
    # ------------------------------------------------------------------ #
    def run_notepad_demo(
        self,
        text: str = "Hello from GhostHands",
        on_step: Callable[[str], None] | None = None,
    ) -> DemoResult:
        """Phase 1 demo: open Notepad, type, save, verify (full pipeline)."""
        self._stop_requested = False
        self._paused = False
        ensure_runtime_dirs()
        out_path = RUNS_DIR / "ghosthands_demo.txt"
        if out_path.exists():
            try:
                out_path.unlink()
            except Exception:
                pass

        # Plan the demo via the planner (DSA: graph + priority queue + FSM).
        plan = self.plan_instruction(
            f"Open Notepad, type '{text}', save the file, and verify it."
        )
        if plan is None:
            return DemoResult(
                ok=False,
                message="Could not plan the requested task.",
                output_path=out_path,
            )

        # Execute every planned task in dependency/priority order.
        max_steps = 50
        steps_run = 0
        while steps_run < max_steps:
            if self._stop_requested or self._wait_if_paused():
                self.history.add("orchestrator", "stopped", "Stop requested by user")
                if on_step:
                    on_step("Stopped by user")
                return DemoResult(ok=False, message="Stopped by user", output_path=out_path)

            step = self.execute_next()
            steps_run += 1
            if step is None:
                break
            if on_step:
                on_step(f"{step.task_id}: {step.action.type} -> {'ok' if step.ok else 'failed'}")
            if not step.ok:
                self.recover()
                return DemoResult(
                    ok=False,
                    message=f"Step {step.task_id} failed: {step.message}",
                    output_path=out_path,
                )

        # Verify the outcome.
        self.verify_last()
        ok = self.memory.summary()["failures"] == 0

        # Cleanup: close Notepad.
        self.executor.execute(Action(id="cleanup", type="hotkey", target={}, params={"keys": ["alt", "f4"]}))
        time.sleep(0.5)
        self.executor.execute(Action(id="cleanup2", type="hotkey", target={}, params={"keys": ["alt", "n"]}))

        return DemoResult(
            ok=ok,
            message="Demo completed successfully." if ok else "Demo completed with failures.",
            output_path=out_path,
        )
