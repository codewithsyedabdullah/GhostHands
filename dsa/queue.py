"""FIFO Queue implemented from scratch using linked nodes (O(1) enqueue/dequeue)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class _QNode(Generic[T]):
    value: T
    next: _QNode[T] | None = None


class Queue(Generic[T]):
    """True O(1) linked-list FIFO Queue for BFS & voice/command event buffering."""

    def __init__(self) -> None:
        self._head: _QNode[T] | None = None
        self._tail: _QNode[T] | None = None
        self._size = 0

    def enqueue(self, item: T) -> None:
        node = _QNode(value=item)
        if self._tail is None:
            self._head = self._tail = node
        else:
            self._tail.next = node
            self._tail = node
        self._size += 1

    def dequeue(self) -> T | None:
        if self._head is None:
            return None
        val = self._head.value
        self._head = self._head.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        return val

    def peek(self) -> T | None:
        return self._head.value if self._head is not None else None

    def is_empty(self) -> bool:
        return self._size == 0

    def clear(self) -> None:
        self._head = self._tail = None
        self._size = 0

    def __len__(self) -> int:
        return self._size
