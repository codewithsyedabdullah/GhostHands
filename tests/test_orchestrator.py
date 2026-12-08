"""Tests for orchestrator behavior (mocked)."""

from agent.orchestrator import GhostHandsOrchestrator


def test_notepad_demo_stops_when_requested(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()

    def fake_execute(action):
        class R:
            ok = True
            message = "ok"
        if action.id == "a3":
            orch.request_stop()
        return R()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    monkeypatch.setattr("agent.orchestrator.RUNS_DIR", tmp_path)
    monkeypatch.setattr("agent.orchestrator.ensure_runtime_dirs", lambda: None)
    result = orch.run_notepad_demo(text="Hello")
    assert result.ok is False
    assert "Stopped" in result.message
