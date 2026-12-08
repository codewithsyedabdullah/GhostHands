"""Read/write the local .env (API keys and options) - no UI dependencies."""

from __future__ import annotations

import os
from pathlib import Path

from config import BASE_DIR

ENV_PATH = BASE_DIR / ".env"

SETTING_KEYS = (
    "LLM_PROVIDER",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_BASE_URL",
    "GHOSTHANDS_STT_ENGINE",
    "GHOSTHANDS_STT_MODEL",
    "GHOSTHANDS_VOICE_SPEAK_RESPONSES",
    "GHOSTHANDS_VOICE",
    "GHOSTHANDS_PREFER_US_VOICE",
)

PRESETS = {
    "OpenAI": {"LLM_PROVIDER": "openai", "LLM_BASE_URL": "", "LLM_MODEL": "gpt-4o-mini", "GHOSTHANDS_STT_MODEL": "whisper-1"},
    "Groq (free tier)": {
        "LLM_PROVIDER": "openai",
        "LLM_BASE_URL": "https://api.groq.com/openai/v1",
        "LLM_MODEL": "llama-3.3-70b-versatile",
        "GHOSTHANDS_STT_MODEL": "whisper-large-v3-turbo",
    },
    "Ollama (local)": {"LLM_PROVIDER": "openai", "LLM_BASE_URL": "http://localhost:11434/v1", "LLM_MODEL": "llama3.1", "GHOSTHANDS_STT_MODEL": "whisper-1"},
    "Offline only": {"LLM_PROVIDER": "mock"},
}


def read_env(path: Path = ENV_PATH) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def save_env(updates: dict[str, str], path: Path = ENV_PATH, apply_to_process: bool = True) -> None:
    """Update keys in .env (keeps comments and other lines) and in this process."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key in remaining:
            out.append(f"{key}={remaining.pop(key)}")
        else:
            out.append(line)
    out.extend(f"{k}={v}" for k, v in remaining.items())
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    if apply_to_process:
        for k, v in updates.items():
            os.environ[k] = v


def mask_key(key: str) -> str:
    if not key:
        return "(not set)"
    return f"{key[:3]}...{key[-4:]}" if len(key) > 10 else "***"


def check_connection(base_url: str, api_key: str, model: str = "") -> tuple[bool, str]:
    """Check the key (and model name) by listing models - spends no tokens."""
    if not api_key:
        return False, "Enter an API key first."
    from agent.llm_provider import resolve_model

    base = (base_url or "https://api.openai.com/v1").rstrip("/")
    model = resolve_model(base, model)
    try:
        import requests

        resp = requests.get(f"{base}/models", headers={"Authorization": f"Bearer {api_key}"}, timeout=15)
    except Exception as exc:  # noqa: BLE001
        return False, f"Could not reach {base}: {type(exc).__name__}"
    if resp.status_code in (401, 403):
        return False, "The server rejected this key (401/403). Check the key and the provider."
    if resp.status_code != 200:
        return False, f"Server answered HTTP {resp.status_code}. Check the Base URL."
    try:
        ids = sorted(m.get("id", "") for m in resp.json().get("data", []))
    except Exception:  # noqa: BLE001
        ids = []
    if model and ids and model not in ids:
        sample = ", ".join(i for i in ids if "whisper" not in i)[:160]
        return False, f"Key works, but model '{model}' was not found. Try one of: {sample}"
    return True, "Key works" + (f" and model '{model}' is available." if ids else ".")
