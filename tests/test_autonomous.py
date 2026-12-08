"""Tests for the autonomous ReAct loop (no real desktop, fake provider/executor)."""

from agent.llm_provider import LLMProvider
from agent.orchestrator import AutonomousResult, GhostHandsOrchestrator


class _FakeProvider(LLMProvider):
    def __init__(self, decisions):
        self.decisions = list(decisions)
        self.calls = []

    def plan(self, instruction: str):
        return None

    def decide_next(self, goal, observation, history, max_actions=6):
        self.calls.append((goal, observation, len(history)))
        return self.decisions.pop(0)


class _Res:
    def __init__(self, ok=True, message="ok"):
        self.ok = ok
        self.message = message
        self.evidence = {}


def test_autonomous_completes_when_done(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    monkeypatch.setattr("agent.orchestrator.RUNS_DIR", tmp_path)
    monkeypatch.setattr("agent.orchestrator.ensure_runtime_dirs", lambda: None)
    orch.recovery.retry_backoff_seconds = 0
    provider = _FakeProvider([
        {"done": True, "thought": "all good", "action": None, "reply": "done now"},
    ])
    orch.provider = provider
    seen = []
    monkeypatch.setattr(orch.executor, "execute", lambda a: seen.append(a.type) or _Res())
    result = orch.run_autonomous("open notepad")
    assert isinstance(result, AutonomousResult)
    assert result.ok is True and result.done is True
    assert result.steps == 0
    assert seen == []


def test_autonomous_executes_single_action_then_done(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    monkeypatch.setattr("agent.orchestrator.RUNS_DIR", tmp_path)
    monkeypatch.setattr("agent.orchestrator.ensure_runtime_dirs", lambda: None)
    orch.recovery.retry_backoff_seconds = 0
    provider = _FakeProvider([
        {"done": False, "thought": "launch chrome", "action": {"id": "a0", "type": "launch_app", "target": {"name": "chrome.exe"}}, "reply": "launching"},
        {"done": True, "thought": "done", "action": None, "reply": "finished"},
    ])
    orch.provider = provider
    executed = []
    monkeypatch.setattr(orch.executor, "execute", lambda a: executed.append(a.type) or _Res())
    result = orch.run_autonomous("open chrome")
    assert result.ok is True and result.done is True
    assert result.steps == 1
    assert executed == ["launch_app"]

