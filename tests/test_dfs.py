"""Unit tests for DFS (bounded depth-first search)."""

from algorithms.dfs import dfs


def graph_neighbors(node):
    adj = {
        "A": ["B", "C"],
        "B": ["D", "E"],
        "C": ["F"],
        "D": [],
        "E": [],
        "F": [],
    }
    return adj.get(node, [])


def test_dfs_finds_match():
    result = dfs("A", graph_neighbors, match_fn=lambda n: n == "E", max_depth=10, max_nodes=100)
    assert result["found"] == "E"
    assert result["stopped_reason"] == "match"


def test_dfs_depth_limit():
    # E is depth 2 via A->B->E; limit to depth 1 should not reach it
    result = dfs("A", graph_neighbors, match_fn=lambda n: n == "E", max_depth=1, max_nodes=100)
    assert result["found"] is None
    assert "E" not in result["visited"]
    assert result["stopped_reason"] == "exhausted"


def test_dfs_node_limit():
    result = dfs("A", graph_neighbors, match_fn=lambda n: False, max_depth=10, max_nodes=2)
    assert result["found"] is None
    assert result["stopped_reason"] == "node_limit"


def test_dfs_exhausted_no_match():
    result = dfs("A", graph_neighbors, match_fn=lambda n: n == "Z", max_depth=10, max_nodes=100)
    assert result["found"] is None
    assert result["stopped_reason"] == "exhausted"
    assert set(result["visited"]) == {"A", "B", "C", "D", "E", "F"}


def test_dfs_visited_contains_start():
    result = dfs("A", graph_neighbors, match_fn=lambda n: False, max_depth=10, max_nodes=100)
    assert result["visited"][0] == "A"
