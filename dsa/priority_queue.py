"""Binary Min-Heap Priority Queue (O(log N) push/pop) for task scheduling."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(order=True)
class _HeapItem:
    priority: int
    seq: int
    payload: Any = field(compare=False)


class MinPriorityQueue:
    """Array-backed binary min-heap with FIFO tie-breaking."""

    def __init__(self) -> None:
        self._heap: list[_HeapItem] = []
        self._seq = 0

    def push(self, priority: int, payload: Any) -> None:
        self._seq += 1
        self._heap.append(_HeapItem(priority=priority, seq=self._seq, payload=payload))
        self._sift_up(len(self._heap) - 1)

    def pop(self) -> tuple[int, Any]:
        if not self._heap:
            raise IndexError("pop from empty MinPriorityQueue")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top.priority, top.payload

    def peek(self) -> tuple[int, Any] | None:
        if not self._heap:
            return None
        return self._heap[0].priority, self._heap[0].payload

    def __len__(self) -> int:
        return len(self._heap)

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent = (idx - 1) // 2
            if self._heap[idx] < self._heap[parent]:
                self._heap[idx], self._heap[parent] = self._heap[parent], self._heap[idx]
                idx = parent
            else:
                break

    def _sift_down(self, idx: int) -> None:
        n = len(self._heap)
        while True:
            smallest = idx
            left = 2 * idx + 1
            right = 2 * idx + 2
            if left < n and self._heap[left] < self._heap[smallest]:
                smallest = left
            if right < n and self._heap[right] < self._heap[smallest]:
                smallest = right
            if smallest == idx:
                break
            self._heap[idx], self._heap[smallest] = self._heap[smallest], self._heap[idx]
            idx = smallest
