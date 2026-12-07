"""Unit tests for the manual Graph implementation."""

from algorithms.graph import Graph


def test_add_and_remove_vertex():
    g = Graph()
    g.add_vertex("a")
    g.add_vertex("b")
    assert g.has_vertex("a") is True
    assert g.has_vertex("c") is False
    assert g.vertex_count() == 2
    assert g.remove_vertex("a") is True
    assert g.has_vertex("a") is False
    assert g.vertex_count() == 1
    assert g.remove_vertex("missing") is False


def test_add_and_remove_edge():
    g = Graph()
    g.add_edge("a", "b")
    g.add_edge("b", "c")
    assert g.has_vertex("c") is True
    assert "b" in g.neighbors("a")
    assert g.edge_count() == 2
    assert g.remove_edge("a", "b") is True
    assert "b" not in g.neighbors("a")
    assert g.remove_edge("a", "b") is False  # already removed
    assert g.edge_count() == 1


def test_neighbors_and_vertices():
    g = Graph()
    g.add_edge("x", "y")
    g.add_edge("x", "z")
    g.add_edge("y", "z")
    assert set(g.neighbors("x")) == {"y", "z"}
    assert set(g.vertices()) == {"x", "y", "z"}


def test_topological_sort():
    g = Graph()
    g.add_edge("wash", "dry")        # wash before dry
    g.add_edge("dry", "fold")        # dry before fold
    g.add_edge("sort", "wash")       # sort before wash
    order = g.topological_sort()
    # sort must come before wash, wash before dry, dry before fold
    assert order.index("sort") < order.index("wash")
    assert order.index("wash") < order.index("dry")
    assert order.index("dry") < order.index("fold")
    assert len(order) == g.vertex_count()


def test_cycle_detection():
    g = Graph()
    g.add_edge("a", "b")
    g.add_edge("b", "c")
    g.add_edge("c", "a")  # cycle
    assert g.has_cycle() is True
    # topo sort of a cyclic graph cannot include all vertices
    assert len(g.topological_sort()) < g.vertex_count()

    g2 = Graph()
    g2.add_edge("a", "b")
    g2.add_edge("b", "c")
    assert g2.has_cycle() is False


def test_remove_vertex_removes_incident_edges():
    g = Graph()
    g.add_edge("a", "b")
    g.add_edge("b", "a")
    g.add_edge("b", "c")
    assert g.remove_vertex("b") is True
    assert g.has_vertex("b") is False
    assert g.neighbors("a") == []
    assert g.neighbors("c") == []
    assert g.edge_count() == 0
