"""Unit tests for BFS (bounded breadth-first search)."""

from algorithms.bfs import bfs


def graph_neighbors(node):
    """Simple undirected-ish graph: 0->1,2 ; 1->3 ; 2->3 ; 3->4"""
    adj = {
        "A": ["B", "C"],
        "B": ["D"],
        "C": ["D"],
        "D": ["E"],
        "E": [],
    }
    return adj.get(node, [])


def test_bfs_finds_nearest_match():
    result = bfs("A", graph_neighbors, match_fn=lambda n: n == "E", max_depth=10, max_nodes=100)
    assert result["found"] == "E"
    assert result["stopped_reason"] == "match"
    # E is at depth 3 (A->B->D->E or A->C->D->E)
    assert result["found_depth"] == 3


def test_bfs_depth_limit():
    result = bfs("A", graph_neighbors, match_fn=lambda n: n == "E", max_depth=2, max_nodes=100)
    assert result["found"] is None
    # E is at depth 3, beyond max_depth=2, so it is never reached.
    assert "E" not in result["visited"]
    assert result["stopped_reason"] == "exhausted"


def test_bfs_node_limit():
    result = bfs("A", graph_neighbors, match_fn=lambda n: False, max_depth=10, max_nodes=2)
    assert result["found"] is None
    assert result["stopped_reason"] == "node_limit"


def test_bfs_exhausted_no_match():
    result = bfs("A", graph_neighbors, match_fn=lambda n: n == "Z", max_depth=10, max_nodes=100)
    assert result["found"] is None
    assert result["stopped_reason"] == "exhausted"
    assert "A" in result["visited"]
    assert "E" in result["visited"]


def test_bfs_visited_order_is_bfs():
    result = bfs("A", graph_neighbors, match_fn=lambda n: False, max_depth=10, max_nodes=100)
    # A first; B and C (depth 1) before D (depth 2) before E (depth 3)
    assert result["visited"][0] == "A"
    assert result["depths"]["B"] == 1
    assert result["depths"]["C"] == 1
    assert result["depths"]["D"] == 2
    assert result["depths"]["E"] == 3
