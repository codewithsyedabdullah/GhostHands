"""Stack data structure implemented from scratch using a singly linked list.

Used in GhostHands to maintain action history and support recovery / undo where
an action is reversible.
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
        self._top = _Node(value=value, next=self._top)
        self._size += 1

    def pop(self) -> T:
        if self._top is None:
            raise IndexError("pop from empty stack")
        value = self._top.value
        self._top = self._top.next
        self._size -= 1
        return value

    def peek(self) -> T:
        if self._top is None:
            raise IndexError("peek from empty stack")
        return self._top.value

    def is_empty(self) -> bool:
        return self._top is None

    def __len__(self) -> int:
        return self._size

    def __bool__(self) -> bool:
        return self._top is not None

    def to_list(self) -> list[T]:
        out: list[T] = []
        node = self._top
        while node is not None:
            out.append(node.value)
            node = node.next
        return out

    def clear(self) -> None:
        self._top = None
        self._size = 0


@dataclass
class ActionRecord:
    action_id: str
    action_type: str
    status: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


class ActionStack:
    def __init__(self) -> None:
        self._stack: Stack[ActionRecord] = Stack()

    def push(self, record: ActionRecord) -> None:
        self._stack.push(record)

    def pop(self) -> ActionRecord:
        return self._stack.pop()

    def peek(self) -> ActionRecord:
        return self._stack.peek()

    def is_empty(self) -> bool:
        return self._stack.is_empty()

    def __len__(self) -> int:
        return len(self._stack)

    def to_list(self) -> list[ActionRecord]:
        return self._stack.to_list()

    def clear(self) -> None:
        self._stack.clear()


action_stack = ActionStack()
