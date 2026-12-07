"""Unit tests for the manual State Machine (FSM)."""

from algorithms.state_machine import AGENT_STATES, StateMachine, build_agent_fsm


def test_valid_transition():
    fsm = StateMachine({"A", "B", "C"}, {"A": {"B"}, "B": {"C"}, "C": set()}, "A")
    assert fsm.current == "A"
    assert fsm.can_transition("B") is True
    assert fsm.transition("B") is True
    assert fsm.current == "B"


def test_invalid_transition_rejected():
    fsm = StateMachine({"A", "B"}, {"A": {"B"}, "B": set()}, "A")
    assert fsm.can_transition("C") is False
    assert fsm.transition("C") is False
    assert fsm.current == "A"  # unchanged


def test_transition_to_unknown_state_rejected():
    fsm = StateMachine({"A", "B"}, {"A": {"B"}, "B": set()}, "A")
    assert fsm.transition("Z") is False
    assert fsm.current == "A"


def test_agent_fsm_default_transitions():
    fsm = build_agent_fsm()
    assert fsm.current == "IDLE"
    # IDLE -> PLANNING allowed
    assert fsm.transition("PLANNING") is True
    assert fsm.current == "PLANNING"
    # PLANNING -> EXECUTING allowed
    assert fsm.transition("EXECUTING") is True
    # EXECUTING -> VERIFYING allowed
    assert fsm.transition("VERIFYING") is True
    # VERIFYING -> COMPLETED allowed
    assert fsm.transition("COMPLETED") is True
    # COMPLETED -> IDLE allowed
    assert fsm.transition("IDLE") is True
    assert fsm.current == "IDLE"


def test_agent_fsm_illegal_transition():
    fsm = build_agent_fsm()
    # IDLE -> EXECUTING is not allowed (must go through PLANNING)
    assert fsm.transition("EXECUTING") is False
    assert fsm.current == "IDLE"


def test_agent_states_include_required():
    required = {"IDLE", "PLANNING", "OBSERVING", "EXECUTING", "VERIFYING",
                "RECOVERING", "PAUSED", "COMPLETED", "FAILED", "STOPPED"}
    assert required <= AGENT_STATES
