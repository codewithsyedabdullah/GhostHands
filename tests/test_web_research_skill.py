from agent.skills import parse_skills


def test_web_research_skill_extracts_and_opens(monkeypatch, tmp_path):
    # "search AI research papers" -> web_research: extract google page, save file,
    # launch chrome, scroll.
    res = parse_skills("open chrome and search AI research papers and show top links and open them and scroll down", tmp_path)
    assert res is not None
    skill, plan = res
    assert "web_research" in skill.name
    assert plan is not None
    types = [a.type for a in plan.actions]
    assert "extract_web" in types
    assert "write_file" in types
    assert "launch_app" in types
    assert "scroll" in types
    # write_file targets a .txt report in runs
    write = next(a for a in plan.actions if a.type == "write_file")
    assert write.params["path"].endswith(".txt")


def test_github_trending_skill(monkeypatch, tmp_path):
    # "open github trending repositories" -> extract github.com/trending, save, open chrome
    res = parse_skills("open github find trending repositories", tmp_path)
    assert res is not None
    skill, plan = res
    assert "web_research" in skill.name
    types = [a.type for a in plan.actions]
    assert "extract_web" in types
    assert "launch_app" in types
    # chrome should be launched with the trending URL
    chrome = next(a for a in plan.actions if a.type == "launch_app" and a.target.get("name") == "chrome")
    assert "github.com/trending" in str(chrome.params.get("args", []))


def test_open_app_still_works():
    # Plain "open notepad" must NOT be intercepted by web_research.
    parsed = __import__("agent.skills", fromlist=["parse_skills"]).parse_skills("open notepad", __import__("pathlib").Path("runs"))
    assert parsed is not None
    skill, plan = parsed
    assert skill.name == "open_app"
