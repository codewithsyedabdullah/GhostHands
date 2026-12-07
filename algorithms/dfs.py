"""Depth-First Search implemented from scratch.

Used in GhostHands for exploring UI hierarchies and connected interface elements.
Perception's accessibility module uses DFS to walk the UIA control tree and
collect connected elements/subtrees for grounding and debugging. The search is
bounded (max depth / max nodes) so deep or cyclic UI trees cannot run away.

Real use:
    perception/accessibility.py runs DFS over the UIA element tree to export
    connected control subtrees and build a flattened element list.

Complexity (V = nodes within bound, E = edges among them):
    Time:  O(V + E)
    Space: O(V) for visited set and explicit stack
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
    """Depth-first search from `start` over a graph defined by `neighbors_fn`.

    Uses an explicit stack (iterative) to avoid recursion limits on deep UI
    trees. Nodes are visited in depth-first order.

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
    # Stack entries: (node, depth)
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

        # Push neighbors in reverse order so the first neighbor is processed
        # first (preserves a natural left-to-right DFS order).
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
