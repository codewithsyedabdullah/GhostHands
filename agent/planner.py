"""AI task planner for GhostHands (Teammate A).

Decomposes instructions into action plans using Graph, Priority Queue,
and State Machine DSA primitives.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from agent.action_schema import Action, ActionPlan, validate_action
from algorithms.graph import Graph
from algorithms.priority_queue import PriorityQueue
from algorithms.state_machine import AGENT_STATES, AGENT_TRANSITIONS, StateMachine


@dataclass
class PlannedTask:
    id: str
    description: str
    action: Action
    dependencies: list[str] = field(default_factory=list)
    priority: float = 0.0
    status: str = "pending"


class TaskPlanner:
    def __init__(self) -> None:
        self._graph = Graph()
        self._tasks: dict[str, PlannedTask] = {}
        self._ready_queue = PriorityQueue[PlannedTask]()
        self._fsm = StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")

    def start_planning(self) -> bool:
        return self._fsm.transition("PLANNING")

    def finish_planning(self) -> bool:
        return self._fsm.transition("IDLE")

    def fail_planning(self) -> bool:
        return self._fsm.transition("FAILED")

    def planning_state(self) -> str:
        return self._fsm.current

    def add_task(self, task: PlannedTask) -> None:
        self._tasks[task.id] = task
        self._graph.add_vertex(task.id)
        for dep in task.dependencies:
            self._graph.add_vertex(dep)
            self._graph.add_edge(dep, task.id)

    def build_from_plan(self, plan: ActionPlan) -> list[str]:
        self.start_planning()
        try:
            for idx, action in enumerate(plan.actions):
                task_id = f"t{idx}"
                deps: list[str] = []
                if idx > 0:
                    deps.append(f"t{idx - 1}")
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
        except Exception:
            self.fail_planning()
            raise

    def execution_order(self) -> list[str]:
        if self._graph.has_cycle():
            raise ValueError("task plan contains a circular dependency")
        return self._graph.topological_sort()

    def _recompute_ready(self) -> None:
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


DEFAULT_DEMO_TEXT = "Hello from GhostHands"
DEFAULT_SAVE_NAME = "ghosthands_demo.txt"

_QUOTE_PAIRS = (('"', '"'), ("'", "'"), ("\u201c", "\u201d"), ("\u2018", "\u2019"))


def extract_quoted_text(instruction: str, default: str = DEFAULT_DEMO_TEXT) -> str:
    """Return the first quoted phrase in the instruction, or `default`.

    "Open Notepad, type 'Hello world', save it" -> "Hello world"
    """
    text = instruction or ""
    best: tuple[int, str] | None = None
    for open_q, close_q in _QUOTE_PAIRS:
        start = text.find(open_q)
        while start != -1:
            # An apostrophe inside a word (don't) is not an opening quote.
            if open_q == "'" and start > 0 and text[start - 1].isalnum():
                start = text.find(open_q, start + 1)
                continue
            end = text.find(close_q, start + 1)
            while end != -1 and close_q == "'" and end + 1 < len(text) and text[end + 1].isalnum():
                end = text.find(close_q, end + 1)
            if end != -1:
                phrase = text[start + 1 : end].strip()
                if phrase and (best is None or start < best[0]):
                    best = (start, phrase)
            break
    return best[1] if best else default


def build_notepad_plan(
    text: str = DEFAULT_DEMO_TEXT,
    save_path: Path | str | None = None,
    goal: str | None = None,
) -> ActionPlan:
    """Plan for the Phase 1 demo: open Notepad, type text, save to `save_path`.

    The plan ends after the save dialog is confirmed; the orchestrator then
    verifies the file on disk (the agent never assumes the save worked).
    """
    actions = [
        Action(id="a0", type="launch_app", target={"name": "notepad.exe"}),
        Action(id="a1", type="wait", params={"seconds": 1.5}),
        Action(id="a2", type="focus_window", target={"title": "Notepad"}, timeout_s=15),
        Action(id="a3", type="hotkey", params={"keys": ["ctrl", "n"]}),
        Action(id="a4", type="wait", params={"seconds": 0.8}),
        Action(id="a5", type="type_text", params={"text": text, "interval": 0.02}),
    ]
    if save_path is not None:
        actions += [
            Action(id="a6", type="hotkey", params={"keys": ["ctrl", "s"]}),
            Action(id="a7", type="wait", params={"seconds": 1.5}),
            Action(id="a8", type="type_text", params={"text": str(save_path), "interval": 0.01}),
            Action(id="a9", type="hotkey", params={"keys": ["enter"]}),
            Action(id="a10", type="wait", params={"seconds": 1.0}),
        ]
    validated = [validate_action(a.model_dump()) for a in actions]
    return ActionPlan(goal=goal or f"Open Notepad and write {text!r}", actions=validated)


def plan_from_instruction(instruction: str, save_path: Path | str | None = None) -> ActionPlan | None:
    """Offline rule-based planner (used when no LLM is configured)."""
    t = (instruction or "").strip().lower()
    if not t:
        return None

    notepad_kw = ["notepad", "hello from ghosthands", "ghosthands"]
    action_kw = ["type", "write", "open", "save", "demo", "close"]
    if not any(k in t for k in notepad_kw):
        return None
    if not any(k in t for k in action_kw):
        return None

    text = extract_quoted_text(instruction)
    return build_notepad_plan(text, save_path, goal=instruction)
