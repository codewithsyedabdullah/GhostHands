"""Graph data structure implemented from scratch using an adjacency list.

This is a manual implementation (no use of networkx or stdlib graph libraries).
Used in GhostHands to model task dependencies: tasks are vertices, dependency
relationships are directed edges. A topological sort produces a valid execution
order that respects dependencies, and cycle detection prevents deadlocks.

Real use:
    agent/task_manager.py builds a dependency graph of planned tasks and uses
    topo_sort() to determine which tasks are ready to execute next.

Complexity (V = vertices, E = edges, k = neighbors of a vertex):
    add_vertex:      O(1) amortized
    add_edge:        O(1) amortized
    remove_edge:     O(k) to scan neighbor list
    remove_vertex:   O(V + E) to remove vertex and all incident edges
    neighbors:       O(1) to return the adjacency list reference
    has_cycle:       O(V + E)
    topological_sort: O(V + E)
    Space:           O(V + E)
"""

from __future__ import annotations

from collections import deque
from typing import Any


class Graph:
    """Directed graph stored as an adjacency list (dict of vertex -> set of neighbors)."""

    def __init__(self) -> None:
        self._adj: dict[Any, set[Any]] = {}

    def add_vertex(self, vertex: Any) -> None:
        """Add a vertex. If it already exists, this is a no-op. O(1) amortized."""
        if vertex not in self._adj:
            self._adj[vertex] = set()

    def add_edge(self, source: Any, target: Any) -> None:
        """Add a directed edge source -> target. Creates vertices if missing. O(1) amortized."""
        self.add_vertex(source)
        self.add_vertex(target)
        self._adj[source].add(target)

    def remove_edge(self, source: Any, target: Any) -> bool:
        """Remove edge source -> target. Returns True if removed, False if absent. O(k)."""
        if source in self._adj and target in self._adj[source]:
            self._adj[source].discard(target)
            return True
        return False

    def remove_vertex(self, vertex: Any) -> bool:
        """Remove a vertex and all incident edges. O(V + E)."""
        if vertex not in self._adj:
            return False
        # Remove all outgoing edges from this vertex.
        del self._adj[vertex]
        # Remove all incoming edges to this vertex from other vertices.
        for nbrs in self._adj.values():
            nbrs.discard(vertex)
        return True

    def neighbors(self, vertex: Any) -> list[Any]:
        """Return the list of vertices reachable directly from `vertex`. O(1) reference."""
        if vertex not in self._adj:
            return []
        return list(self._adj[vertex])

    def vertices(self) -> list[Any]:
        """Return all vertices. O(V)."""
        return list(self._adj.keys())

    def has_vertex(self, vertex: Any) -> bool:
        """Check whether a vertex exists. O(1)."""
        return vertex in self._adj

    def edge_count(self) -> int:
        """Return the total number of directed edges. O(V)."""
        return sum(len(nbrs) for nbrs in self._adj.values())

    def vertex_count(self) -> int:
        """Return the number of vertices. O(1)."""
        return len(self._adj)

    def has_cycle(self) -> bool:
        """Detect whether the graph contains a directed cycle. O(V + E).

        Uses Kahn's algorithm indirectly: if topological sort cannot include all
        vertices, a cycle exists.
        """
        return len(self.topological_sort()) != self.vertex_count()

    def topological_sort(self) -> list[Any]:
        """Return a topologically sorted list of vertices. O(V + E).

        Implements Kahn's algorithm. Vertices with no incoming edges are emitted
        first. If a cycle prevents a full ordering, returns the partial order
        (caller should check has_cycle() or compare length to vertex_count()).

        Real use in GhostHands: task_manager consumes this to emit ready tasks
        in dependency order.
        """
        # Compute in-degrees.
        in_degree: dict[Any, int] = {v: 0 for v in self._adj}
        for u in self._adj:
            for v in self._adj[u]:
                in_degree[v] = in_degree.get(v, 0) + 1

        # Queue of vertices with zero in-degree, insertion-ordered for stability.
        queue: deque = deque([v for v in self._adj if in_degree[v] == 0])
        order: list[Any] = []

        while queue:
            u = queue.popleft()
            order.append(u)
            for v in self._adj[u]:
                in_degree[v] -= 1
                if in_degree[v] == 0:
                    queue.append(v)

        return order

    def __repr__(self) -> str:
        return f"Graph(vertices={self.vertex_count()}, edges={self.edge_count()})"
