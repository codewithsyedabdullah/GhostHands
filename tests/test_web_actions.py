"""Tests for offline web actions and click_text (screen grounding)."""

from agent.web_actions import (
    click_text_on_screen,
    fetch_page,
    find_text_on_screen,
    github_trending,
    save_text,
)


def test_save_text_writes_file(tmp_path):
    p = tmp_path / "out.txt"
    res = save_text(p, "hello trending")
    assert res["ok"] is True
    assert p.read_text(encoding="utf-8") == "hello trending"


def test_fetch_page_returns_structure():
    page = fetch_page("https://example.com")
    assert isinstance(page.url, str)
    assert isinstance(page.text, str)
    assert isinstance(page.links, list)


def test_click_text_not_found():
    res = click_text_on_screen("DefinitelyNotOnThisScreenXyz")
    assert res["ok"] is False


def test_find_text_returns_none_when_no_ocr(monkeypatch):
    import agent.web_actions as wa

    monkeypatch.setattr(wa, "_capture_and_ocr", lambda: [])
    assert find_text_on_screen("anything") is None


def test_github_trending_best_effort():
    # Best-effort; may return [] if network is blocked. Just assert structure.
    repos = github_trending(max_repos=2)
    for r in repos:
        assert "name" in r and "url" in r
        assert r["url"].startswith("http")
