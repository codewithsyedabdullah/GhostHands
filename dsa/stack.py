"""LIFO Stack implemented from scratch for agent action undo & DFS backtracking."""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class Stack(Generic[T]):
    """Classic O(1) push/pop/peek LIFO stack."""

    def __init__(self, max_size: int | None = None) -> None:
        self._items: list[T] = []
        self.max_size = max_size

    def push(self, item: T) -> None:
        self._items.append(item)
        if self.max_size is not None and len(self._items) > self.max_size:
            self._items.pop(0)

    def pop(self) -> T | None:
        if not self._items:
            return None
        return self._items.pop()

    def peek(self) -> T | None:
        return self._items[-1] if self._items else None

    def is_empty(self) -> bool:
        return len(self._items) == 0

    def items(self) -> list[T]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)
