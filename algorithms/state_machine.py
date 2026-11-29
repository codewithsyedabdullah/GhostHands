"""Finite-State Machine implemented from scratch.

Enforces valid transitions for the GhostHands agent lifecycle.
"""

from __future__ import annotations


class StateMachine:
    """Finite-state machine with an explicit, enforced transition table."""

    def __init__(
        self,
        states: set[str],
        transitions: dict[str, set[str]],
        initial: str,
    ) -> None:
        if initial not in states:
            raise ValueError(f"initial state {initial!r} not in states")
        self._states: frozenset[str] = frozenset(states)
        for src, dsts in transitions.items():
            if src not in self._states:
                raise ValueError(f"transition source {src!r} not in states")
            for d in dsts:
                if d not in self._states:
                    raise ValueError(f"transition target {d!r} not in states")
        self._transitions: dict[str, frozenset[str]] = {
            s: frozenset(dsts) for s, dsts in transitions.items()
        }
        for s in self._states:
            self._transitions.setdefault(s, frozenset())
        self._current: str = initial

    @property
    def current(self) -> str:
        return self._current

    def can_transition(self, destination: str) -> bool:
        return destination in self._transitions[self._current]

    def transition(self, destination: str) -> bool:
        if destination not in self._states:
            return False
        if destination not in self._transitions[self._current]:
            return False
        self._current = destination
        return True

    def reset(self, state: str | None = None) -> None:
        self._current = state if state is not None else self._current

    def states(self) -> frozenset[str]:
        return self._states

    def allowed_from(self, state: str) -> frozenset[str]:
        return self._transitions.get(state, frozenset())


AGENT_STATES = frozenset(
    {
        "IDLE",
        "PLANNING",
        "OBSERVING",
        "EXECUTING",
        "VERIFYING",
        "RECOVERING",
        "PAUSED",
        "COMPLETED",
        "FAILED",
        "STOPPED",
    }
)

AGENT_TRANSITIONS: dict[str, set[str]] = {
    "IDLE": {"PLANNING"},
    "PLANNING": {"OBSERVING", "EXECUTING", "FAILED", "IDLE"},
    "OBSERVING": {"PLANNING", "EXECUTING", "FAILED", "IDLE"},
    "EXECUTING": {"VERIFYING", "RECOVERING", "PAUSED", "FAILED", "STOPPED", "IDLE"},
    "VERIFYING": {"EXECUTING", "RECOVERING", "COMPLETED", "FAILED", "PAUSED", "IDLE"},
    "RECOVERING": {"OBSERVING", "PLANNING", "EXECUTING", "FAILED", "PAUSED", "STOPPED", "IDLE"},
    "PAUSED": {"EXECUTING", "VERIFYING", "RECOVERING", "STOPPED", "IDLE"},
    "COMPLETED": {"IDLE", "STOPPED"},
    "FAILED": {"RECOVERING", "IDLE", "STOPPED"},
    "STOPPED": {"IDLE"},
}


def build_agent_fsm() -> StateMachine:
    return StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")
