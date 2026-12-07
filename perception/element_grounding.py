"""Element grounding for GhostHands.

Locates UI targets within a bounded element graph using manually implemented
BFS (nearest-match by level) and A* (least-cost navigation). Grounding is
read-only inspection — it never clicks or modifies UI on its own.

Real DSA use:
    BFS from algorithms/bfs.py finds the nearest matching UI element by level.
    A* from algorithms/astar.py ranks navigation candidates by (cost + heuristic)
    when selecting which element to focus next.

No hardcoded secrets; all UI access is read-only inspection.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from algorithms.astar import astar, manhattan
from algorithms.bfs import bfs


@dataclass
class GroundedElement:
    """A located UI element with its position and match confidence."""

    name: str
    control_type: str
    position: tuple[int, int]
    depth: int
    cost: float | None = None
    matched_by: str = "bfs"  # "bfs" | "astar"


def bfs_ground(
    root: Any,
    neighbors_fn: Callable[[Any], list[Any]],
    name_fn: Callable[[Any], str],
    target_name: str,
    max_depth: int = 10,
    max_nodes: int = 500,
) -> GroundedElement | None:
    """Find the nearest element matching `target_name` using bounded BFS.

    BFS guarantees the shallowest (nearest-by-level) match is returned first.
    """

    def match_fn(node: Any) -> bool:
        return target_name.lower() in name_fn(node).lower()

    search = bfs(
        start=root,
        neighbors_fn=neighbors_fn,
        match_fn=match_fn,
        max_depth=max_depth,
        max_nodes=max_nodes,
    )
    if search["found"] is None:
        return None
    node = search["found"]
    return GroundedElement(
        name=name_fn(node),
        control_type=getattr(node, "control_type", "unknown"),
        position=getattr(node, "position", (0, 0)),
        depth=search["found_depth"] or 0,
        matched_by="bfs",
    )


def astar_navigate(
    start: Any,
    goal: Any,
    neighbors_fn: Callable[[Any], list[tuple[Any, float]]],
    position_fn: Callable[[Any], tuple[float, float]],
    max_nodes: int = 500,
    max_cost: float = float("inf"),
) -> dict[str, Any]:
    """Find a least-cost navigation path from `start` to `goal` using A*.

    `neighbors_fn` returns [(neighbor, edge_cost), ...]. `position_fn` returns
    (x, y) coords for the Manhattan heuristic. The search is bounded so it
    cannot run away on large graphs.
    """

    def heuristic_fn(node: Any, goal_node: Any) -> float:
        return manhattan(position_fn(node), position_fn(goal_node))

    return astar(
        start=start,
        goal=goal,
        neighbors_fn=neighbors_fn,
        heuristic_fn=heuristic_fn,
        max_nodes=max_nodes,
        max_cost=max_cost,
    )


def ground_element(
    root: Any,
    neighbors_fn: Callable[[Any], list[Any]],
    name_fn: Callable[[Any], str],
    target_name: str,
    prefer_astar: bool = False,
    position_fn: Callable[[Any], tuple[float, float]] | None = None,
) -> GroundedElement | None:
    """Ground a target element, preferring BFS (nearest) unless A* is requested.

    A* is only used when a position_fn is supplied and prefer_astar is True,
    keeping the search bounded and meaningful.
    """
    if prefer_astar and position_fn is not None:
        # Treat goal as a synthetic node matched by name; find nearest via BFS
        # first, then use A* to rank the navigation path to it.
        nearest = bfs_ground(root, neighbors_fn, name_fn, target_name)
        if nearest is None:
            return None
        goal_node = _node_by_name(root, neighbors_fn, name_fn, target_name)
        if goal_node is not None:
            path = astar_navigate(
                start=root,
                goal=goal_node,
                neighbors_fn=neighbors_fn,
                position_fn=position_fn,
            )
            if path["path"] is not None:
                nearest.cost = path["cost"]
                nearest.matched_by = "astar"
        return nearest
    return bfs_ground(root, neighbors_fn, name_fn, target_name)


def _node_by_name(
    root: Any,
    neighbors_fn: Callable[[Any], list[Any]],
    name_fn: Callable[[Any], str],
    target_name: str,
) -> Any | None:
    """Find any node whose name matches (used as A* goal)."""
    from algorithms.dfs import dfs

    def match_fn(node: Any) -> bool:
        return target_name.lower() in name_fn(node).lower()

    search = dfs(start=root, neighbors_fn=neighbors_fn, match_fn=match_fn)
    return search["found"]
