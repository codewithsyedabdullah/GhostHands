"""Offline skills: commands that must work with no API key."""

from pathlib import Path

from agent.skills import normalize_math, parse_skills, safe_eval

RUNS = Path("runs")


def _types(text):
    parsed = parse_skills(text, RUNS)
    assert parsed is not None, text
    skill, plan = parsed
    return skill.name, [a.type for a in plan.actions] if plan else []


def test_calculator_words_and_symbols():
    assert normalize_math("twelve times seven") == "12*7"
    assert safe_eval("12*7") == 84
    parsed = parse_skills("what is 125 * 8", RUNS)
    assert parsed is not None and "1000" in parsed[0].reply


def test_calculator_rejects_code():
    assert normalize_math("__import__('os').system('x')") is None
    assert normalize_math("hello") is None


def test_web_search_builds_encoded_url():
    skill, plan = parse_skills("search google for best laptops 2026", RUNS)
    assert plan.actions[0].type == "open_url"
    assert plan.actions[0].target["url"] == "https://www.google.com/search?q=best+laptops+2026"


def test_youtube_search():
    _, plan = parse_skills("search for cats on youtube", RUNS)
    assert "youtube.com/results?search_query=cats" in plan.actions[0].target["url"]


def test_open_known_site_and_domain():
    assert parse_skills("open youtube", RUNS)[1].actions[0].target["url"] == "https://www.youtube.com"
    assert parse_skills("go to python.org", RUNS)[1].actions[0].target["url"] == "https://python.org"


def test_executable_looking_names_are_not_websites():
    assert parse_skills("open malware.exe", RUNS) is None


def test_open_app():
    assert _types("open notepad") == ("open_app", ["launch_app", "wait"])
    assert _types("launch calculator")[0] == "open_app"


def test_notepad_write_uses_quoted_text():
    skill, plan = parse_skills("Open Notepad, write 'Hi team' and save it", RUNS)
    assert skill.name == "notepad_write"
    assert plan.actions[5].params["text"] == "Hi team"
    assert skill.verify is not None and skill.verify[1] == "Hi team"


def test_chained_commands_run_in_order():
    name, types = _types("open calculator and then take a screenshot")
    assert name == "open_app+screenshot"
    assert types[-1] == "capture"


def test_chain_ids_are_unique():
    _, plan = parse_skills("open notepad and write hi and then take a screenshot", RUNS)
    ids = [a.id for a in plan.actions]
    assert len(ids) == len(set(ids))


def test_create_file_writes_inside_runs_notes():
    skill, plan = parse_skills("create a file named todo with text buy milk", RUNS)
    assert plan.actions[0].type == "write_file"
    assert plan.actions[0].params["content"] == "buy milk"
    assert plan.actions[0].params["path"].endswith("todo.txt")


def test_volume_and_system_commands():
    _, plan = parse_skills("volume up", RUNS)
    assert plan.actions[0].params == {"keys": ["volumeup"], "repeat": 5}
    _, plan = parse_skills("show desktop", RUNS)
    assert plan.actions[0].params["keys"] == ["win", "d"]


def test_close_window_requires_confirmation():
    _, plan = parse_skills("close this window", RUNS)
    assert plan.actions[0].requires_confirmation is True


def test_time_is_reply_only():
    skill, plan = parse_skills("what time is it?", RUNS)
    assert plan is None and skill.reply.startswith("It is")


def test_unknown_returns_none():
    assert parse_skills("book me a flight to paris", RUNS) is None


def test_voice_filler_words_are_ignored():
    for text in (
        "Hello, open chrome and search for research papers about artificial intelligence.",
        "Hey GhostHands, can you please open notepad and write 'hi'",
        "please take a screenshot",
    ):
        assert parse_skills(text, RUNS) is not None, text


def test_browser_plus_search_launches_browser_with_url():
    skill, plan = parse_skills("open chrome and search for cats", RUNS)
    assert plan.actions[0].type == "launch_app" and plan.actions[0].target["name"] == "chrome"
    assert plan.actions[0].params["args"][0].startswith("https://www.google.com/search?q=cats")
    assert all(a.type != "open_url" for a in plan.actions)
