"""Accessibility / UI tree traversal for GhostHands.

DFS-based traversal of the Windows UI Automation (UIA) control tree.
Read-only inspection - no UI element is modified.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from algorithms.dfs import dfs


@dataclass(frozen=True)
class UIElement:
    """Represents a UI element in the accessibility tree."""

    name: str
    automation_id: str
    control_type: str
    class_name: str
    children: tuple[UIElement, ...] = field(default_factory=tuple)


def element_to_dict(element: UIElement) -> dict[str, Any]:
    """Serialize a UIElement tree to plain dicts (JSON-friendly)."""
    return {
        "name": element.name,
        "automation_id": element.automation_id,
        "control_type": element.control_type,
        "class_name": element.class_name,
        "children": [element_to_dict(c) for c in element.children],
    }


def walk_ui_tree(root: UIElement, match_fn=None) -> dict[str, Any]:
    """Walk the UI tree using DFS and collect matching elements.

    Returns the DFS search result including visited elements in order.
    """

    def neighbors(node: UIElement) -> list[UIElement]:
        return list(node.children)

    return dfs(start=root, neighbors_fn=neighbors, match_fn=match_fn)


def find_elements_by_name(root: UIElement, name: str) -> list[UIElement]:
    """Return all elements whose name matches (DFS traversal)."""

    def match(node: UIElement) -> bool:
        return node.name.lower() == name.lower()

    result = walk_ui_tree(root, match_fn=match)
    return [e for e in result["visited"] if match(e)]


def flatten_ui_tree(root: UIElement) -> list[UIElement]:
    """Return all elements in DFS order."""
    result = walk_ui_tree(root)
    return result["visited"]
