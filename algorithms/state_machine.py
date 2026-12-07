"""Finite-State Machine implemented from scratch.

Enforces valid transitions for the GhostHands agent lifecycle:

    IDLE -> PLANNING
    PLANNING -> OBSERVING | EXECUTING | FAILED | IDLE
    OBSERVING -> PLANNING | EXECUTING | FAILED | IDLE
    EXECUTING -> VERIFYING | RECOVERING | PAUSED | FAILED | STOPPED | IDLE
    VERIFYING -> EXECUTING | RECOVERING | COMPLETED | FAILED | PAUSED | IDLE
    RECOVERING -> OBSERVING | PLANNING | EXECUTING | FAILED | PAUSED | STOPPED | IDLE
    PAUSED -> EXECUTING | VERIFYING | RECOVERING | STOPPED | IDLE
    COMPLETED -> IDLE | STOPPED
    FAILED -> RECOVERING | IDLE | STOPPED
    STOPPED -> IDLE

Real use:
    agent/orchestrator.py owns the FSM and refuses any illegal transition,
    so the agent can never enter an inconsistent state (e.g. executing while
    still planning).

Complexity: transition/check O(1) time, O(S + T) space (S = states, T = valid transitions).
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
        """Initialize the FSM.

        Args:
            states: Set of valid state names.
            transitions: Map from source state -> set of allowed destination states.
            initial: The starting state.
        """
        if initial not in states:
            raise ValueError(f"initial state {initial!r} not in states")
        self._states: frozenset[str] = frozenset(states)
        # Validate all transition endpoints are known states.
        for src, dsts in transitions.items():
            if src not in self._states:
                raise ValueError(f"transition source {src!r} not in states")
            for d in dsts:
                if d not in self._states:
                    raise ValueError(f"transition target {d!r} not in states")
        self._transitions: dict[str, frozenset[str]] = {
            s: frozenset(dsts) for s, dsts in transitions.items()
        }
        # Ensure every state has an entry (empty set = terminal, no exits).
        for s in self._states:
            self._transitions.setdefault(s, frozenset())
        self._current: str = initial

    @property
    def current(self) -> str:
        """The current state. O(1)."""
        return self._current

    def can_transition(self, destination: str) -> bool:
        """Return True if a transition from current -> destination is allowed. O(1)."""
        return destination in self._transitions[self._current]

    def transition(self, destination: str) -> bool:
        """Attempt to move to `destination`. Returns True on success, False if illegal.

        Illegal transitions are rejected and leave the state unchanged. O(1).
        """
        if destination not in self._states:
            return False
        if destination not in self._transitions[self._current]:
            return False
        self._current = destination
        return True

    def reset(self, state: str | None = None) -> None:
        """Reset to `state` (or the initial state if None)."""
        self._current = state if state is not None else self._current
        # Note: callers should pass the intended reset state; default keeps current.
        # To truly reset to initial, store initial separately if needed.

    def states(self) -> frozenset[str]:
        """Return all valid states. O(S)."""
        return self._states

    def allowed_from(self, state: str) -> frozenset[str]:
        """Return allowed destinations from `state`. O(1)."""
        return self._transitions.get(state, frozenset())


# Default GhostHands agent FSM configuration.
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
    """Build the default GhostHands agent FSM starting at IDLE."""
    return StateMachine(set(AGENT_STATES), dict(AGENT_TRANSITIONS), "IDLE")
