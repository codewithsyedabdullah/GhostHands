"""Unit tests for element grounding (BFS + A*)."""

from perception.element_grounding import GroundedElement, astar_navigate, bfs_ground, ground_element


class _Node:
    def __init__(self, name: str, position: tuple[int, int], control_type: str = "button"):
        self.name = name
        self.position = position
        self.control_type = control_type
        self._children: list[_Node] = []

    def add_child(self, child: "_Node") -> None:
        self._children.append(child)


def test_bfs_ground_finds_nearest_match() -> None:
    root = _Node("root", (0, 0), "window")
    child = _Node("ok button", (10, 10), "button")
    root.add_child(child)

    def neighbors(n: _Node) -> list[_Node]:
        return list(n._children)

    def name(n: _Node) -> str:
        return n.name

    found = bfs_ground(root, neighbors, name, "ok button")
    assert isinstance(found, GroundedElement)
    assert found.name == "ok button"
    assert found.matched_by == "bfs"


def test_bfs_ground_no_match() -> None:
    root = _Node("root", (0, 0), "window")

    def neighbors(n: _Node) -> list[_Node]:
        return list(n._children)

    def name(n: _Node) -> str:
        return n.name

    assert bfs_ground(root, neighbors, name, "missing") is None


def test_astar_navigate_finds_path() -> None:
    a = _Node("a", (0, 0))
    b = _Node("b", (1, 1))
    c = _Node("c", (2, 2), "button")
    a.add_child(b)
    b.add_child(c)

    def neighbors(n: _Node) -> list[tuple[_Node, float]]:
        return [(child, 1.0) for child in n._children]

    def position(n: _Node) -> tuple[float, float]:
        return n.position

    result = astar_navigate(a, c, neighbors, position)
    assert result["path"] is not None
    assert result["path"] == [a, b, c]
    assert result["cost"] == 2.0


def test_ground_element_prefers_bfs_by_default() -> None:
    root = _Node("root", (0, 0), "window")
    child = _Node("cancel button", (5, 5), "button")
    root.add_child(child)

    def neighbors(n: _Node) -> list[_Node]:
        return list(n._children)

    def name(n: _Node) -> str:
        return n.name

    found = ground_element(root, neighbors, name, "cancel button")
    assert found is not None
    assert found.matched_by == "bfs"
