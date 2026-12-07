"""Tests for orchestrator behavior (mocked)."""

from agent.orchestrator import GhostHandsOrchestrator


def test_notepad_demo_stops_when_requested(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    call_count = {"n": 0}

    def fake_execute(action):
        class R:
            ok = True
            message = "ok"
            evidence = {}
        call_count["n"] += 1
        # Request stop on the second action.
        if call_count["n"] >= 2:
            orch.request_stop()
        return R()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    monkeypatch.setattr("agent.orchestrator.RUNS_DIR", tmp_path)
    monkeypatch.setattr("agent.orchestrator.ensure_runtime_dirs", lambda: None)
    result = orch.run_notepad_demo(text="Hello")
    assert result.ok is False
    assert "Stopped" in result.message


def test_plan_instruction_returns_plan() -> None:
    orch = GhostHandsOrchestrator()
    plan = orch.plan_instruction("Open Notepad and type Hello from GhostHands then save")
    assert plan is not None
    assert len(plan.actions) >= 1


def test_execute_next_returns_none_when_no_tasks() -> None:
    orch = GhostHandsOrchestrator()
    result = orch.execute_next()
    assert result is None
