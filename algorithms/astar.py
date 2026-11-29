"""A* Search implemented from scratch for bounded navigation problems."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(order=True)
class _NodeEntry:
    f_score: float
    counter: int
    node: Any = field(compare=False)


def astar(
    start: Any,
    goal: Any,
    neighbors_fn: Callable[[Any], list[tuple[Any, float]]],
    heuristic_fn: Callable[[Any, Any], float],
    max_nodes: int = 500,
    max_cost: float = math.inf,
) -> dict[str, Any]:
    """A* best-first search from `start` to `goal`."""
    counter = 0
    open_heap: list[_NodeEntry] = []
    g_score: dict[Any, float] = {start: 0.0}
    came_from: dict[Any, Any] = {}
    closed: set = set()
    visited: list[Any] = []

    def h(node: Any) -> float:
        return heuristic_fn(node, goal)

    def push(node: Any, f: float) -> None:
        nonlocal counter
        entry = _NodeEntry(f_score=f, counter=counter, node=node)
        counter += 1
        open_heap.append(entry)
        _sift_up(len(open_heap) - 1)

    def pop() -> _NodeEntry:
        last = open_heap.pop()
        if open_heap:
            top = open_heap[0]
            open_heap[0] = last
            _sift_down(0)
            return top
        return last

    def _sift_up(index: int) -> None:
        heap = open_heap
        while index > 0:
            parent = (index - 1) // 2
            if heap[index] < heap[parent]:
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sift_down(index: int) -> None:
        heap = open_heap
        n = len(heap)
        while True:
            left = 2 * index + 1
            right = 2 * index + 2
            smallest = index
            if left < n and heap[left] < heap[smallest]:
                smallest = left
            if right < n and heap[right] < heap[smallest]:
                smallest = right
            if smallest != index:
                heap[index], heap[smallest] = heap[smallest], heap[index]
                index = smallest
            else:
                break

    push(start, h(start))
    stopped_reason = "exhausted"

    while open_heap and len(visited) < max_nodes:
        current_entry = pop()
        current = current_entry.node

        if current in closed:
            continue
        closed.add(current)
        visited.append(current)

        if current == goal:
            stopped_reason = "goal"
            break

        current_g = g_score[current]
        if current_g >= max_cost:
            continue

        for neighbor, edge_cost in neighbors_fn(current):
            if neighbor in closed:
                continue
            tentative_g = current_g + edge_cost
            if tentative_g > max_cost:
                continue
            if tentative_g < g_score.get(neighbor, math.inf):
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                f = tentative_g + h(neighbor)
                push(neighbor, f)

    path: list[Any] | None = None
    cost: float | None = None
    if stopped_reason == "goal":
        path = [goal]
        while path[-1] != start:
            path.append(came_from[path[-1]])
        path.reverse()
        cost = g_score.get(goal)

    if stopped_reason == "goal":
        pass
    elif len(visited) >= max_nodes:
        stopped_reason = "node_limit"

    return {
        "path": path,
        "cost": cost,
        "visited": visited,
        "stopped_reason": stopped_reason,
    }


def manhattan(a: Any, b: Any) -> float:
    try:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])
    except Exception:
        return 0.0
