"""Filesystem tools (read, write, list, search) with path expansion."""

from __future__ import annotations

import os
from pathlib import Path


def _expand(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path.strip()))).resolve()


def read_file(path: str, max_chars: int = 12000) -> str:
    p = _expand(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    return text[:max_chars]


def write_file(path: str, content: str) -> str:
    p = _expand(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return str(p)


def list_dir(path: str = "~", limit: int = 80) -> list[str]:
    p = _expand(path)
    if not p.is_dir():
        raise NotADirectoryError(f"Not a directory: {p}")
    items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    return [f"{'[DIR] ' if item.is_dir() else ''}{item.name}" for item in items[:limit]]


def search_files(root: str, pattern: str, limit: int = 40) -> list[str]:
    base = _expand(root)
    pat = pattern.lower().strip()
    matches: list[str] = []
    for dirpath, _, filenames in os.walk(base):
        for name in filenames:
            if pat in name.lower():
                matches.append(os.path.join(dirpath, name))
                if len(matches) >= limit:
                    return matches
    return matches
