"""Unit tests for the enhanced verifier (Teammate 2: Verification)."""

import tempfile
from pathlib import Path

from verification.verifier import (
    verify_file_contains,
    verify_file_exists,
    verify_file_not_contains,
    verify_path_allowed,
)


def test_verify_file_exists_true(tmp_path: Path) -> None:
    p = tmp_path / "real.txt"
    p.write_text("hello")
    assert verify_file_exists(p).ok is True


def test_verify_file_exists_false(tmp_path: Path) -> None:
    assert verify_file_exists(tmp_path / "missing.txt").ok is False


def test_verify_file_contains_true(tmp_path: Path) -> None:
    p = tmp_path / "note.txt"
    p.write_text("Hello from GhostHands")
    assert verify_file_contains(p, "Hello from GhostHands").ok is True


def test_verify_file_contains_false(tmp_path: Path) -> None:
    p = tmp_path / "note.txt"
    p.write_text("other content")
    assert verify_file_contains(p, "GhostHands").ok is False


def test_verify_file_not_contains_true(tmp_path: Path) -> None:
    p = tmp_path / "safe.txt"
    p.write_text("clean content")
    assert verify_file_not_contains(p, "SECRET").ok is True


def test_verify_file_not_contains_false(tmp_path: Path) -> None:
    p = tmp_path / "leak.txt"
    p.write_text("contains SECRET here")
    assert verify_file_not_contains(p, "SECRET").ok is False


def test_verify_path_allowed(tmp_path: Path) -> None:
    p = tmp_path / "sub" / "file.txt"
    p.parent.mkdir(parents=True)
    p.write_text("x")
    assert verify_path_allowed(p, [tmp_path]).ok is True


def test_verify_path_allowed_rejected_when_restricted(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GHOSTHANDS_ALLOW_ANY_PATH", "false")
    other = Path(tempfile.mkdtemp()) / "outside.txt"
    other.write_text("x")
    assert verify_path_allowed(other, [tmp_path]).ok is False


def test_verify_path_allowed_empty_dirs_when_restricted(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GHOSTHANDS_ALLOW_ANY_PATH", "false")
    p = tmp_path / "file.txt"
    p.write_text("x")
    assert verify_path_allowed(p, []).ok is False


def test_verify_path_allowed_by_default(tmp_path: Path) -> None:
    p = tmp_path / "file.txt"
    p.write_text("x")
    assert verify_path_allowed(p, []).ok is True


def test_verify_file_not_contains_empty_file(tmp_path: Path) -> None:
    p = tmp_path / "empty.txt"
    p.write_text("")
    assert verify_file_not_contains(p, "anything").ok is True


def test_verify_file_contains_empty_file(tmp_path: Path) -> None:
    p = tmp_path / "empty.txt"
    p.write_text("")
    assert verify_file_contains(p, "text").ok is False
