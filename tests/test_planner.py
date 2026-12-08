"""Tests for the offline planner and text extraction."""

from pathlib import Path

from agent.planner import build_notepad_plan, extract_quoted_text, plan_from_instruction


def test_extract_quoted_text_single_quotes():
    assert extract_quoted_text("Open Notepad, type 'Hello world', save it") == "Hello world"


def test_extract_quoted_text_double_and_curly_quotes():
    assert extract_quoted_text('write "abc def" in notepad') == "abc def"
    assert extract_quoted_text("type \u201cCurly\u201d in notepad") == "Curly"


def test_extract_quoted_text_apostrophe_is_not_a_quote():
    assert extract_quoted_text("open notepad and write don't panic") == "Hello from GhostHands"


def test_extract_quoted_text_default():
    assert extract_quoted_text("open notepad") == "Hello from GhostHands"


def test_notepad_plan_saves_file_and_confirms_dialog():
    plan = build_notepad_plan("hi", Path("C:/runs/demo.txt"))
    types = [a.type for a in plan.actions]
    assert types[0] == "launch_app"
    assert plan.actions[5].params["text"] == "hi"
    assert plan.actions[8].params["text"] == str(Path("C:/runs/demo.txt"))
    assert plan.actions[9].params["keys"] == ["enter"]
    assert len({a.id for a in plan.actions}) == len(plan.actions)


def test_plan_from_instruction_uses_requested_text():
    plan = plan_from_instruction("Open Notepad and write 'abc'", Path("x.txt"))
    assert plan is not None
    assert plan.actions[5].params["text"] == "abc"


def test_plan_from_instruction_unsupported_returns_none():
    assert plan_from_instruction("Book me a flight") is None
    assert plan_from_instruction("") is None
