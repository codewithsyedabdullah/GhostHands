"""Basic tests for action history."""

from storage.history import ActionHistory


def test_history_add_and_save(tmp_path):
    h = ActionHistory()
    h.add("launch_app", "success", "Launched")
    h.add("type_text", "failed", "Error", detail="x")
    out = h.save_json(tmp_path / "history.json")
    assert out.exists()
    entries = h.entries()
    assert len(entries) == 2
    assert entries[0].action_type == "launch_app"
    assert entries[1].status == "failed"
