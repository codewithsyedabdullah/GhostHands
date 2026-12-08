"""New executor actions: allow-list, write_file, open_url, hotkey repeat."""

from agent.action_schema import Action
from config import CONFIG
from execution.action_executor import ActionExecutor


def test_unlisted_app_is_blocked_when_restricted(monkeypatch):
    monkeypatch.setenv("GHOSTHANDS_ALLOW_ANY_APP", "false")
    res = ActionExecutor().execute(Action(id="1", type="launch_app", target={"name": "some_random_app.exe"}))
    assert res.ok is False and "allowed-apps" in res.message


def test_unlisted_app_allowed_by_default(monkeypatch):
    monkeypatch.delenv("GHOSTHANDS_ALLOW_ANY_APP", raising=False)
    monkeypatch.setattr("execution.action_executor.launch_application",
                        lambda name, args=None, wait_seconds=1.0: type("R", (), {"ok": True, "message": "ok", "pid": 1})())
    res = ActionExecutor().execute(Action(id="1", type="launch_app", target={"name": "powershell.exe"}))
    assert res.ok is True


def test_allowed_app_names_pass_normalisation(monkeypatch):
    seen = {}
    monkeypatch.setattr("execution.action_executor.launch_application",
                        lambda name, args=None, wait_seconds=1.0: seen.update(name=name, args=args) or type("R", (), {"ok": True, "message": "ok", "pid": 1})())
    res = ActionExecutor().execute(Action(id="1", type="launch_app", target={"name": "C:\\Windows\\notepad.EXE"}, params={"args": ["a.txt"]}))
    assert res.ok is True and seen["args"] == ["a.txt"]


def test_open_url_rejects_non_web_schemes():
    for url in ("file:///C:/Windows/system32/cmd.exe", "javascript:alert(1)", "ms-settings:"):
        res = ActionExecutor().execute(Action(id="1", type="open_url", target={"url": url}))
        assert res.ok is False


def test_open_url_opens_https(monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url, new=0: opened.append((url, new)) or True)
    res = ActionExecutor().execute(Action(id="1", type="open_url", target={"url": "https://example.com"}))
    assert res.ok is True and opened == [("https://example.com", 2)]


def test_write_file_blocked_outside_allowed_when_restricted(monkeypatch, tmp_path):
    monkeypatch.setenv("GHOSTHANDS_ALLOW_ANY_PATH", "false")
    monkeypatch.setattr(CONFIG.safety, "allowed_directories", [tmp_path / "allowed"])
    res = ActionExecutor().execute(Action(id="1", type="write_file", params={"path": str(tmp_path / "x.txt"), "content": "hi"}))
    assert res.ok is False and not (tmp_path / "x.txt").exists()


def test_write_file_inside_runs(monkeypatch, tmp_path):
    monkeypatch.setattr(CONFIG.safety, "allowed_directories", [tmp_path])
    target = tmp_path / "notes" / "a.txt"
    res = ActionExecutor().execute(Action(id="1", type="write_file", params={"path": str(target), "content": "hello"}))
    assert res.ok is True and target.read_text() == "hello"


def test_hotkey_repeat(monkeypatch):
    presses = []
    monkeypatch.setattr("execution.action_executor.keyboard.hotkey", lambda *k: presses.append(k))
    ActionExecutor().execute(Action(id="1", type="hotkey", params={"keys": ["volumeup"], "repeat": 5}))
    assert len(presses) == 5
