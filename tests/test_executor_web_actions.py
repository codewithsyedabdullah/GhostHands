"""Tests for new executor action types: click_text and extract_web."""

from agent.action_schema import Action
from execution.action_executor import ActionExecutor


def test_click_text_requires_text():
    res = ActionExecutor().execute(Action(id="1", type="click_text", params={}))
    assert res.ok is False


def test_extract_web_requires_url():
    res = ActionExecutor().execute(Action(id="1", type="extract_web", params={}))
    assert res.ok is False


def test_extract_web_best_effort_structure():
    # Best-effort; network may be blocked. Just assert it returns a result dict.
    res = ActionExecutor().execute(
        Action(id="1", type="extract_web", params={"url": "https://example.com"})
    )
    assert isinstance(res.ok, bool)
    assert isinstance(res.message, str)
    assert isinstance(res.evidence, dict)
