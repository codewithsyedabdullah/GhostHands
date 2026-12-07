"""Breadth-First Search implemented from scratch.

Used in GhostHands for bounded UI element search by level.
Perception's grounding module uses BFS to find the nearest matching UI
element in a bounded element tree/graph.

Real use:
    perception/element_grounding.py runs BFS over UI elements to locate the
    nearest element matching a target name by depth/level.

Complexity (V = nodes within bound, E = edges among them):
    Time:  O(V + E)
    Space: O(V) for visited set and queue
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import Any


def bfs(
    start: Any,
    neighbors_fn: Callable[[Any], list[Any]],
    match_fn: Callable[[Any], bool] | None = None,
    max_depth: int = 10,
    max_nodes: int = 500,
) -> dict[str, Any]:
    """Breadth-first search from `start` over a graph defined by `neighbors_fn`.

    Uses an explicit queue (iterative). Nodes are visited in breadth-first
    order (level by level).

    Args:
        start: The starting node.
        neighbors_fn: Function returning adjacent nodes for a given node.
        match_fn: Optional predicate; the first matching node encountered is
            returned as ``found``.
        max_depth: Stop expanding beyond this depth.
        max_nodes: Stop after visiting this many nodes.

    Returns:
        Dict with:
            - "found": first matching node or None
            - "found_depth": depth of found node (None if not found)
            - "visited": ordered list of visited nodes
            - "depths": dict mapping node -> depth
            - "stopped_reason": why the search stopped ("match", "depth_limit",
              "node_limit", or "exhausted")

    Complexity: O(V + E) time, O(V) space where V/E are within bounds.
    """
    visited: set[Any] = set()
    depths: dict[Any, int] = {start: 0}
    order: list[Any] = []
    queue: deque = deque([(start, 0)])
    visited.add(start)
    stopped_reason = "exhausted"
    found = None
    found_depth = None

    while queue and len(order) < max_nodes:
        current, current_depth = queue.popleft()
        order.append(current)

        if match_fn is not None and match_fn(current):
            found = current
            found_depth = current_depth
            stopped_reason = "match"
            break

        if current_depth >= max_depth:
            continue

        neighbors = neighbors_fn(current)
        for nxt in neighbors:
            if nxt not in visited:
                visited.add(nxt)
                depths[nxt] = current_depth + 1
                queue.append((nxt, current_depth + 1))

    if found is None:
        if len(order) >= max_nodes:
            stopped_reason = "node_limit"

    return {
        "found": found,
        "found_depth": found_depth,
        "visited": order,
        "depths": depths,
        "stopped_reason": stopped_reason,
    }
