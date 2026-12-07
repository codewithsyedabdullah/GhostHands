"""Task manager for GhostHands (Teammate A).

Manages task dependencies via a graph, topological execution order,
and a priority-ready queue.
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
    priority: float = 0.0
    status: str = "pending"


class TaskManager:
    def __init__(self) -> None:
        self._graph = Graph()
        self._tasks: dict[str, Task] = {}
        self._ready_queue = PriorityQueue[Task]()

    def add_task(self, task: Task) -> None:
        self._tasks[task.id] = task
        self._graph.add_vertex(task.id)
        for dep in task.dependencies:
            self._graph.add_vertex(dep)
            self._graph.add_edge(dep, task.id)

    def _recompute_ready(self) -> None:
        for task in self._tasks.values():
            if task.status == "ready":
                task.status = "pending"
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

    def failed_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == "failed")

    def execution_order(self) -> list[str]:
        if self._graph.has_cycle():
            raise ValueError("task dependency graph contains a cycle")
        return self._graph.topological_sort()

    def tasks(self) -> dict[str, Task]:
        return dict(self._tasks)

    def summary(self) -> dict[str, int]:
        return {
            "total": len(self._tasks),
            "pending": sum(1 for t in self._tasks.values() if t.status == "pending"),
            "ready": sum(1 for t in self._tasks.values() if t.status == "ready"),
            "completed": sum(1 for t in self._tasks.values() if t.status == "completed"),
            "failed": sum(1 for t in self._tasks.values() if t.status == "failed"),
        }
