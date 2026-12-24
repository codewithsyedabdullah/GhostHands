"""Directed Acyclic Graph (Topological Sort) & Bezier Trajectory Algorithms."""

from __future__ import annotations

from collections import deque


class TaskDAG:
    """Directed Acyclic Graph for multi-step workflow ordering via Kahn's BFS."""

    def __init__(self) -> None:
        self._adj: dict[str, list[str]] = {}
        self._in_degree: dict[str, int] = {}

    def add_node(self, node_id: str) -> None:
        if node_id not in self._adj:
            self._adj[node_id] = []
            self._in_degree[node_id] = 0

    def add_edge(self, before_id: str, after_id: str) -> None:
        self.add_node(before_id)
        self.add_node(after_id)
        if after_id not in self._adj[before_id]:
            self._adj[before_id].append(after_id)
            self._in_degree[after_id] += 1

    def topological_sort(self) -> list[str]:
        """Return nodes in dependency order, or raise ValueError on cycle."""
        in_deg = dict(self._in_degree)
        queue = deque(node for node, deg in in_deg.items() if deg == 0)
        order: list[str] = []
        while queue:
            curr = queue.popleft()
            order.append(curr)
            for nxt in self._adj[curr]:
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    queue.append(nxt)
        if len(order) != len(self._adj):
            raise ValueError("Cycle detected in TaskDAG")
        return order


def cubic_bezier_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 24,
) -> list[tuple[int, int]]:
    """De Casteljau cubic Bezier interpolation for smooth cursor & Paint curves."""
    steps = max(2, steps)
    points: list[tuple[int, int]] = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (
            (u ** 3) * p0[0]
            + 3 * (u ** 2) * t * p1[0]
            + 3 * u * (t ** 2) * p2[0]
            + (t ** 3) * p3[0]
        )
        y = (
            (u ** 3) * p0[1]
            + 3 * (u ** 2) * t * p1[1]
            + 3 * u * (t ** 2) * p2[1]
            + (t ** 3) * p3[1]
        )
        points.append((int(round(x)), int(round(y))))
    return points
