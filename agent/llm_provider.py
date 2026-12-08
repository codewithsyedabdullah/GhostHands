"""LLM provider abstraction for GhostHands.

No tokens are hardcoded or stored. API keys are read from environment
variables only and never logged or committed.
"""

from __future__ import annotations

import json
import os
import re
from abc import ABC, abstractmethod

from agent.action_schema import ActionPlan

MAX_PLAN_ACTIONS = 80

SYSTEM_PROMPT = """You are GhostHands, a smart Windows desktop automation agent.
You control the real desktop through validated JSON actions only.
Convert the user's instruction into ONE JSON object and reply with JSON only
(no markdown, no commentary):

{"goal": "<short goal>",
 "actions": [{"id": "a0", "type": "<type>", "target": {}, "params": {},
              "risk_level": "low|medium|high", "requires_confirmation": false}]}

Allowed action types and their fields:
- launch_app:   target {"name": "chrome"} or {"name": "notepad.exe"} (can also include params {"args": ["url"]})
- focus_window: target {"title": "<part of window title>"}
- type_text:    params {"text": "<text>"}
- hotkey:       params {"keys": ["ctrl","l"], "repeat": 1}
- press_key:    params {"key": "enter", "repeat": 1}
- click:        target {"x": 100, "y": 200} params {"button":"left","clicks":1}
- scroll:       params {"amount": -800}  (negative = down, positive = up)
- wait:         params {"seconds": 1.0}
- capture:      params {"name": "shot.png"}
- read_text:    params {"path": "<file path>"}
- open_url:     target {"url": "https://..."}   (http/https/file)
- write_file:   params {"path": "<file path>", "content": "<text>"}

Planning rules:
- ids must be unique ("a0", "a1", ...).
- Insert waits after launching apps / opening pages (1-3s as needed).
- Prefer real browser actions for web tasks.
- For "search on google/chrome": launch chrome/open_url to https://www.google.com/search?q=..., wait, then you may scroll.
- For "open top N links": open each URL in a new tab by using launch_app chrome with args [url] OR open_url then ctrl+t is not needed; prefer launching/opening each URL directly.
- For "show me results" include a write_file action to a .txt summary path when useful.
- You may use capture to take screenshots.
- Never output shell commands, code, or destructive actions unless explicitly requested.
- Mark destructive actions (delete/send/submit/purchase) as risk_level "high" and requires_confirmation true.
- Be practical: produce a complete, executable plan.
"""




DECIDE_SYSTEM_PROMPT = """You are GhostHands, an autonomous Windows desktop-control agent.
You receive a GOAL, an OBSERVATION of the current desktop (open windows, OCR text, last action result), and a HISTORY of previous steps.
Decide the SINGLE next action that makes progress toward the goal. Reply with JSON only:

{"done": false, "thought": "<short reasoning>", "action": {...} or null, "reply": "<short status>"}

- done: true when the goal is fully achieved (then no action needed).
- action: ONE validated action object, or null if you cannot proceed.
Allowed action types and fields:
- launch_app:   target {"name": "chrome.exe"} (+ params {"args": ["url"]})
- focus_window: target {"title": "<part of window title>"}
- type_text:    params {"text": "<text>"}
- hotkey:       params {"keys": ["ctrl","l"], "repeat": 1}
- press_key:    params {"key": "enter", "repeat": 1}
- click:        target {"x": 100, "y": 200} params {"button":"left","clicks":1}
- scroll:       params {"amount": -800}  (negative = down, positive = up)
- wait:         params {"seconds": 1.0}
- capture:      params {"name": "shot.png"}
- read_text:    params {"path": "<file path>"}
- open_url:     target {"url": "https://..."}
- write_file:   params {"path": "<file path>", "content": "<text>"}

Rules:
- Start by observing if unsure (capture screenshot / focus_window).
- Prefer real browser actions for web tasks: launch_app chrome, open_url, type_text, hotkey ctrl+t, click, scroll.
- You control the real desktop through validated JSON actions only, one action per reply.
- Never output shell commands, code, or destructive actions unless explicitly requested.
- Be practical: make measurable progress each step.
"""

def resolve_model(base_url: str, model: str) -> str:
    """Swap an OpenAI-only default model for a sensible one on hosts that lack it."""
    if "groq.com" in base_url and (not model or model.startswith(("gpt-", "o1", "o3"))):
        return "llama-3.3-70b-versatile"
    return model


def resolve_stt_model(base_url: str, model: str) -> str:
    if "groq.com" in base_url and (not model or model == "whisper-1"):
        return "whisper-large-v3-turbo"
    return model or "whisper-1"


def http_error_detail(exc: Exception) -> str:
    """Pull the provider's own error message out of an HTTP error (never includes the key)."""
    response = getattr(exc, "response", None)
    if response is None:
        return str(exc)
    try:
        body = response.json()
        err = body.get("error", body)
        message = err.get("message") if isinstance(err, dict) else str(err)
    except Exception:  # noqa: BLE001
        message = (getattr(response, "text", "") or "")[:200]
    return f"HTTP {getattr(response, 'status_code', '?')}: {message}"


