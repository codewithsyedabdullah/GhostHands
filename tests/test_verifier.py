"""Tests for file verification helpers."""

from verification.verifier import verify_file_contains, verify_file_exists


def test_verify_file_exists(tmp_path):
    p = tmp_path / "a.txt"
    assert verify_file_exists(p).ok is False
    p.write_text("hello", encoding="utf-8")
    assert verify_file_exists(p).ok is True


def test_verify_file_contains(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("Hello from GhostHands", encoding="utf-8")
    ok = verify_file_contains(p, "Hello from GhostHands")
    assert ok.ok is True
    bad = verify_file_contains(p, "missing")
    assert bad.ok is False
