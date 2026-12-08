"""Element grounding for GhostHands (Teammate 3: Perception).

Uses BFS and A* to locate UI elements in a bounded search space.
This is a pure-logic grounding helper that works over an abstract UI graph
(no desktop side effects), so it is safe to unit test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from algorithms.astar import astar
from algorithms.bfs import bfs


@dataclass
class GroundingResult:
    found: bool
    path: list[Any] | None
    strategy: str
    visited: list[Any]
    reason: str


def ground_by_bfs(
    start: Any,
    neighbors_fn,
    match_fn,
    max_depth: int = 10,
    max_nodes: int = 300,
) -> GroundingResult:
    """Locate a target element using BFS (level-order, nearest-first)."""
    result = bfs(
        start=start,
        neighbors_fn=neighbors_fn,
        match_fn=match_fn,
        max_depth=max_depth,
        max_nodes=max_nodes,
    )
    found_node = result.get("found")
    return GroundingResult(
        found=found_node is not None,
        path=[found_node] if found_node is not None else None,
        strategy="bfs",
        visited=result.get("visited", []),
        reason=result.get("stopped_reason", "unknown"),
    )


def ground_by_astar(
    start: Any,
    goal: Any,
    neighbors_fn,
    heuristic_fn,
    max_nodes: int = 300,
) -> GroundingResult:
    """Locate/navigate to a target element using A*."""
    result = astar(
        start=start,
        goal=goal,
        neighbors_fn=neighbors_fn,
        heuristic_fn=heuristic_fn,
        max_nodes=max_nodes,
    )
    path = result.get("path")
    return GroundingResult(
        found=path is not None,
        path=path,
        strategy="astar",
        visited=result.get("visited", []),
        reason=result.get("stopped_reason", "unknown"),
    )
