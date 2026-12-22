"""Tests for action executor dispatch (mocked)."""

from agent.action_schema import Action
from execution.action_executor import ActionExecutor


def test_executor_launch_app(monkeypatch):
    called = {}

    def fake_launch(name, args=None, wait_seconds=1.0):
        called["name"] = name
        class R:
            ok = True
            message = "ok"
            pid = 123
        return R()

    monkeypatch.setattr("execution.action_executor.launch_application", fake_launch)
    ex = ActionExecutor()
    res = ex.execute(Action(id="1", type="launch_app", target={"name": "notepad.exe"}))
    assert res.ok is True
    assert called["name"] == "notepad.exe"


def test_executor_type_text(monkeypatch):
    called = {}

    def fake_type(text, interval=0.02):
        called["text"] = text

    monkeypatch.setattr("execution.action_executor.keyboard.type_text", fake_type)
    ex = ActionExecutor()
    res = ex.execute(Action(id="2", type="type_text", params={"text": "hello"}))
    assert res.ok is True
    assert called["text"] == "hello"
