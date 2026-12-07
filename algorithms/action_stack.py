"""Stack data structure implemented from scratch using a singly linked list.

Used in GhostHands to maintain action history and support recovery / undo where
an action is reversible. Each pushed entry records an executed action and enough
metadata to attempt an inverse or to inform replanning.

Real use:
    verification/recovery.py pops the most recent action to attempt a retry,
    inverse, or to inform a replan after a failure.
    storage/history.py mirrors the stack for persistence.

Complexity (n = stack size):
    push:      O(1)
    pop:       O(1)
    peek:      O(1)
    is_empty:  O(1)
    Space:     O(n)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass
class _Node(Generic[T]):
    value: T
    next: _Node[T] | None = None


class Stack(Generic[T]):
    """LIFO stack backed by a singly linked list."""

    def __init__(self) -> None:
        self._top: _Node[T] | None = None
        self._size = 0

    def push(self, value: T) -> None:
        """Push `value` onto the top of the stack. O(1)."""
        self._top = _Node(value=value, next=self._top)
        self._size += 1

    def pop(self) -> T:
        """Pop and return the top value. O(1). Raises IndexError if empty."""
        if self._top is None:
            raise IndexError("pop from empty stack")
        value = self._top.value
        self._top = self._top.next
        self._size -= 1
        return value

    def peek(self) -> T:
        """Return the top value without removing it. O(1). Raises IndexError if empty."""
        if self._top is None:
            raise IndexError("peek from empty stack")
        return self._top.value

    def is_empty(self) -> bool:
        """Return True if the stack is empty. O(1)."""
        return self._top is None

    def __len__(self) -> int:
        return self._size

    def __bool__(self) -> bool:
        return self._top is not None

    def to_list(self) -> list[T]:
        """Return stack contents from top to bottom. O(n)."""
        out: list[T] = []
        node = self._top
        while node is not None:
            out.append(node.value)
            node = node.next
        return out

    def clear(self) -> None:
        """Remove all elements. O(1)."""
        self._top = None
        self._size = 0


@dataclass
class ActionRecord:
    """A single executed action stored on the action history stack."""

    action_id: str
    action_type: str
    status: str  # success | failed | stopped | skipped
    message: str
    details: dict[str, Any] = field(default_factory=dict)


class ActionStack:
    """Stack of ActionRecord entries used for recovery and undo-where-safe."""

    def __init__(self) -> None:
        self._stack: Stack[ActionRecord] = Stack()

    def push(self, record: ActionRecord) -> None:
        """Record an executed action. O(1)."""
        self._stack.push(record)

    def pop(self) -> ActionRecord:
        """Pop the most recent action record. O(1)."""
        return self._stack.pop()

    def peek(self) -> ActionRecord:
        """Inspect the most recent action without removing it. O(1)."""
        return self._stack.peek()

    def is_empty(self) -> bool:
        return self._stack.is_empty()

    def __len__(self) -> int:
        return len(self._stack)

    def to_list(self) -> list[ActionRecord]:
        return self._stack.to_list()

    def clear(self) -> None:
        self._stack.clear()


# Backwards-compatible shared instance used elsewhere in the codebase.
action_stack = ActionStack()
