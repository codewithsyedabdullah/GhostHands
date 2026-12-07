"""Priority Queue implemented from scratch using a binary min-heap.

Used in GhostHands to prioritize ready actions/tasks. The orchestrator and task
manager push candidate actions with a priority score (lower = higher priority)
based on urgency, dependency readiness, retry penalty, and estimated execution
cost. The heap always yields the highest-priority ready item next.

Real use:
    agent/task_manager.py and agent/orchestrator.py push scheduled actions onto
    the heap and pop the top-priority item for execution.

Complexity (n = number of items):
    push:    O(log n)
    pop:     O(log n)
    peek:    O(1)
    build/heapify: O(n)
    Space:   O(n)

Stable tie-breaking: items with equal priority are popped in insertion order
(via an insertion counter), so the queue is deterministic and fair.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass(order=True)
class _HeapEntry:
    priority: float
    insertion_order: int
    item: Any = field(compare=False)


class PriorityQueue(Generic[T]):
    """Binary min-heap priority queue with stable insertion-order tie-breaking."""

    def __init__(self) -> None:
        self._heap: list[_HeapEntry] = []
        self._counter = 0

    def push(self, item: T, priority: float = 0.0) -> None:
        """Push `item` with the given `priority` (lower = higher priority). O(log n)."""
        entry = _HeapEntry(priority=priority, insertion_order=self._counter, item=item)
        self._counter += 1
        self._heap.append(entry)
        self._sift_up(len(self._heap) - 1)

    def pop(self) -> T:
        """Pop and return the highest-priority item. O(log n). Raises IndexError if empty."""
        if not self._heap:
            raise IndexError("pop from empty priority queue")
        last = self._heap.pop()
        if self._heap:
            top = self._heap[0]
            self._heap[0] = last
            self._sift_down(0)
            return top.item
        return last.item

    def peek(self) -> T:
        """Return the highest-priority item without removing it. O(1). Raises IndexError if empty."""
        if not self._heap:
            raise IndexError("peek from empty priority queue")
        return self._heap[0].item

    def __len__(self) -> int:
        return len(self._heap)

    def __bool__(self) -> bool:
        return bool(self._heap)

    def _sift_up(self, index: int) -> None:
        heap = self._heap
        while index > 0:
            parent = (index - 1) // 2
            if heap[index] < heap[parent]:
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sift_down(self, index: int) -> None:
        heap = self._heap
        n = len(heap)
        while True:
            left = 2 * index + 1
            right = 2 * index + 2
            smallest = index
            if left < n and heap[left] < heap[smallest]:
                smallest = left
            if right < n and heap[right] < heap[smallest]:
                smallest = right
            if smallest != index:
                heap[index], heap[smallest] = heap[smallest], heap[index]
                index = smallest
            else:
                break
