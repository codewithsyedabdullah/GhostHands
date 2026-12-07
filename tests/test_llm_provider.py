"""Unit tests for LLM provider (mock + openai selection)."""

from agent.llm_provider import MockProvider, OpenAIProvider, build_provider


def test_mock_provider_produces_notepad_plan() -> None:
    provider = MockProvider()
    plan = provider.plan("Open Notepad and type Hello from GhostHands then save")
    assert plan is not None
    assert plan.goal == "Open Notepad and type Hello from GhostHands then save"
    assert len(plan.actions) >= 1


def test_mock_provider_unsupported_returns_none() -> None:
    provider = MockProvider()
    assert provider.plan("fly to mars") is None


def test_openai_provider_without_key_returns_none() -> None:
    provider = OpenAIProvider(api_key="")
    assert provider.plan("anything") is None


def test_build_provider_defaults_to_mock() -> None:
    provider = build_provider()
    assert isinstance(provider, MockProvider)
