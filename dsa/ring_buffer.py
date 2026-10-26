"""Fixed-capacity Circular Ring Buffer (O(1) append and eviction)."""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class RingBuffer(Generic[T]):
    """Bounded circular queue for recent commands, history, and scroll memory."""

    def __init__(self, capacity: int = 32) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._buf: list[T | None] = [None] * capacity
        self._head = 0
        self._size = 0

    def append(self, item: T) -> None:
        idx = (self._head + self._size) % self.capacity
        self._buf[idx] = item
        if self._size == self.capacity:
            self._head = (self._head + 1) % self.capacity
        else:
            self._size += 1

    def latest(self) -> T | None:
        if self._size == 0:
            return None
        idx = (self._head + self._size - 1) % self.capacity
        return self._buf[idx]

    def to_list(self) -> list[T]:
        out: list[T] = []
        for i in range(self._size):
            item = self._buf[(self._head + i) % self.capacity]
            if item is not None:
                out.append(item)
        return out

    def clear(self) -> None:
        self._buf = [None] * self.capacity
        self._head = 0
        self._size = 0

    def __len__(self) -> int:
        return self._size
