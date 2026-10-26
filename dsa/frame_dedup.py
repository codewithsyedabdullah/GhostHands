"""Perceptual difference-hash (dHash) frame deduplication for screen streaming."""

from __future__ import annotations

import hashlib


def compute_dhash(pixels: list[list[float]], hash_size: int = 8) -> int:
    """Compute a 64-bit dHash from a grayscale 2D matrix of width >= hash_size+1."""
    h = 0
    for r in range(min(hash_size, len(pixels))):
        row = pixels[r]
        for c in range(min(hash_size, len(row) - 1)):
            h = (h << 1) | (1 if row[c] > row[c + 1] else 0)
    return h


def hamming_distance(a: int, b: int) -> int:
    """Number of differing bits between two integer hashes."""
    return (a ^ b).bit_count()


class FrameDeduplicator:
    """Skip redundant screen frames using exact SHA-256 or perceptual dHash threshold."""

    def __init__(self, max_hamming: int = 4) -> None:
        self.max_hamming = max_hamming
        self._last_sha: str | None = None
        self._last_dhash: int | None = None
        self.total_frames = 0
        self.skipped_frames = 0

    def is_duplicate_bytes(self, frame_bytes: bytes) -> bool:
        self.total_frames += 1
        digest = hashlib.sha256(frame_bytes).hexdigest()
        if digest == self._last_sha:
            self.skipped_frames += 1
            return True
        self._last_sha = digest
        return False

    def is_duplicate_matrix(self, gray_9x8: list[list[float]]) -> bool:
        self.total_frames += 1
        dh = compute_dhash(gray_9x8, 8)
        if self._last_dhash is not None and hamming_distance(dh, self._last_dhash) <= self.max_hamming:
            self.skipped_frames += 1
            return True
        self._last_dhash = dh
        return False

    def reset(self) -> None:
        self._last_sha = None
        self._last_dhash = None
