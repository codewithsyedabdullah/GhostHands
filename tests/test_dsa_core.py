from __future__ import annotations

from algorithms.bfs import bfs
from algorithms.dfs import dfs
from algorithms.graph import Graph


def test_graph_topological_sort_and_cycle() -> None:
    g = Graph()
    for v in ["a", "b", "c"]:
        g.add_vertex(v)
    g.add_edge("a", "b")
    g.add_edge("b", "c")
    assert g.has_cycle() is False
    order = g.topological_sort()
    assert order.index("a") < order.index("b") < order.index("c")

    g2 = Graph()
    for v in ["x", "y"]:
        g2.add_vertex(v)
    g2.add_edge("x", "y")
    g2.add_edge("y", "x")
    assert g2.has_cycle() is True


def test_bfs_finds_nearest_match() -> None:
    graph = {"root": ["a", "b"], "a": ["target"], "b": [], "target": []}
    result = bfs(start="root", neighbors_fn=lambda n: graph[n], match_fn=lambda n: n == "target")
    assert result["found"] == "target"
    assert result["found_depth"] == 2
    assert result["stopped_reason"] == "match"


def test_dfs_traverses_depth_first() -> None:
    graph = {"root": ["a", "b"], "a": ["a1"], "b": [], "a1": []}
    result = dfs(start="root", neighbors_fn=lambda n: graph[n])
    assert result["visited"][0] == "root"
    # DFS should go down the first branch before b
    assert result["visited"][1] == "a"
    assert result["visited"][2] == "a1"
