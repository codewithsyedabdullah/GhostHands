"""Unit tests for the manual Priority Queue (binary heap)."""

from algorithms.priority_queue import PriorityQueue


def test_push_pop_order_by_priority():
    pq = PriorityQueue()
    pq.push("low", 5.0)
    pq.push("high", 1.0)
    pq.push("mid", 3.0)
    assert len(pq) == 3
    assert pq.pop() == "high"
    assert pq.pop() == "mid"
    assert pq.pop() == "low"


def test_stable_tie_break_insertion_order():
    pq = PriorityQueue()
    pq.push("first", 1.0)
    pq.push("second", 1.0)
    pq.push("third", 1.0)
    assert pq.pop() == "first"
    assert pq.pop() == "second"
    assert pq.pop() == "third"


def test_peek_does_not_remove():
    pq = PriorityQueue()
    pq.push("a", 1.0)
    assert pq.peek() == "a"
    assert len(pq) == 1
    assert pq.pop() == "a"


def test_empty_raises():
    pq = PriorityQueue()
    try:
        pq.pop()
        raise AssertionError("should have raised")
    except IndexError:
        pass
    try:
        pq.peek()
        raise AssertionError("should have raised")
    except IndexError:
        pass


def test_bool_and_len():
    pq = PriorityQueue()
    assert bool(pq) is False
    assert len(pq) == 0
    pq.push("x", 0.0)
    assert bool(pq) is True
    assert len(pq) == 1
