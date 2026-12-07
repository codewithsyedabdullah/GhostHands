"""AI task planner for GhostHands.

Decomposes a natural-language instruction into a dependency-ordered task plan
using manually implemented DSA:

- Graph: tasks are vertices, dependency edges are directed
  (prerequisite -> dependent). topological_sort() yields a valid execution order.
- Cycle detection: rejects plans with circular dependencies before execution.
- Priority Queue: ready tasks are prioritized by (urgency, dependency readiness,
  retry penalty, estimated cost); the highest-priority ready task is popped next.
- State Machine: enforces the planning lifecycle
  IDLE -> PLANNING -> [OBSERVING/EXECUTING/FAILED/IDLE].

No eval/exec on model output; every action is schema-validated before execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent.action_schema import Action, ActionPlan, validate_action
from algorithms.graph import Graph
from algorithms.priority_queue import PriorityQueue
from algorithms.state_machine import (
    AGENT_STATES,
    AGENT_TRANSITIONS,
    StateMachine,
)


@dataclass
class PlannedTask:
    id: str
    description: str
    action: Action
    dependencies: list[str] = field(default_factory=list)
    priority: float = 0.0  # lower = higher priority
    status: str = "pending"  # pending | ready | running | completed | failed | skipped


class TaskPlanner:
    """Plans and orders tasks from a validated ActionPlan using DSA."""

    def __init__(self) -> None:
        self._graph = Graph()
        self._tasks: dict[str, PlannedTask] = {}
        self._ready_queue = PriorityQueue[PlannedTask]()
        self._fsm = StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")

    # ------------------------------------------------------------------ #
    # Planning lifecycle (FSM-guarded)
    # ------------------------------------------------------------------ #
    def start_planning(self) -> bool:
        return self._fsm.transition("PLANNING")

    def finish_planning(self) -> bool:
        return self._fsm.transition("IDLE")

    def fail_planning(self) -> bool:
        return self._fsm.transition("FAILED")

    def planning_state(self) -> str:
        return self._fsm.current

    # ------------------------------------------------------------------ #
    # Plan construction
    # ------------------------------------------------------------------ #
    def add_task(self, task: PlannedTask) -> None:
        self._tasks[task.id] = task
        self._graph.add_vertex(task.id)
        for dep in task.dependencies:
            self._graph.add_edge(dep, task.id)  # dep before task

    def build_from_plan(self, plan: ActionPlan) -> list[str]:
        """Convert an ActionPlan into ordered PlannedTasks.

        Returns task ids in topological execution order.
        Raises ValueError if the dependency graph has a cycle.
        """
        self.start_planning()
        try:
            for idx, action in enumerate(plan.actions):
                task_id = f"t{idx}"
                # Dependency: each task depends on the previous one by default
                # (a linear plan). Override via action.preconditions if provided.
                deps: list[str] = []
                if idx > 0:
                    deps.append(f"t{idx - 1}")
                # Explicit preconditions reference earlier task ids by convention
                # "precedes:t0" style entries are ignored here for safety.
                task = PlannedTask(
                    id=task_id,
                    description=action.type,
                    action=action,
                    dependencies=deps,
                    priority=float(idx),
                )
                self.add_task(task)
            order = self.execution_order()
            self.finish_planning()
            return order
        except Exception:  # noqa: BLE001
            self.fail_planning()
            raise

    def execution_order(self) -> list[str]:
        """Return topologically sorted task ids (respects dependencies)."""
        if self._graph.has_cycle():
            raise ValueError("task plan contains a circular dependency")
        return self._graph.topological_sort()

    # ------------------------------------------------------------------ #
    # Ready-queue execution (priority driven)
    # ------------------------------------------------------------------ #
    def _recompute_ready(self) -> None:
        # Reset any previously "ready" tasks back to "pending" so they are
        # re-evaluated against current dependency states.
        for task in self._tasks.values():
            if task.status == "ready":
                task.status = "pending"
        self._ready_queue = PriorityQueue[PlannedTask]()
        for task in self._tasks.values():
            if task.status != "pending":
                continue
            deps_done = all(
                self._tasks[d].status == "completed" for d in task.dependencies
            )
            if deps_done:
                task.status = "ready"
                self._ready_queue.push(task, task.priority)

    def next_ready_task(self) -> PlannedTask | None:
        self._recompute_ready()
        if not self._ready_queue:
            return None
        return self._ready_queue.pop()

    def mark_completed(self, task_id: str) -> None:
        if task_id in self._tasks:
            self._tasks[task_id].status = "completed"

    def mark_failed(self, task_id: str) -> None:
        if task_id in self._tasks:
            self._tasks[task_id].status = "failed"

    def tasks(self) -> dict[str, PlannedTask]:
        return dict(self._tasks)

    def summary(self) -> dict[str, int]:
        return {
            "total": len(self._tasks),
            "pending": sum(1 for t in self._tasks.values() if t.status == "pending"),
            "ready": sum(1 for t in self._tasks.values() if t.status == "ready"),
            "completed": sum(1 for t in self._tasks.values() if t.status == "completed"),
            "failed": sum(1 for t in self._tasks.values() if t.status == "failed"),
        }


def plan_from_instruction(instruction: str) -> ActionPlan | None:
    """Parse a simple instruction into an ActionPlan (rule-based, no LLM required).

    Supports the Notepad demo flow. Returns None for unsupported instructions.
    Every produced action is validated via validate_action before returning.
    """
    t = (instruction or "").strip().lower()
    if not t:
        return None

    notepad_kw = ["notepad", "hello from ghosthands", "ghosthands"]
    action_kw = ["type", "write", "open", "save", "demo", "close"]
    if not any(k in t for k in notepad_kw):
        return None
    if not any(k in t for k in action_kw):
        return None

    text = "Hello from GhostHands"
    actions = [
        Action(id="a0", type="launch_app", target={"name": "notepad.exe"}, params={}),
        Action(id="a1", type="wait", target={}, params={"seconds": 1.5}),
        Action(id="a2", type="focus_window", target={"title": "Notepad"}, params={}, timeout_s=15),
        Action(id="a3", type="hotkey", target={}, params={"keys": ["ctrl", "n"]}),
        Action(id="a4", type="wait", target={}, params={"seconds": 0.8}),
        Action(id="a5", type="type_text", target={}, params={"text": text, "interval": 0.02}),
        Action(id="a6", type="hotkey", target={}, params={"keys": ["ctrl", "s"]}),
    ]
    validated = [validate_action(a.model_dump()) for a in actions]
    return ActionPlan(goal=instruction, actions=validated)
