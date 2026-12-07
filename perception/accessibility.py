"""Accessibility / UI-tree traversal for GhostHands.

Walks UI hierarchies (e.g. UIA control tree, window element trees) using a
manually implemented Depth-First Search. Used to collect connected UI elements
and build a flattened, searchable element list for grounding.

Real DSA use:
    DFS from algorithms/dfs.py walks the element tree bounded by max depth /
    max nodes so deep or cyclic UI trees cannot run away.

No hardcoded secrets; all UI access is read-only inspection.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from algorithms.dfs import dfs


@dataclass(eq=False)
class UIElement:
    """A single node in a UI hierarchy tree."""

    automation_id: str
    name: str
    control_type: str
    children: list[UIElement] = field(default_factory=list)
    bounding_box: tuple[int, int, int, int] | None = None

    def child_neighbors(self) -> list[UIElement]:
        """Return direct child elements (the graph edges for traversal)."""
        return list(self.children)


def walk_ui_tree(root: UIElement, max_depth: int = 10, max_nodes: int = 500) -> list[UIElement]:
    """Return all reachable UI elements from `root` in DFS order.

    Bounded so large UI trees cannot run away. Uses the manual DFS from
    algorithms/dfs.py.
    """
    result: list[UIElement] = []

    def neighbors_fn(node: UIElement) -> list[UIElement]:
        return node.child_neighbors()

    def match_fn(node: UIElement) -> bool:
        return False  # we want the full traversal, not an early stop

    search = dfs(
        start=root,
        neighbors_fn=neighbors_fn,
        match_fn=match_fn,
        max_depth=max_depth,
        max_nodes=max_nodes,
    )
    for node in search["visited"]:
        if isinstance(node, UIElement):
            result.append(node)
    return result


def find_elements_by_name(
    root: UIElement,
    target_name: str,
    max_depth: int = 10,
    max_nodes: int = 500,
) -> list[UIElement]:
    """Return all elements whose name matches `target_name` (case-insensitive)."""

    def neighbors_fn(node: UIElement) -> list[UIElement]:
        return node.child_neighbors()

    # match_fn=None so DFS visits everything up to the bound; we filter matches after.
    search = dfs(
        start=root,
        neighbors_fn=neighbors_fn,
        match_fn=None,
        max_depth=max_depth,
        max_nodes=max_nodes,
    )
    matches: list[UIElement] = []
    for node in search["visited"]:
        if isinstance(node, UIElement) and target_name.lower() in node.name.lower():
            matches.append(node)
    return matches


def element_to_dict(element: UIElement) -> dict[str, Any]:
    """Serialize a UIElement tree to plain dicts (JSON-friendly)."""
    return {
        "automation_id": element.automation_id,
        "name": element.name,
        "control_type": element.control_type,
        "bounding_box": element.bounding_box,
        "children": [element_to_dict(c) for c in element.children],
    }
