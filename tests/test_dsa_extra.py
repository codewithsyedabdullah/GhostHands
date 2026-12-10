from __future__ import annotations

from algorithms.action_stack import ActionRecord, ActionStack
from algorithms.astar import astar, manhattan
from algorithms.priority_queue import PriorityQueue
from algorithms.state_machine import StateMachine, build_agent_fsm


def test_priority_queue_min_heap_order() -> None:
    pq = PriorityQueue[str]()
    pq.push("low", priority=5)
    pq.push("high", priority=1)
    pq.push("mid", priority=3)
    assert pq.pop() == "high"
    assert pq.pop() == "mid"
    assert pq.pop() == "low"


def test_state_machine_transitions() -> None:
    sm = StateMachine({"A", "B"}, {"A": {"B"}, "B": set()}, "A")
    assert sm.can_transition("B") is True
    assert sm.transition("B") is True
    assert sm.current == "B"
    assert sm.transition("A") is False

    fsm = build_agent_fsm()
    assert fsm.current == "IDLE"
    assert fsm.transition("PLANNING") is True
    assert fsm.transition("EXECUTING") is True


def test_action_stack_lifo() -> None:
    st = ActionStack()
    st.push(ActionRecord("1", "click", "ok", "m"))
    st.push(ActionRecord("2", "type_text", "ok", "m2"))
    assert st.pop().action_id == "2"
    assert st.pop().action_id == "1"
    assert st.is_empty() is True


def test_astar_finds_path() -> None:
    # 3x3 grid
    goal = (2, 2)

    def neighbors(node):
        x, y = node
        out = []
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            nx, ny = x + dx, y + dy
            if 0 <= nx <= 2 and 0 <= ny <= 2:
                out.append(((nx, ny), 1.0))
        return out

    result = astar((0, 0), goal, neighbors, manhattan)
    assert result["path"][0] == (0, 0)
    assert result["path"][-1] == (2, 2)
    assert result["cost"] == 4.0
