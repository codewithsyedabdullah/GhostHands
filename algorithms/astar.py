"""A* Search implemented from scratch for bounded navigation problems.

Used in GhostHands for bounded path/candidate selection in a defined UI/grid
graph (e.g. choosing a low-cost sequence of UI focus moves to reach a target
element). A* is only applied to small, bounded search spaces where a heuristic
is meaningful — it is NOT claimed to find globally optimal paths through
arbitrary desktop interfaces.

Real use:
    perception/element_grounding.py uses A* to rank navigation candidates by
    (cost_so_far + heuristic) when selecting which UI element to focus next.

Complexity:
    Time:   Depends on the heuristic and branching factor; worst-case exponential
            for poorly informed heuristics, typically much less in bounded spaces.
    Space:  O(V) for the open set / closed set / came_from maps.

The heuristic must be admissible (never overestimate) for the result to be
optimal within the bounded graph. This implementation uses a caller-supplied
heuristic (default: Manhattan distance on (x, y) coords).
"""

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
    """A* best-first search from `start` to `goal`.

    Args:
        start: Starting node.
        goal: Target node.
        neighbors_fn: Function returning [(neighbor, edge_cost), ...] for a node.
        heuristic_fn: Function h(node, goal) -> estimated cost (admissible).
        max_nodes: Hard cap on nodes expanded (bounds the search).
        max_cost: Hard cap on accumulated g-cost (bounds the search).

    Returns:
        Dict with:
            - "path": list of nodes from start to goal, or None if not found
            - "cost": total cost of the path (None if not found)
            - "visited": ordered list of expanded nodes
            - "stopped_reason": "goal", "node_limit", "cost_limit", or "exhausted"

    Complexity: heuristic-dependent time, O(V) space for open/closed/came_from.
    """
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
        # Reconstruct path.
        path = [goal]
        while path[-1] != start:
            path.append(came_from[path[-1]])
        path.reverse()
        cost = g_score.get(goal)

    if stopped_reason == "goal":
        pass
    elif len(visited) >= max_nodes:
        stopped_reason = "node_limit"
    # else remains "exhausted"

    return {
        "path": path,
        "cost": cost,
        "visited": visited,
        "stopped_reason": stopped_reason,
    }


def manhattan(a: Any, b: Any) -> float:
    """Default Manhattan heuristic for (x, y) coordinate tuples."""
    try:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])
    except Exception:
        return 0.0
