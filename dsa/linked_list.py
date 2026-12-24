"""Doubly Linked List (O(1) head/tail push & pop) for command history navigation."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class ListNode(Generic[T]):
    value: T
    prev: ListNode[T] | None = None
    next: ListNode[T] | None = None


class DoublyLinkedList(Generic[T]):
    """Classic Doubly Linked List with cursor navigation (back / forward)."""

    def __init__(self, max_size: int | None = None) -> None:
        self.head: ListNode[T] | None = None
        self.tail: ListNode[T] | None = None
        self.cursor: ListNode[T] | None = None
        self._size = 0
        self.max_size = max_size

    def append(self, value: T) -> ListNode[T]:
        node = ListNode(value=value)
        if self.tail is None:
            self.head = self.tail = node
        else:
            node.prev = self.tail
            self.tail.next = node
            self.tail = node
        self.cursor = node
        self._size += 1
        if self.max_size is not None and self._size > self.max_size:
            self.pop_front()
        return node

    def pop_front(self) -> T | None:
        if self.head is None:
            return None
        val = self.head.value
        if self.cursor is self.head:
            self.cursor = self.head.next
        self.head = self.head.next
        if self.head is not None:
            self.head.prev = None
        else:
            self.tail = None
        self._size -= 1
        return val

    def pop_back(self) -> T | None:
        if self.tail is None:
            return None
        val = self.tail.value
        if self.cursor is self.tail:
            self.cursor = self.tail.prev
        self.tail = self.tail.prev
        if self.tail is not None:
            self.tail.next = None
        else:
            self.head = None
        self._size -= 1
        return val

    def step_back(self) -> T | None:
        if self.cursor is None:
            return None
        val = self.cursor.value
        if self.cursor.prev is not None:
            self.cursor = self.cursor.prev
        return val

    def step_forward(self) -> T | None:
        if self.cursor is None:
            return None
        if self.cursor.next is not None:
            self.cursor = self.cursor.next
        return self.cursor.value

    def to_list(self) -> list[T]:
        out: list[T] = []
        cur = self.head
        while cur is not None:
            out.append(cur.value)
            cur = cur.next
        return out

    def clear(self) -> None:
        self.head = self.tail = self.cursor = None
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def __iter__(self) -> Iterator[T]:
        return iter(self.to_list())
