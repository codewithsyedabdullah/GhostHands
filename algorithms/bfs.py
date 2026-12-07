"""Breadth-First Search implemented from scratch.

Used in GhostHands for bounded UI/navigation exploration. Perception's element
grounding uses BFS to find the nearest matching UI element by depth/level from
a starting anchor (e.g. the active window root), so closer elements are tried
before farther ones. The search is bounded (max depth / max nodes) so it never
walks the entire desktop UI tree blindly.

Real use:
    perception/element_grounding.py runs bounded BFS over the UI element graph
    to locate the closest clickable target matching a name or role.

Complexity (V = reachable nodes within bound, E = edges among them):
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
    max_depth: int = 5,
    max_nodes: int = 200,
) -> dict[str, Any]:
    """Breadth-first search from `start` over a graph defined by `neighbors_fn`.

    Args:
        start: The starting node.
        neighbors_fn: Function returning adjacent nodes for a given node.
        match_fn: Optional predicate; the first node (shallowest level) that
            matches is returned as ``found``. If None, traverses the whole bound.
        max_depth: Stop expanding beyond this depth (bounds the search).
        max_nodes: Stop after visiting this many nodes (bounds the search).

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
    queue: deque = deque([start])
    visited.add(start)
    stopped_reason = "exhausted"
    found = None
    found_depth = None

    while queue and len(order) < max_nodes:
        current = queue.popleft()
        order.append(current)
        current_depth = depths[current]

        if match_fn is not None and match_fn(current):
            found = current
            found_depth = current_depth
            stopped_reason = "match"
            break

        if current_depth >= max_depth:
            continue

        for nxt in neighbors_fn(current):
            if nxt not in visited:
                visited.add(nxt)
                depths[nxt] = current_depth + 1
                queue.append(nxt)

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
