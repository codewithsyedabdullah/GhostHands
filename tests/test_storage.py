from __future__ import annotations

from pathlib import Path

from storage.json_store import JsonStore


def test_json_store_set_get_delete(tmp_path: Path) -> None:
    store = JsonStore(tmp_path / "store.json")
    assert store.get("missing", "default") == "default"

    store.set("name", "ghosthands")
    assert store.get("name") == "ghosthands"

    assert store.delete("name") is True
    assert store.get("name") is None
    assert store.delete("name") is False


def test_json_store_persists(tmp_path: Path) -> None:
    path = tmp_path / "store.json"
    store = JsonStore(path)
    store.set("k", {"a": 1})
    store2 = JsonStore(path)
    assert store2.get("k") == {"a": 1}
