"""LLM provider abstraction for GhostHands (Teammate A).

No tokens are hardcoded or stored. API keys are read from environment
variables only and never logged or committed.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod

from agent.action_schema import ActionPlan


class LLMProvider(ABC):
    @abstractmethod
    def plan(self, instruction: str) -> ActionPlan | None:
        ...


class OpenAIProvider(LLMProvider):
    def __init__(
        self,
        model: str = "gpt-4o-mini",
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: int = 60,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.base_url = base_url or os.getenv("LLM_BASE_URL", "")
        self.timeout_seconds = timeout_seconds

    def plan(self, instruction: str) -> ActionPlan | None:
        if not self.api_key:
            return None
        try:
            from openai import OpenAI  # type: ignore

            client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url or None,
                timeout=self.timeout_seconds,
            )
            system = (
                "You are GhostHands, a Windows desktop automation agent. "
                "Convert the user's instruction into a JSON ActionPlan: a goal "
                "plus a list of validated actions. Allowed action types: "
                "launch_app, focus_window, click, type_text, hotkey, scroll, "
                "wait, capture, read_text. Respond with JSON only."
            )
            resp = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": instruction},
                ],
                temperature=0.1,
            )
            content = resp.choices[0].message.content or ""
            import json

            data = json.loads(content)
            return ActionPlan.model_validate(data)
        except Exception:
            return None


class MockProvider(LLMProvider):
    def plan(self, instruction: str) -> ActionPlan | None:
        from agent.planner import plan_from_instruction

        return plan_from_instruction(instruction)


def build_provider(provider_name: str | None = None) -> LLMProvider:
    name = (provider_name or os.getenv("LLM_PROVIDER", "mock")).lower()
    if name == "openai":
        return OpenAIProvider()
    return MockProvider()
