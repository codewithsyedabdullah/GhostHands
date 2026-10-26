"""Prefix Trie (O(L) lookup) for instant command and application matching."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TrieNode:
    children: dict[str, TrieNode] = field(default_factory=dict)
    is_end: bool = False
    value: Any = None


class PrefixTrie:
    """Case-insensitive prefix tree for O(L) command and app resolution."""

    def __init__(self) -> None:
        self.root = TrieNode()

    def insert(self, key: str, value: Any = True) -> None:
        node = self.root
        for ch in key.strip().lower():
            if ch not in node.children:
                node.children[ch] = TrieNode()
            node = node.children[ch]
        node.is_end = True
        node.value = value

    def search(self, key: str) -> Any | None:
        node = self._find_node(key.strip().lower())
        if node and node.is_end:
            return node.value
        return None

    def autocomplete(self, prefix: str, limit: int = 8) -> list[tuple[str, Any]]:
        cleaned = prefix.strip().lower()
        node = self._find_node(cleaned)
        if not node:
            return []
        results: list[tuple[str, Any]] = []
        self._dfs(node, cleaned, results, limit)
        return results

    def _find_node(self, text: str) -> TrieNode | None:
        node = self.root
        for ch in text:
            node = node.children.get(ch)
            if node is None:
                return None
        return node

    def _dfs(
        self,
        node: TrieNode,
        current: str,
        results: list[tuple[str, Any]],
        limit: int,
    ) -> None:
        if len(results) >= limit:
            return
        if node.is_end:
            results.append((current, node.value))
        for ch in sorted(node.children.keys()):
            if len(results) >= limit:
                break
            self._dfs(node.children[ch], current + ch, results, limit)
