from agent.skills import parse_skills


def test_web_research_skill_finds_and_opens_links(monkeypatch, tmp_path):
    from agent.web_research import WebLink
    import agent.skills as skills

    def fake_search(query, max_results=5, timeout=15):
        return [
            WebLink(title="Paper One", url="https://example.com/1"),
            WebLink(title="Paper Two", url="https://example.com/2"),
            WebLink(title="Paper Three", url="https://example.com/3"),
        ]

    monkeypatch.setattr(skills, "search_web", fake_search)
    res = parse_skills("open chrome and search AI research papers and show top 3 links and open them and scroll down", tmp_path)
    assert res is not None
    skill, plan = res
    assert "web_research" in skill.name
    assert plan is not None
    types = [a.type for a in plan.actions]
    # should save/show results and open links in chrome and scroll
    assert "write_file" in types
    assert "launch_app" in types
    assert "scroll" in types
    urls = [str(a.params.get("args", [""])[0]) for a in plan.actions if a.type == "launch_app" and a.target.get("name") == "chrome" and a.params.get("args")]
    assert "https://example.com/1" in urls
    assert "https://example.com/2" in urls
    assert "https://example.com/3" in urls
    # report file should be created by write_file action target
    write = next(a for a in plan.actions if a.type == "write_file")
    assert "research_results" in str(write.params.get("path"))
