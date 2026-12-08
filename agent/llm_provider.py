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
- click_text:   params {"text": "<text on screen>"}   (uses OCR to find and click visible text)
- extract_web:  params {"url": "<url>"}   (fetch a page server-side and extract title/text/links)

Planning rules:
- ids must be unique ("a0", "a1", ...).
- Insert waits after launching apps / opening pages (1-3s as needed).
- Prefer real browser actions for web tasks.
- For "search on google/chrome": launch chrome/open_url to https://www.google.com/search?q=..., wait, then you may scroll.
- For "open top N links": open each URL by launch_app chrome with args [url], then click_text to click links on screen.
- For "show me results" include a write_file action to a .txt summary path when useful.
- Use extract_web to pull page text/links server-side, then write_file to save names.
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
- click_text:   params {"text": "<text on screen>"}   (uses OCR to find and click visible text)
- extract_web:  params {"url": "<url>"}   (fetch a page server-side and extract title/text/links)

Rules:
- Start by observing if unsure (capture screenshot / focus_window).
- Prefer real browser actions for web tasks: launch_app chrome, open_url, type_text, hotkey ctrl+t, click, scroll.
- Use extract_web to pull page text/links server-side, then write_file to save names.
- Use click_text to click links/buttons visible on screen (the mouse moves and clicks for real).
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


def _offline_decide_next(
    goal: str,
    history: list[dict],
    max_actions: int = 6,
    _cache: dict | None = None,
) -> dict:
    """Shared offline next-step decider used by both providers as a fallback.

    Compiles the instruction into an offline skill plan (via ``parse_skills``)
    and returns one action per call, keyed by goal so the ReAct loop can execute
    web actions step by step with no working LLM.
    """
    if _cache is None:
        _cache = {}
    from agent.skills import parse_skills

    goal_l = (goal or "").lower()
    cache_key = goal_l
    if _cache.get("goal") != cache_key:
        _cache["goal"] = cache_key
        from config import RUNS_DIR

        parsed = parse_skills(goal, RUNS_DIR)
        actions: list[dict] = []
        if parsed is not None:
            _skill, plan = parsed
            if plan is not None:
                for a in plan.actions:
                    d = a.model_dump()
                    d["id"] = d.get("id") or f"x{len(actions)}"
                    actions.append(d)
        _cache["actions"] = actions

    actions = _cache.get("actions", [])
    attempted = len(history) if history else 0

    if not actions or attempted >= len(actions):
        return {
            "done": True,
            "thought": "Offline plan complete.",
            "action": None,
            "reply": "Finished the offline steps.",
        }

    nxt = actions[attempted]
    if nxt.get("type") == "click_text":
        try:
            from perception.ocr import is_ocr_available

            if not is_ocr_available():
                return {
                    "done": False,
                    "thought": "OCR not available, skipping screen click.",
                    "action": None,
                    "reply": "Skipping screen click (install rapidocr-onnxruntime for OCR clicking).",
                }
        except Exception:
            pass
    thought = {
        "launch_app": f"Launching {nxt.get('target', {}).get('name') or nxt.get('params', {}).get('name') or 'app'}",
        "extract_web": f"Extracting {nxt.get('params', {}).get('url') or nxt.get('target', {}).get('url')}",
        "write_file": "Saving results to a file.",
        "click_text": "Clicking visible text on screen.",
        "wait": "Waiting for the page to load.",
        "scroll": "Scrolling the page.",
    }.get(nxt.get("type"), "Running step.")
    return {
        "done": False,
        "thought": thought,
        "action": nxt,
        "reply": f"Step {attempted + 1}/{len(actions)}: {thought}",
    }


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
            # No key -> fall back to offline skill execution.
            return _offline_decide_next(goal, history, max_actions)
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
                raise ValueError("LLM did not return a JSON object")
            data.setdefault("done", False)
            data.setdefault("thought", "")
            data.setdefault("reply", "")
            # If the LLM has nothing useful to do, fall back to offline steps.
            if data.get("done") and data.get("action") is None:
                return data
            if not data.get("action"):
                return _offline_decide_next(goal, history, max_actions)
            return data
        except Exception as exc:
            self.last_error = f"LLM decide failed ({self.model}): {http_error_detail(exc)}"
            # Fall back to offline skill execution instead of stalling.
            return _offline_decide_next(goal, history, max_actions)


class MockProvider(LLMProvider):
    """Offline rule-based planner (no network, no API key).

    Decides one autonomous step at a time by compiling the instruction into an
    offline skill plan (via ``parse_skills``) and returning one action per call,
    so the ReAct loop can execute web actions step by step with no API key.
    """

    def plan(self, instruction: str) -> ActionPlan | None:
        from agent.planner import DEFAULT_SAVE_NAME, plan_from_instruction
        from config import RUNS_DIR

        return plan_from_instruction(instruction, RUNS_DIR / DEFAULT_SAVE_NAME)

    def decide_next(self, goal: str, observation: dict, history: list[dict], max_actions: int = 6) -> dict | None:
        """Offline next-step decider (no network, no API key)."""
        self.last_error = ""
        return _offline_decide_next(goal, history, max_actions)


def build_provider(provider_name: str | None = None) -> LLMProvider:
    name = (provider_name or os.getenv("LLM_PROVIDER", "mock")).lower()
    if name in ("openai", "openai_compatible"):
        return OpenAIProvider()
    return MockProvider()
