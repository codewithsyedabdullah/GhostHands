"""Graph adjacency list implemented from scratch.

Used in GhostHands for task dependencies and topological execution order.
"""

from __future__ import annotations

from collections import deque
from typing import Any


class Graph:
    """Directed graph using an adjacency list."""

    def __init__(self) -> None:
        self._adj: dict[Any, set[Any]] = {}

    def add_vertex(self, v: Any) -> bool:
        if v in self._adj:
            return False
        self._adj[v] = set()
        return True

    def remove_vertex(self, v: Any) -> bool:
        if v not in self._adj:
            return False
        del self._adj[v]
        for neighbors in self._adj.values():
            neighbors.discard(v)
        return True

    def add_edge(self, src: Any, dst: Any) -> bool:
        if src not in self._adj or dst not in self._adj:
            return False
        if dst in self._adj[src]:
            return False
        self._adj[src].add(dst)
        return True

    def remove_edge(self, src: Any, dst: Any) -> bool:
        if src not in self._adj or dst not in self._adj[src]:
            return False
        self._adj[src].discard(dst)
        return True

    def has_vertex(self, v: Any) -> bool:
        return v in self._adj

    def neighbors(self, v: Any) -> list[Any]:
        if v not in self._adj:
            return []
        return list(self._adj[v])

    def vertices(self) -> list[Any]:
        return list(self._adj.keys())

    def vertex_count(self) -> int:
        return len(self._adj)

    def edge_count(self) -> int:
        return sum(len(n) for n in self._adj.values())

    def has_cycle(self) -> bool:
        WHITE, GRAY, BLACK = 0, 1, 2
        color: dict[Any, int] = {v: WHITE for v in self._adj}

        def dfs(node: Any) -> bool:
            color[node] = GRAY
            for nxt in self._adj[node]:
                if color[nxt] == GRAY:
                    return True
                if color[nxt] == WHITE and dfs(nxt):
                    return True
            color[node] = BLACK
            return False

        return any(color[v] == WHITE and dfs(v) for v in self._adj)

    def topological_sort(self) -> list[Any]:
        in_degree: dict[Any, int] = {v: 0 for v in self._adj}
        for src in self._adj:
            for dst in self._adj[src]:
                in_degree[dst] = in_degree.get(dst, 0) + 1

        queue: deque[Any] = deque([v for v in self._adj if in_degree[v] == 0])
        result: list[Any] = []

        while queue:
            node = queue.popleft()
            result.append(node)
            for nxt in self._adj[node]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        return result
