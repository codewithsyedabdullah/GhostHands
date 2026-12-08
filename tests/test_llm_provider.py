"""LLM provider tests (HTTP mocked - no network, no API key)."""

import json

from agent.llm_provider import MockProvider, OpenAIProvider, build_provider, parse_plan_json

GOOD = {
    "goal": "Open notepad",
    "actions": [{"id": "a0", "type": "launch_app", "target": {"name": "notepad.exe"}}],
}


def test_parse_plan_json_accepts_markdown_fences():
    plan = parse_plan_json("```json\n" + json.dumps(GOOD) + "\n```")
    assert plan.actions[0].type == "launch_app"


def test_parse_plan_json_rejects_unknown_action_type():
    bad = {"goal": "x", "actions": [{"id": "a0", "type": "run_shell", "params": {"cmd": "del *"}}]}
    try:
        parse_plan_json(json.dumps(bad))
    except Exception:
        return
    raise AssertionError("unknown action type must be rejected")


def test_parse_plan_json_rejects_duplicate_ids_and_empty_plans():
    dup = {"goal": "x", "actions": [{"id": "a", "type": "wait"}, {"id": "a", "type": "wait"}]}
    for payload in (dup, {"goal": "x", "actions": []}):
        try:
            parse_plan_json(json.dumps(payload))
        except Exception:
            continue
        raise AssertionError("invalid plan must be rejected")


def test_openai_provider_without_key_returns_none(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    provider = OpenAIProvider(api_key="")
    assert provider.plan("open notepad") is None
    assert "LLM_API_KEY" in provider.last_error


def test_openai_provider_parses_http_response(monkeypatch):
    captured = {}

    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(GOOD)}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["auth"] = headers["Authorization"]
        return FakeResp()

    monkeypatch.setattr("requests.post", fake_post)
    provider = OpenAIProvider(api_key="sk-test", base_url="http://localhost:11434/v1/")
    plan = provider.plan("open notepad")
    assert plan is not None and plan.goal == "Open notepad"
    assert captured["url"] == "http://localhost:11434/v1/chat/completions"


def test_openai_provider_error_never_leaks_key(monkeypatch):
    def fake_post(*args, **kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr("requests.post", fake_post)
    provider = OpenAIProvider(api_key="sk-secret-123")
    assert provider.plan("open notepad") is None
    assert "sk-secret-123" not in provider.last_error


def test_build_provider_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(build_provider(), MockProvider)
    assert isinstance(build_provider("openai"), OpenAIProvider)


def test_groq_gets_a_valid_model_even_if_gpt_default_is_left_in():
    from agent.llm_provider import resolve_model, resolve_stt_model

    base = "https://api.groq.com/openai/v1"
    assert resolve_model(base, "gpt-4o-mini") == "llama-3.3-70b-versatile"
    assert resolve_model(base, "llama-3.1-8b-instant") == "llama-3.1-8b-instant"
    assert resolve_stt_model(base, "whisper-1") == "whisper-large-v3-turbo"
    assert resolve_model("https://api.openai.com/v1", "gpt-4o-mini") == "gpt-4o-mini"


def test_http_errors_show_the_provider_message():
    class Resp:
        status_code = 404

        def json(self):
            return {"error": {"message": "The model `x` does not exist"}}

    class Err(Exception):
        response = Resp()

    from agent.llm_provider import http_error_detail

    assert "does not exist" in http_error_detail(Err("404"))
