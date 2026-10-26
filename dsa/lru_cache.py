"""O(1) Doubly-Linked List + HashMap LRU Cache."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


@dataclass
class _Node(Generic[K, V]):
    key: K | None = None
    value: V | None = None
    prev: _Node[K, V] | None = None
    next: _Node[K, V] | None = None


class LRUCache(Generic[K, V]):
    """Least Recently Used cache with O(1) get and put operations."""

    def __init__(self, capacity: int = 64) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._map: dict[K, _Node[K, V]] = {}
        self._head = _Node[K, V]()  # Most recently used sentinel
        self._tail = _Node[K, V]()  # Least recently used sentinel
        self._head.next = self._tail
        self._tail.prev = self._head

    def get(self, key: K) -> V | None:
        node = self._map.get(key)
        if node is None:
            return None
        self._move_to_front(node)
        return node.value

    def put(self, key: K, value: V) -> None:
        node = self._map.get(key)
        if node is not None:
            node.value = value
            self._move_to_front(node)
            return
        if len(self._map) >= self.capacity:
            lru = self._tail.prev
            if lru is not None and lru is not self._head:
                self._remove(lru)
                if lru.key is not None:
                    self._map.pop(lru.key, None)
        fresh = _Node(key=key, value=value)
        self._map[key] = fresh
        self._insert_front(fresh)

    def clear(self) -> None:
        self._map.clear()
        self._head.next = self._tail
        self._tail.prev = self._head

    def __len__(self) -> int:
        return len(self._map)

    def _remove(self, node: _Node[K, V]) -> None:
        if node.prev:
            node.prev.next = node.next
        if node.next:
            node.next.prev = node.prev

    def _insert_front(self, node: _Node[K, V]) -> None:
        first = self._head.next
        node.prev = self._head
        node.next = first
        self._head.next = node
        if first:
            first.prev = node

    def _move_to_front(self, node: _Node[K, V]) -> None:
        self._remove(node)
        self._insert_front(node)
