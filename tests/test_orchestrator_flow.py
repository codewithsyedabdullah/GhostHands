"""End-to-end orchestrator tests with a fake executor (no real desktop needed)."""

from agent.orchestrator import GhostHandsOrchestrator


class _Res:
    def __init__(self, ok=True, message="ok"):
        self.ok = ok
        self.message = message
        self.evidence = {}


def _setup(monkeypatch, tmp_path, orch):
    monkeypatch.setattr("agent.orchestrator.RUNS_DIR", tmp_path)
    monkeypatch.setattr("agent.orchestrator.ensure_runtime_dirs", lambda: None)
    orch.recovery.retry_backoff_seconds = 0
    orch.verify_timeout_s = 0.2


def test_demo_success_writes_verifies_and_closes(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    _setup(monkeypatch, tmp_path, orch)
    seen = []

    def fake_execute(action):
        seen.append((action.id, action.type))
        if action.id == "a8":  # typing the save path into the Save As dialog
            (tmp_path / "ghosthands_demo.txt").write_text("Custom text", encoding="utf-8")
        return _Res()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    result = orch.run_notepad_demo(text="Custom text")
    assert result.ok is True
    assert orch.fsm.current == "COMPLETED"
    assert ("a9", "hotkey") in seen  # Enter to confirm the dialog
    assert seen[-2:] == [("cleanup_focus", "focus_window"), ("cleanup_close", "hotkey")]
    assert any(e.action_type == "verify_file" and e.status == "success" for e in orch.history.entries())


def test_demo_fails_when_file_not_saved(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    _setup(monkeypatch, tmp_path, orch)
    monkeypatch.setattr(orch.executor, "execute", lambda action: _Res())
    result = orch.run_notepad_demo(text="Hello")
    assert result.ok is False
    assert "verified" in result.message
    assert orch.fsm.current == "FAILED"


def test_failed_step_is_retried_once_then_succeeds(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    _setup(monkeypatch, tmp_path, orch)
    calls = {"a2": 0}

    def fake_execute(action):
        if action.id == "a8":
            (tmp_path / "ghosthands_demo.txt").write_text("Hello", encoding="utf-8")
        if action.id == "a2":
            calls["a2"] += 1
            return _Res(ok=calls["a2"] > 1, message="window not found")
        return _Res()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    result = orch.run_notepad_demo(text="Hello")
    assert result.ok is True
    assert calls["a2"] == 2


def test_step_failing_twice_aborts(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    _setup(monkeypatch, tmp_path, orch)
    calls = {"a2": 0}

    def fake_execute(action):
        if action.id == "a2":
            calls["a2"] += 1
            return _Res(ok=False, message="window not found")
        return _Res()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    result = orch.run_notepad_demo(text="Hello")
    assert result.ok is False
    assert "t2" in result.message
    assert calls["a2"] == 2  # original attempt + 1 retry (max_retries=1)


def test_orchestrator_can_run_twice(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator()
    _setup(monkeypatch, tmp_path, orch)

    def fake_execute(action):
        if action.id == "a8":
            (tmp_path / "ghosthands_demo.txt").write_text("again", encoding="utf-8")
        return _Res()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    assert orch.run_notepad_demo(text="again").ok is True
    assert orch.run_notepad_demo(text="again").ok is True


def test_run_instruction_cancelled_when_plan_declined(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator(provider_name="mock")
    _setup(monkeypatch, tmp_path, orch)
    executed = []
    monkeypatch.setattr(orch.executor, "execute", lambda a: executed.append(a) or _Res())
    result = orch.run_instruction("close this window", confirm=lambda plan: False)
    assert result.ok is False
    assert "Cancelled" in result.message
    assert executed == []


def test_run_instruction_unsupported_reports_failure(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator(provider_name="mock")
    _setup(monkeypatch, tmp_path, orch)
    result = orch.run_instruction("Book me a flight")
    assert result.ok is False
    assert "did not understand" in result.message


def test_run_instruction_skill_runs_without_api_key(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator(provider_name="mock")
    _setup(monkeypatch, tmp_path, orch)
    seen = []
    monkeypatch.setattr(orch.executor, "execute", lambda a: seen.append(a.type) or _Res())
    result = orch.run_instruction("calculate 12 * 7")
    assert result.ok is True
    assert "84" in result.message
    assert seen == ["launch_app", "wait", "type_text", "hotkey"]


def test_run_instruction_reply_only_skill(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator(provider_name="mock")
    _setup(monkeypatch, tmp_path, orch)
    monkeypatch.setattr(orch.executor, "execute", lambda a: (_ for _ in ()).throw(AssertionError("must not execute")))
    result = orch.run_instruction("what time is it")
    assert result.ok is True and "It is" in result.message


def test_run_instruction_reports_progress(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator(provider_name="mock")
    _setup(monkeypatch, tmp_path, orch)
    monkeypatch.setattr(orch.executor, "execute", lambda a: _Res())
    events, plans = [], []
    orch.run_instruction("take a screenshot", on_progress=lambda i, n, a, st: events.append((i, n, st)),
                         on_plan=lambda plan, src: plans.append(src))
    assert events == [(0, 1, "ok")] and plans == ["skill"]


def test_notepad_skill_verifies_saved_file(monkeypatch, tmp_path):
    orch = GhostHandsOrchestrator(provider_name="mock")
    _setup(monkeypatch, tmp_path, orch)

    def fake_execute(action):
        if action.type == "type_text" and action.params["text"].endswith("ghosthands_demo.txt"):
            (tmp_path / "ghosthands_demo.txt").write_text("hello team", encoding="utf-8")
        return _Res()

    monkeypatch.setattr(orch.executor, "execute", fake_execute)
    result = orch.run_instruction("open notepad and write 'hello team'")
    assert result.ok is True
    assert orch.fsm.current == "COMPLETED"
