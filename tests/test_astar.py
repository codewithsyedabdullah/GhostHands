"""Unit tests for A* search."""

from algorithms.astar import astar, manhattan


def graph(node):
    # weighted graph: A->B(1), A->C(4), B->C(2), B->D(5), C->D(1)
    adj = {
        "A": [("B", 1), ("C", 4)],
        "B": [("C", 2), ("D", 5)],
        "C": [("D", 1)],
        "D": [],
    }
    return adj.get(node, [])


def heuristic(a, b):
    # admissible heuristic: straight-line estimate (made-up consistent values)
    h = {"A": 3, "B": 2, "C": 1, "D": 0}
    return h.get(a, 0)


def test_astar_finds_shortest_path():
    result = astar("A", "D", graph, heuristic, max_nodes=100, max_cost=float("inf"))
    assert result["stopped_reason"] == "goal"
    assert result["path"] == ["A", "B", "C", "D"]  # cost 1+2+1 = 4
    assert result["cost"] == 4


def test_astar_no_path():
    # isolated goal
    adj = {"A": [("B", 1)], "B": [], "C": []}
    result = astar("A", "C", lambda n: adj.get(n, []), heuristic, max_nodes=100, max_cost=float("inf"))
    assert result["path"] is None
    assert result["stopped_reason"] == "exhausted"


def test_astar_node_limit():
    result = astar("A", "D", graph, heuristic, max_nodes=1, max_cost=float("inf"))
    assert result["path"] is None
    assert result["stopped_reason"] == "node_limit"


def test_astar_cost_limit():
    result = astar("A", "D", graph, heuristic, max_nodes=100, max_cost=2)
    assert result["path"] is None
    # All nodes reachable within cost 2 are exhausted; D needs cost 4.
    assert result["stopped_reason"] == "exhausted"


def test_manhattan_heuristic():
    assert manhattan((0, 0), (3, 4)) == 7
    assert manhattan((1, 2), (1, 2)) == 0
