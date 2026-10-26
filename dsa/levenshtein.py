"""Dynamic Programming Levenshtein Edit Distance for fuzzy matching."""

from __future__ import annotations


def edit_distance(a: str, b: str) -> int:
    """Compute O(M*N) time, O(min(M, N)) space Levenshtein distance."""
    s1, s2 = a.lower().strip(), b.lower().strip()
    if len(s1) < len(s2):
        s1, s2 = s2, s1
    if not s2:
        return len(s1)
    prev = list(range(len(s2) + 1))
    for i, ch1 in enumerate(s1, start=1):
        curr = [i]
        for j, ch2 in enumerate(s2, start=1):
            cost = 0 if ch1 == ch2 else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def best_fuzzy_match(query: str, candidates: list[str], max_distance: int = 3) -> str | None:
    """Return closest candidate within max_distance, or None."""
    best_item: str | None = None
    best_score = max_distance + 1
    for item in candidates:
        dist = edit_distance(query, item)
        if dist < best_score:
            best_score = dist
            best_item = item
    return best_item
