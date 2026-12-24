"""Classical AI Search Algorithms: BFS, DFS, and A* Search using GhostHands DSA structures.

Applied directly to:
1. Finding a target UI control in a hierarchical UI tree (BFS / DFS).
2. Finding an optimal desktop action plan / state transition sequence (A* using MinHeap).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from dsa.priority_queue import MinPriorityQueue
from dsa.queue import Queue
from dsa.stack import Stack


@dataclass
class UITreeNode:
    node_id: str
    name: str
    role: str = "control"
    children: list[UITreeNode] = field(default_factory=list)


def bfs_find_ui(root: UITreeNode, target_name: str) -> list[UITreeNode] | None:
    """Breadth-First Search (FIFO Queue) returning the shortest path to a UI control."""
    target = target_name.strip().casefold()
    q: Queue[tuple[UITreeNode, list[UITreeNode]]] = Queue()
    q.enqueue((root, [root]))
    visited: set[str] = {root.node_id}
    while not q.is_empty():
        item = q.dequeue()
        if item is None:
            break
        node, path = item
        if target in node.name.casefold():
            return path
        for child in node.children:
            if child.node_id not in visited:
                visited.add(child.node_id)
                q.enqueue((child, path + [child]))
    return None


def dfs_find_ui(root: UITreeNode, target_name: str) -> list[UITreeNode] | None:
    """Depth-First Search (LIFO Stack) returning a path to a matching UI control."""
    target = target_name.strip().casefold()
    st: Stack[tuple[UITreeNode, list[UITreeNode]]] = Stack()
    st.push((root, [root]))
    visited: set[str] = set()
    while not st.is_empty():
        item = st.pop()
        if item is None:
            break
        node, path = item
        if node.node_id in visited:
            continue
        visited.add(node.node_id)
        if target in node.name.casefold():
            return path
        for child in reversed(node.children):
            if child.node_id not in visited:
                st.push((child, path + [child]))
    return None


def astar_plan(
    start_state: str,
    goal_predicate: Callable[[str], bool],
    neighbors_fn: Callable[[str], list[tuple[str, str, float]]],
    heuristic_fn: Callable[[str], float],
    max_expansions: int = 500,
) -> list[tuple[str, str]] | None:
    """A* Search using our from-scratch dsa.MinPriorityQueue.

    Returns a list of (action_name, next_state) steps from start_state to goal.
    """
    pq = MinPriorityQueue()
    pq.push(heuristic_fn(start_state), (0.0, start_state, []))
    best_g: dict[str, float] = {start_state: 0.0}
    expanded = 0

    while len(pq) > 0 and expanded < max_expansions:
        _, (g, state, path) = pq.pop()
        if goal_predicate(state):
            return path
        if g > best_g.get(state, float("inf")):
            continue
        expanded += 1
        for action, next_state, step_cost in neighbors_fn(state):
            ng = g + step_cost
            if ng < best_g.get(next_state, float("inf")):
                best_g[next_state] = ng
                f = ng + heuristic_fn(next_state)
                pq.push(f, (ng, next_state, path + [(action, next_state)]))
    return None