class LLMProvider(ABC):
    last_error: str = ""

    @abstractmethod
    def plan(self, instruction: str) -> ActionPlan | None: ...

    def decide_next(self, goal: str, observation: dict, history: list[dict], max_actions: int = 6) -> dict | None:
        """Return next autonomous step as dict: {done, thought, action, reply}.

        action is a single validated action dict or None. done=True means the goal is achieved.
        """
        return None


def parse_plan_json(content: str) -> ActionPlan:
    """Parse a model reply into a validated ActionPlan (tolerates ``` fences)."""
    text = (content or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    plan = ActionPlan.model_validate(json.loads(text))
    if not plan.actions:
        raise ValueError("plan has no actions")
    if len(plan.actions) > MAX_PLAN_ACTIONS:
        raise ValueError(f"plan has too many actions ({len(plan.actions)} > {MAX_PLAN_ACTIONS})")
    ids = [a.id for a in plan.actions]
    if len(set(ids)) != len(ids):
        raise ValueError("plan has duplicate action ids")
    return plan


class OpenAIProvider(LLMProvider):
    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", "") or "https://api.openai.com/v1").rstrip("/")
        self.model = resolve_model(self.base_url, model or os.getenv("LLM_MODEL", "gpt-4o-mini"))
        self.timeout_seconds = timeout_seconds or int(os.getenv("LLM_TIMEOUT_SECONDS", "90"))
        self.last_error = ""

    def plan(self, instruction: str) -> ActionPlan | None:
        self.last_error = ""
        if not self.api_key:
            self.last_error = "LLM_API_KEY is not set; using the offline planner."
            return None
        try:
            import requests

            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0.1,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": instruction},
                    ],
                },
                timeout=self.timeout_seconds,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"] or ""
            return parse_plan_json(content)
        except Exception as exc:  # noqa: BLE001 - never leak the key; report type + message only
            self.last_error = f"LLM planning failed ({self.model}): {http_error_detail(exc)}"
            return None

    def decide_next(self, goal: str, observation: dict, history: list[dict], max_actions: int = 6) -> dict | None:
        self.last_error = ""
        if not self.api_key:
            self.last_error = "LLM_API_KEY is not set; cannot decide autonomously."
            return None
        try:
            import requests

            messages = [
                {"role": "system", "content": DECIDE_SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps({
                    "goal": goal,
                    "observation": observation,
                    "history": history[-max_actions:],
                    "max_actions": max_actions,
                }, ensure_ascii=False)},
            ]
            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "temperature": 0.2, "messages": messages},
                timeout=self.timeout_seconds,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"] or ""
            text = content.strip()
            fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
            if fenced:
                text = fenced.group(1).strip()
            if not text.startswith("{"):
                start, end = text.find("{"), text.rfind("}")
                if start != -1 and end > start:
                    text = text[start:end + 1]
            data = json.loads(text)
            if not isinstance(data, dict):
                return None
            data.setdefault("done", False)
            data.setdefault("thought", "")
            data.setdefault("reply", "")
            return data
        except Exception as exc:
            self.last_error = f"LLM decide failed ({self.model}): {http_error_detail(exc)}"
            return None


class MockProvider(LLMProvider):
    """Offline rule-based planner (no network, no API key)."""

    def plan(self, instruction: str) -> ActionPlan | None:
        from agent.planner import DEFAULT_SAVE_NAME, plan_from_instruction
        from config import RUNS_DIR

        return plan_from_instruction(instruction, RUNS_DIR / DEFAULT_SAVE_NAME)

    def decide_next(self, goal: str, observation: dict, history: list[dict], max_actions: int = 6) -> dict | None:
        """Offline heuristic next step (no API key). Handles common PC tasks."""
        g = (goal or "").lower()
        obs_text = " ".join(str(v) for v in observation.values()) if observation else ""
        # If a web/browser goal and no browser window seen, open chrome first.
        browser_terms = ["chrome", "browser", "search", "google", "open", "link", "website", "youtube"]
        has_browser = any(w in obs_text.lower() for w in ["chrome", "edge", "firefox", "browser"])
        if any(t in g for t in browser_terms) and not has_browser and "chrome" not in g.lower():
            return {"done": False, "thought": "Open Chrome to begin the web task.", "action": {"id": "x0", "type": "launch_app", "target": {"name": "chrome.exe"}}, "reply": "Opening Chrome..."}
        if any(t in g for t in ["calculate", "math", "+", "*", "times"]):
            return {"done": True, "thought": "Math handled by offline skills.", "action": None, "reply": "Use the calculator skill for math."}
        return {"done": True, "thought": "No offline rule matched this goal.", "action": None, "reply": "I need an API key for free-form autonomous control."}


def build_provider(provider_name: str | None = None) -> LLMProvider:
    name = (provider_name or os.getenv("LLM_PROVIDER", "mock")).lower()
    if name in ("openai", "openai_compatible"):
        return OpenAIProvider()
    return MockProvider()
