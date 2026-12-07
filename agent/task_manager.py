"""Task manager for GhostHands.

Owns the task dependency graph and produces a valid execution order.
Uses the manual Graph (adjacency list) for dependencies and topological sort,
and a manual Priority Queue (binary heap) to prioritize ready tasks.

Real DSA use:
    - Graph: tasks are vertices, dependency edges are directed.
      topological_sort() emits tasks in dependency order.
    - Cycle detection prevents deadlock plans.
    - Priority Queue: ready tasks are pushed with a priority score
      (urgency, dependency readiness, retry penalty, estimated cost); the
      highest-priority ready task is popped next.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from algorithms.graph import Graph
from algorithms.priority_queue import PriorityQueue


@dataclass
class Task:
    id: str
    description: str
    dependencies: list[str] = field(default_factory=list)
    priority: float = 0.0  # lower = higher priority
    status: str = "pending"  # pending | ready | running | completed | failed | skipped


class TaskManager:
    """Manages planned tasks, their dependencies, and execution readiness."""

    def __init__(self) -> None:
        self._graph = Graph()
        self._tasks: dict[str, Task] = {}
        self._ready_queue = PriorityQueue[Task]()

    def add_task(self, task: Task) -> None:
        """Register a task and its dependency edges."""
        self._tasks[task.id] = task
        self._graph.add_vertex(task.id)
        for dep in task.dependencies:
            self._graph.add_edge(dep, task.id)  # dep must complete before task

    def _recompute_ready(self) -> None:
        """Repopulate the ready queue from pending tasks whose deps are done."""
        # Clear and rebuild the heap (simple, correct for small task sets).
        self._ready_queue = PriorityQueue[Task]()
        for task in self._tasks.values():
            if task.status != "pending":
                continue
            deps_done = all(
                self._tasks[d].status == "completed" for d in task.dependencies
            )
            if deps_done:
                task.status = "ready"
                self._ready_queue.push(task, task.priority)

    def next_ready_task(self) -> Task | None:
        """Pop the highest-priority ready task. Recomputes readiness first."""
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

    def execution_order(self) -> list[str]:
        """Return a topologically sorted execution order (respects dependencies).

        Raises ValueError if the dependency graph has a cycle.
        """
        if self._graph.has_cycle():
            raise ValueError("task dependency graph contains a cycle")
        return self._graph.topological_sort()

    def tasks(self) -> dict[str, Task]:
        return dict(self._tasks)

    def pending_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == "pending")

    def ready_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == "ready")

    def completed_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == "completed")

    def failed_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == "failed")
