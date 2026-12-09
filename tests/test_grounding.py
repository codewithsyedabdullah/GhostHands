from __future__ import annotations

from perception.element_grounding import ground_by_astar, ground_by_bfs


def test_ground_by_bfs_finds_match() -> None:
    graph = {
        "root": ["a", "b"],
        "a": ["c"],
        "b": ["d"],
        "c": [],
        "d": [],
    }
    result = ground_by_bfs(
        start="root",
        neighbors_fn=lambda n: graph[n],
        match_fn=lambda n: n == "d",
        max_depth=5,
    )
    assert result.found is True
    assert result.strategy == "bfs"
    assert result.path == ["d"]


def test_ground_by_astar_returns_path() -> None:
    # grid-like graph encoded as coordinates
    def neighbors(node):
        x, y = node
        candidates = [(x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)]
        return [(n, 1.0) for n in candidates if 0 <= n[0] <= 2 and 0 <= n[1] <= 2]

    def heuristic(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    result = ground_by_astar(
        start=(0, 0),
        goal=(2, 1),
        neighbors_fn=neighbors,
        heuristic_fn=heuristic,
    )
    assert result.found is True
    assert result.path[0] == (0, 0)
    assert result.path[-1] == (2, 1)
