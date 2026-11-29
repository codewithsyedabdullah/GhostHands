"""Depth-First Search implemented from scratch.

Used in GhostHands for exploring UI hierarchies and connected interface elements.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def dfs(
    start: Any,
    neighbors_fn: Callable[[Any], list[Any]],
    match_fn: Callable[[Any], bool] | None = None,
    max_depth: int = 10,
    max_nodes: int = 500,
) -> dict[str, Any]:
    """Depth-first search from `start` over a graph defined by `neighbors_fn`."""
    visited: set[Any] = set()
    depths: dict[Any, int] = {start: 0}
    order: list[Any] = []
    stack: list = [(start, 0)]
    visited.add(start)
    stopped_reason = "exhausted"
    found = None
    found_depth = None

    while stack and len(order) < max_nodes:
        current, current_depth = stack.pop()
        order.append(current)

        if match_fn is not None and match_fn(current):
            found = current
            found_depth = current_depth
            stopped_reason = "match"
            break

        if current_depth >= max_depth:
            continue

        neighbors = neighbors_fn(current)
        for nxt in reversed(neighbors):
            if nxt not in visited:
                visited.add(nxt)
                depths[nxt] = current_depth + 1
                stack.append((nxt, current_depth + 1))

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
