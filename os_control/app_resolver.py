"""Strict, explainable app-name resolution.

Why this exists: the old launcher fuzzy-matched aggressively (edit distance 3 on short strings) and kept a
bare 'code' alias, so asking for the app "Open Code" could silently launch Visual Studio Code and then
report success. This resolver:

  * prefers an EXACT match on the compacted full name ('Open Code' == 'OpenCode'),
  * never treats a short word as a match for a longer product name ('code' != 'Visual Studio Code'),
  * allows fuzzy matches only when they are genuinely close (1-2 typos on 5+ chars),
  * reports ambiguity instead of guessing, and
  * always tells the caller WHAT it matched and how confident it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from dsa.levenshtein import edit_distance

AUTO_LAUNCH_SCORE = 75
EXACT_SCORE = 95


def compact(text: str) -> str:
    """'Open Code' -> 'opencode', 'Visual Studio Code.exe' -> 'visualstudiocodeexe'."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _contiguous(needle: list[str], hay: list[str]) -> bool:
    n = len(needle)
    if not n or n > len(hay):
        return False
    return any(hay[i:i + n] == needle for i in range(len(hay) - n + 1))


def score_name(query: str, name: str) -> int:
    """0..100 confidence that `name` is the app the user meant by `query`."""
    q, n = compact(query), compact(name)
    if not q or not n:
        return 0
    if q == n:
        return 100
    qt, nt = tokens(query), tokens(name)
    # Query words appear as a whole phrase inside a longer product name ('studio code' in 'Visual Studio Code')
    if _contiguous(qt, nt):
        return 80 if len(q) >= 6 else 55  # a lone short word must NOT auto-match a bigger product
    if len(q) >= 4 and n.startswith(q) and (len(n) - len(q)) <= max(3, len(q) // 2):
        return 78
    allowed = 0 if len(q) < 5 else (1 if len(q) <= 8 else 2)
    if allowed:
        d = edit_distance(q, n)
        if d <= allowed:
            return 92 - 8 * d
    return 0


@dataclass
class AppMatch:
    name: str
    target: str
    kind: str
    score: int
    alternatives: list[tuple[str, int]] = field(default_factory=list)
    ambiguous: bool = False


def resolve_app(
    query: str,
    sources: list[tuple[str, dict[str, str]]],
    min_score: int = AUTO_LAUNCH_SCORE,
) -> AppMatch | None:
    """Pick the best installed app for `query` from ordered `sources` [(kind, {name: target})].

    Earlier sources win ties. If two DIFFERENT targets tie within 3 points below an exact match, the
    result is flagged `ambiguous` so the caller can ask instead of guessing.
    """
    scored: list[tuple[int, int, str, str, str]] = []  # (score, -source_rank, name, target, kind)
    for rank, (kind, table) in enumerate(sources):
        for name, target in (table or {}).items():
            s = score_name(query, name)
            if s > 0:
                scored.append((s, -rank, name, target, kind))
    if not scored:
        return None
    scored.sort(reverse=True)
    top = scored[0]
    if top[0] < min_score:
        alts = [(c[2], c[0]) for c in scored[:3]]
        return AppMatch(name=top[2], target=top[3], kind=top[4], score=top[0], alternatives=alts)
    rivals = [c for c in scored[1:] if c[3] != top[3] and top[0] - c[0] <= 3 and c[0] >= min_score]
    alts = [(c[2], c[0]) for c in scored[1:4]]
    return AppMatch(
        name=top[2], target=top[3], kind=top[4], score=top[0],
        alternatives=alts, ambiguous=bool(rivals) and top[0] < 100,
    )
