"""Orchestrator for GhostHands (Teammate A).

Pipeline: Observe -> Plan -> Execute -> Verify -> Recover
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.action_schema import Action, ActionPlan, validate_action
from agent.llm_provider import build_provider
from agent.memory import RunMemory, StepResult
from agent.planner import DEFAULT_SAVE_NAME, build_notepad_plan
from agent.skills import SkillResult, parse_skills
from agent.task_manager import Task, TaskManager
from algorithms.action_stack import ActionRecord, ActionStack
from algorithms.state_machine import AGENT_STATES, AGENT_TRANSITIONS, StateMachine
from config import CONFIG, RUNS_DIR, ensure_runtime_dirs
from execution.action_executor import ActionExecutor
from storage.history import ActionHistory
from verification.recovery import RecoveryPolicy
from verification.verifier import wait_for_file_contains


@dataclass
class DemoResult:
    ok: bool
    message: str
    output_path: Path | None = None
    reply: str = ""


@dataclass
class AutonomousResult:
    ok: bool
    message: str
    steps: int
    done: bool
    reply: str = ""
    trace: list[dict] = field(default_factory=list)


class GhostHandsOrchestrator:
    def __init__(self, provider_name: str | None = None) -> None:
        self.executor = ActionExecutor()
        self.history = ActionHistory()
        self.recovery = RecoveryPolicy()
        self.provider = build_provider(provider_name)
        self.verify_timeout_s = 8.0
        self._stop_requested = False
        self._paused = False
        self._reset_run_state()

    # ------------------------------------------------------------------ state
    def _reset_run_state(self) -> None:
        """Fresh per-run state so one orchestrator can run several tasks."""
        self._stop_screen_watcher()
        self.action_stack = ActionStack()
        self.task_manager = TaskManager()
        self.memory = RunMemory()
        self.fsm = StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")
        self.recovery = RecoveryPolicy(
            max_retries=self.recovery.max_retries,
            retry_backoff_seconds=self.recovery.retry_backoff_seconds,
        )

    def _begin_run(self) -> None:
        self._stop_requested = False
        self._paused = False
        self._reset_run_state()
        self._start_screen_watcher()

    def request_stop(self) -> None:
        self._stop_requested = True

    def pause(self) -> None:
        self._paused = True
        self.history.add("orchestrator", "paused", "Paused by user")

    def resume(self) -> None:
        self._paused = False
        self.history.add("orchestrator", "resumed", "Resumed by user")

    def _wait_if_paused(self) -> bool:
        """Block while paused. Returns True if a stop was requested meanwhile."""
        while self._paused and not self._stop_requested:
            time.sleep(0.2)
        return self._stop_requested

    # --------------------------------------------------------------- planning
    def load_plan(self, plan: ActionPlan) -> None:
        """Register a validated plan: one task per action, chained by dependency."""
        if not self.fsm.transition("PLANNING"):
            raise RuntimeError(f"Cannot plan while in state {self.fsm.current}")
        self.memory.goal = plan.goal
        self.memory.plan = plan
        for idx, action in enumerate(plan.actions):
            self.task_manager.add_task(
                Task(
                    id=f"t{idx}",
                    description=action.type,
                    dependencies=[f"t{idx - 1}"] if idx > 0 else [],
                    priority=float(idx),
                )
            )
        # Fails loudly on a circular dependency instead of hanging later.
        self.task_manager.execution_order()
        self.fsm.transition("OBSERVING")

    def plan_instruction(self, instruction: str) -> tuple[ActionPlan | None, SkillResult | None, str]:
        """Understand an instruction. Returns (plan, skill, source).

        source is "skill" (offline), "llm" (API) or "" (not understood).
        Offline skills are tried first so common commands work with no API key.
        """
        self._begin_run()
        parsed = parse_skills(instruction, RUNS_DIR)
        if parsed is not None:
            skill, plan = parsed
            if plan is not None:
                self.load_plan(plan)
            return plan, skill, "skill"
        plan = self.provider.plan(instruction)
        if plan is not None:
            self.load_plan(plan)
            return plan, None, "llm"
        return None, None, ""

    # -------------------------------------------------------------- execution
    def execute_next(self) -> StepResult | None:
        task = self.task_manager.next_ready_task()
        if task is None:
            return None  # nothing left; state stays VERIFYING so we can verify

        action: Action | None = None
        if self.memory.plan is not None and task.id.startswith("t"):
            index = int(task.id[1:])
            if index < len(self.memory.plan.actions):
                action = self.memory.plan.actions[index]
        if action is None:
            self.task_manager.mark_completed(task.id)
            return None

        self.fsm.transition("EXECUTING")
        result = self.executor.execute(action)
        ok = bool(result.ok)
        evidence = getattr(result, "evidence", {}) or {}
        self.memory.add_result(task.id, action, ok, result.message, **evidence)
        self.history.add(
            action.type, "success" if ok else "failed", result.message, action_id=action.id
        )
        self.action_stack.push(
            ActionRecord(
                action_id=action.id,
                action_type=action.type,
                status="success" if ok else "failed",
                message=result.message,
            )
        )

        retrying = False
        if ok:
            self.recovery.clear_retry_record(task.id)
            self.task_manager.mark_completed(task.id)
            self.fsm.transition("VERIFYING")
        else:
            self.fsm.transition("RECOVERING")
            retrying = self._handle_failure(task, action, result)
            self.fsm.transition("OBSERVING" if retrying else "FAILED")

        return StepResult(
            task_id=task.id,
            action=action,
            ok=ok,
            message=result.message,
            evidence=dict(evidence),
            retrying=retrying,
        )

    def _handle_failure(self, task: Task, action: Action, result: Any) -> bool:
        """Decide what to do after a failed action. Returns True if it will be retried."""
        record = self.recovery.record_failure(task.id, action.type, result.message)
        decision = self.recovery.decide(
            action_type=action.type,
            attempt=record.attempts,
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
        if decision == "retry" and record.attempts <= action.max_retries:
            delay = self.recovery.backoff_seconds(record.attempts)
            if delay > 0:
                time.sleep(delay)
            self.task_manager.tasks()[task.id].status = "pending"
            return True

        if action.risk_level == "high" or action.requires_confirmation:
            self.history.add(
                "safety",
                "ask_user",
                f"Destructive/confirmation action {action.type} failed",
                action_id=action.id,
            )
        self.task_manager.mark_failed(task.id)
        return False

    def _run_steps(
        self,
        on_step: Callable[[str], None] | None,
        on_progress: Callable[[int, int, Action, str], None] | None = None,
    ) -> tuple[bool, str]:
        """Run every ready task. Returns (finished_without_failure, message)."""
        max_steps = max(1, CONFIG.safety.max_actions)
        steps_run = 0
        while steps_run < max_steps:
            if self._stop_requested or self._wait_if_paused():
                self.history.add("orchestrator", "stopped", "Stop requested by user")
                self.fsm.reset("STOPPED")
                if on_step:
                    on_step("Stopped by user")
                return False, "Stopped by user"

            step = self.execute_next()
            if step is None:
                return True, "All steps executed."
            steps_run += 1
            status = "ok" if step.ok else ("retry" if step.retrying else "failed")
            if on_step:
                label = {"ok": "ok", "retry": "failed, retrying", "failed": "failed"}[status]
                on_step(f"{step.task_id}: {step.action.type} -> {label}")
            if on_progress and self.memory.plan is not None:
                on_progress(int(step.task_id[1:]), len(self.memory.plan.actions), step.action, status)
            if not step.ok and not step.retrying:
                self.recover()
                self.fsm.reset("FAILED")
                return False, f"Step {step.task_id} failed: {step.message}"

        self.history.add("safety", "limit", f"Action limit reached ({max_steps})")
        self.fsm.reset("FAILED")
        return False, f"Action limit reached ({max_steps})."

    # ----------------------------------------------------------- verification
    def verify_last(self) -> bool:
        """Generic verification: the last executed step must have succeeded."""
        last = self.memory.last_result()
        if last is None:
            return False
        if self.fsm.current != "VERIFYING" and not self.fsm.transition("VERIFYING"):
            return False
        ok = last.ok
        self.history.add(
            "verify",
            "success" if ok else "failed",
            f"Last step {last.task_id}",
            action_id=last.action.id,
        )
        self.fsm.transition("COMPLETED" if ok else "FAILED")
        return ok

    def verify_saved_file(self, path: Path, expected_text: str) -> bool:
        """Confirm on disk that the saved file contains the typed text."""
        if self.fsm.current != "VERIFYING" and not self.fsm.transition("VERIFYING"):
            return False
        verification = wait_for_file_contains(path, expected_text, timeout_s=self.verify_timeout_s)
        self.history.add(
            "verify_file",
            "success" if verification.ok else "failed",
            verification.message,
            path=str(path),
        )
        self.fsm.transition("COMPLETED" if verification.ok else "FAILED")
        return verification.ok

    def recover(self) -> bool:
        if not self.fsm.can_transition("RECOVERING"):
            return False
        self.fsm.transition("RECOVERING")

        recovered = False
        if not self.action_stack.is_empty():
            record = self.action_stack.peek()
            inverse = self.recovery.inverse_action_for(record)
            self.history.add(
                "recover", "attempted", f"Inspecting {record.action_type}; inverse: {inverse}"
            )
            recovered = True

        self.fsm.transition("OBSERVING" if recovered else "IDLE")
        return recovered


    # -------------------------------------------------------------- autonomy
    def observe(self) -> dict:
        """Snapshot the live desktop: open windows + latest OCR screen text.

        A background screen watcher keeps capturing the screen so GhostHands
        can always see what is on your screen and act on it.
        """
        observation: dict[str, Any] = {
            "step": len(self.memory.results),
            "windows": [],
            "ocr_text": "",
            "screenshot": "",
            "last_result": None,
        }
        # Use the latest live screen observation from the watcher thread.
        if self.memory.screen_observations:
            obs = self.memory.screen_observations[-1]
            observation["windows"] = obs.get("windows", [])
            observation["ocr_text"] = obs.get("ocr_text", "")
            observation["screenshot"] = obs.get("screenshot", "")
        last = self.memory.last_result()
        if last is not None:
            observation["last_result"] = {
                "task_id": last.task_id,
                "action": last.action.type,
                "ok": last.ok,
                "message": last.message,
            }
        return observation

    # -------------------------------------------------------------- screen watcher
    def _start_screen_watcher(self) -> None:
        """Start a background thread that continuously captures the screen + OCR."""
        self._screen_watch_stop = threading.Event()
        self._screen_watch_thread = threading.Thread(
            target=self._screen_watch_loop, daemon=True, name="ghosthands-screen-watcher"
        )
        self._screen_watch_thread.start()

    def _screen_watch_loop(self) -> None:
        """Capture screenshot + OCR every ~2 seconds until stopped."""
        while not self._screen_watch_stop.is_set():
            try:
                from perception.ocr import extract_text, is_ocr_available
                from perception.screen_capture import capture_screenshot

                shot = capture_screenshot(f"watch_{int(time.time())}.png")
                entry: dict[str, Any] = {
                    "ts": time.time(),
                    "screenshot": str(shot),
                    "ocr_text": "",
                    "windows": [],
                }
                if is_ocr_available():
                    ocr = extract_text(shot)
                    entry["ocr_text"] = ocr.text[:3000]
                try:
                    from perception.window_detector import get_top_windows

                    wins = get_top_windows() or []
                    entry["windows"] = [
                        {"title": w.title, "class": w.class_name, "active": w.is_active}
                        for w in wins[:25]
                    ]
                except Exception:
                    pass
                self.memory.screen_observations.append(entry)
                if len(self.memory.screen_observations) > 20:
                    self.memory.screen_observations = self.memory.screen_observations[-20:]
            except Exception:  # noqa: BLE001 - screen watching is best-effort
                pass
            self._screen_watch_stop.wait(2.0)

    def _stop_screen_watcher(self) -> None:
        """Stop the background screen watcher."""
        if getattr(self, "_screen_watch_stop", None) is not None:
            self._screen_watch_stop.set()

    def run_autonomous(
        self,
        instruction: str,
        on_step: Callable[[str], None] | None = None,
        on_plan: Callable[[ActionPlan | None, str], None] | None = None,
        on_progress: Callable[[int, int, Action, str], None] | None = None,
        confirm: Callable[[Action], bool] | None = None,
        max_steps: int | None = None,
    ) -> AutonomousResult:
        """Fully autonomous ReAct loop: Observe -> Think(decide) -> Act -> Observe ...

        One LLM call per step decides the next single action based on the live
        desktop observation, so the agent can adapt mid-task (retry, re-search,
        switch apps) instead of following a rigid pre-planned script.
        """
        self._begin_run()
        self.memory.goal = instruction
        limit = max_steps if max_steps is not None else CONFIG.safety.max_actions
        if on_plan:
            on_plan(None, "autonomous")

        self.fsm.transition("OBSERVING")
        steps = 0
        while steps < limit:
            if self._stop_requested or self._wait_if_paused():
                self.history.add("orchestrator", "stopped", "Stop requested by user")
                self.fsm.reset("STOPPED")
                if on_step:
                    on_step("Stopped by user")
                return AutonomousResult(False, "Stopped by user", steps, False, "", self.memory.trace)

            # ---- Observe
            self.fsm.transition("OBSERVING")
            observation = self.observe()

            # ---- Think (decide next single action)
            self.fsm.transition("THINKING")
            decision = self.provider.decide_next(
                instruction, observation, self.memory.trace, max_actions=limit
            )
            # If the LLM provider is unavailable or returns nothing usable,
            # fall back to the offline skill planner so the agent still acts.
            if decision is None:
                from agent.llm_provider import _offline_decide_next

                decision = _offline_decide_next(instruction, self.memory.trace, limit)
            done = bool(decision.get("done"))
            thought = str(decision.get("thought", ""))
            reply = str(decision.get("reply", ""))
            action_payload = decision.get("action")

            if done:
                self.history.add("autonomous", "completed", reply or "Goal achieved.", thought=thought)
                self.fsm.transition("COMPLETED")
                return AutonomousResult(True, reply or "Goal completed.", steps, True, reply, self.memory.trace)

            # ---- Act
            if action_payload is None:
                # No action this turn (e.g. OCR click skipped). Record it in the
                # trace so the planner advances past it, then keep looping.
                trace_entry = {
                    "step": steps + 1,
                    "thought": thought,
                    "action": None,
                    "ok": True,
                    "message": reply or "No action this turn.",
                    "observation": observation,
                }
                self.memory.trace.append(trace_entry)
                steps += 1
                if on_step:
                    on_step(f"step {steps}: skipped ({reply})")
                continue

            try:
                action = action_payload if isinstance(action_payload, Action) else validate_action(action_payload)
            except Exception as exc:
                self.history.add("autonomous", "invalid_action", f"Invalid action: {exc}")
                self.fsm.transition("OBSERVING")
                steps += 1
                if on_step:
                    on_step(f"step {steps}: invalid action skipped")
                continue

            # safety confirmation for risky actions
            risky = action.risk_level == "high" or action.requires_confirmation
            if risky and confirm is not None and not confirm(action):
                self.history.add("safety", "cancelled", f"User declined {action.type}")
                self.fsm.reset("IDLE")
                return AutonomousResult(False, "Cancelled: action not approved.", steps, False, reply, self.memory.trace)

            self.fsm.transition("ACTING")
            result = self.executor.execute(action)
            ok = bool(result.ok)
            evidence = getattr(result, "evidence", {}) or {}
            self.memory.add_result(action.id if hasattr(action, "id") else f"s{steps}", action, ok, result.message, **evidence)
            self.history.add(action.type, "success" if ok else "failed", result.message, action_id=getattr(action, "id", f"s{steps}"))
            self.action_stack.push(
                ActionRecord(
                    action_id=getattr(action, "id", f"s{steps}"),
                    action_type=action.type,
                    status="success" if ok else "failed",
                    message=result.message,
                )
            )

            trace_entry = {
                "step": steps + 1,
                "thought": thought,
                "action": action.model_dump(),
                "ok": ok,
                "message": result.message,
                "observation": observation,
            }
            self.memory.trace.append(trace_entry)

            steps += 1
            status = "ok" if ok else "failed"
            if on_step:
                on_step(f"step {steps}: {action.type} -> {status} ({result.message})")
            if on_progress:
                on_progress(steps, limit, action, status)

            if ok:
                self.fsm.transition("VERIFYING")
                # small verification: if this was the last meaningful action, consider done handled by LLM next turn
                continue
            else:
                # recovery: retry once cheaply then keep looping so LLM can adapt
                self.fsm.transition("RECOVERING")
                retry_ok = self._handle_autonomous_failure(action, result)
                self.fsm.transition("OBSERVING")
                if not retry_ok:
                    # still loop; the LLM decides what to do next based on new observation
                    continue

        self.history.add("safety", "limit", f"Autonomous action limit reached ({limit})")
        self.fsm.reset("FAILED")
        return AutonomousResult(False, f"Autonomous limit reached ({limit} steps).", steps, False, reply, self.memory.trace)

    def _handle_autonomous_failure(self, action: Action, result: Any) -> bool:
        """Record failure and retry once if cheap; return True if retried."""
        record = self.recovery.record_failure(getattr(action, "id", "s"), action.type, result.message)
        decision = self.recovery.decide(
            action_type=action.type,
            attempt=record.attempts,
            risk_level=action.risk_level,
            requires_confirmation=action.requires_confirmation,
            destructive=action.risk_level == "high",
        )
        if decision == "retry" and record.attempts <= action.max_retries:
            delay = self.recovery.backoff_seconds(record.attempts)
            if delay > 0:
                time.sleep(delay)
            retry_result = self.executor.execute(action)
            ok = bool(retry_result.ok)
            self.memory.add_result(getattr(action, "id", "s"), action, ok, retry_result.message)
            self.history.add(action.type, "success" if ok else "failed", f"retry: {retry_result.message}", action_id=getattr(action, "id", "s"))
            return ok
        return False

    # ------------------------------------------------------------------ runs
    # ------------------------------------------------------------------ runs
    def run_notepad_demo(
        self,
        text: str = "Hello from GhostHands",
        on_step: Callable[[str], None] | None = None,
    ) -> DemoResult:
        """Open Notepad, type `text`, save to runs/, verify the file, close Notepad."""
        self._begin_run()
        ensure_runtime_dirs()
        out_path = RUNS_DIR / DEFAULT_SAVE_NAME
        if out_path.exists():
            try:
                out_path.unlink()
            except OSError as exc:
                return DemoResult(False, f"Cannot overwrite old demo file: {exc}", out_path)

        plan = build_notepad_plan(
            text,
            out_path,
            goal=f"Open Notepad, type '{text}', save the file, and verify it.",
        )
        self.load_plan(plan)

        finished, message = self._run_steps(on_step)
        if not finished:
            return DemoResult(ok=False, message=message, output_path=out_path)

        verified = self.verify_saved_file(out_path, text)
        if not verified:
            # Leave Notepad open so the user can see what went wrong.
            return DemoResult(
                ok=False,
                message="Saved file could not be verified (see the activity log).",
                output_path=out_path,
            )

        self._close_notepad(out_path.name)
        return DemoResult(ok=True, message="Demo completed successfully.", output_path=out_path)

    def run_instruction(
        self,
        instruction: str,
        on_step: Callable[[str], None] | None = None,
        confirm: Callable[[ActionPlan], bool] | None = None,
        on_plan: Callable[[ActionPlan, str], None] | None = None,
        on_progress: Callable[[int, int, Action, str], None] | None = None,
    ) -> DemoResult:
        """Understand any instruction (offline skills, then LLM), execute and verify it."""
        plan, skill, source = self.plan_instruction(instruction)

        if plan is None and skill is not None:  # reply-only skill (time, date...)
            self.fsm.reset("IDLE")
            self.history.add("skill", "success", skill.reply)
            return DemoResult(True, skill.reply, reply=skill.reply)

        if plan is None:
            hint = getattr(self.provider, "last_error", "")
            msg = (
                "I did not understand that command. Try: 'open notepad and write hello', "
                "'search google for ...', 'calculate 12*7', 'take a screenshot', "
                "'open youtube'. For free-form requests, add an API key in Settings."
            )
            return DemoResult(False, f"{msg} {hint}".strip())

        if on_plan:
            on_plan(plan, source)

        risky = any(a.risk_level == "high" or a.requires_confirmation for a in plan.actions)
        llm_plan = source == "llm" and CONFIG.safety.require_confirm_destructive
        if (risky or llm_plan) and confirm is not None and not confirm(plan):
            self.fsm.reset("IDLE")
            self.history.add("safety", "cancelled", "User declined the plan")
            return DemoResult(False, "Cancelled: plan not approved.")

        finished, message = self._run_steps(on_step, on_progress)
        if not finished:
            return DemoResult(False, message)

        if skill is not None and skill.verify is not None:
            path, expected = skill.verify
            if not self.verify_saved_file(path, expected):
                return DemoResult(False, "Saved file could not be verified (see the log).", path)
            if skill.cleanup_title:
                self._close_notepad(skill.cleanup_title)
            return DemoResult(True, skill.reply or "Done.", path, reply=skill.reply)

        ok = self.verify_last()
        if not ok:
            return DemoResult(False, "Task finished but verification failed.")
        return DemoResult(True, skill.reply if skill and skill.reply else "Task completed.", reply=skill.reply if skill else "")

    def _close_notepad(self, window_title: str) -> None:
        """Close the saved demo window. Only sends Alt+F4 if that exact window has focus."""
        focus = self.executor.execute(
            Action(id="cleanup_focus", type="focus_window", target={"title": window_title}, timeout_s=5)
        )
        if not focus.ok:
            self.history.add("cleanup", "skipped", "Demo window not found; left open")
            return
        self.executor.execute(
            Action(id="cleanup_close", type="hotkey", params={"keys": ["alt", "f4"]})
        )
        self.history.add("cleanup", "success", "Closed demo Notepad window")
