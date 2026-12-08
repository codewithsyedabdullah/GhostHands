"""Recovery policy, executor safety and UI static checks."""

import ast
from pathlib import Path

from agent.action_schema import Action
from execution.action_executor import ActionExecutor
from verification.recovery import RecoveryPolicy
from verification.verifier import wait_for_file_contains


def test_recovery_retries_then_asks_user():
    policy = RecoveryPolicy(max_retries=2)
    assert policy.decide("click", attempt=1) == "retry"
    assert policy.decide("click", attempt=2) == "ask_user"


def test_recovery_never_retries_destructive_actions():
    assert RecoveryPolicy().decide("click", attempt=1, risk_level="high", destructive=True) == "ask_user"


def test_wait_for_file_contains_times_out(tmp_path):
    assert wait_for_file_contains(tmp_path / "nope.txt", "x", timeout_s=0.1, poll_s=0.02).ok is False


def test_wait_for_file_contains_finds_existing(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("hello world")
    assert wait_for_file_contains(p, "hello", timeout_s=0.1).ok is True


def test_read_text_is_blocked_outside_allowed_directories_when_restricted(monkeypatch, tmp_path):
    monkeypatch.setenv("GHOSTHANDS_ALLOW_ANY_PATH", "false")
    from config import CONFIG
    monkeypatch.setattr(CONFIG.safety, "allowed_directories", [tmp_path / "allowed"])
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    res = ActionExecutor().execute(Action(id="r1", type="read_text", params={"path": str(secret)}))
    assert res.ok is False
    assert "safety" in res.message.lower()


def test_read_text_allowed_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("GHOSTHANDS_ALLOW_ANY_PATH", raising=False)
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    res = ActionExecutor().execute(Action(id="r1", type="read_text", params={"path": str(secret)}))
    assert res.ok is True


def test_ui_never_passes_tuple_padding_to_widget_constructors():
    """Tk rejects pady=(a, b) in constructors ("bad screen distance"); only pack/grid accept it."""
    source = (Path(__file__).resolve().parent.parent / "interface" / "app_classic.py").read_text(encoding="utf-8")
    offenders = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name in ("pack", "grid", "place"):
            continue
        for kw in node.keywords:
            if kw.arg in ("padx", "pady") and isinstance(kw.value, ast.Tuple):
                offenders.append((node.lineno, name, kw.arg))
    assert offenders == []
