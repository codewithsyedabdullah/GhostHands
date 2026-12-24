"""GhostHands provider catalog, live model defaults, voices, and review modes."""

from __future__ import annotations

import re

REVIEW_MODES = ("all", "matters", "clicks", "never", "automatic")

PROVIDER_NAMES: dict[str, str] = {
    "gemini": "Gemini Live · Google AI Studio",
    "api": "OpenAI API · Realtime",
    "routerlive": "OpenRouter Live",
    "openrouter": "OpenRouter API",
    "vercel": "Vercel AI Gateway",
    "deepseek": "DeepSeek API",
    "trustedrouter": "TrustedRouter",
    "ollama": "Ollama · Local",
    "studio": "MonstarX Studio · Local",
    "minicpm": "MiniCPM Live · Local",
    "chatgpt": "ChatGPT subscription · Codex",
    "custom": "OpenAI-compatible API",
}

PROVIDER_BASE_URLS: dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "api": "https://api.openai.com/v1",
    "routerlive": "https://openrouter.ai/api/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "vercel": "https://ai-gateway.vercel.sh/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "trustedrouter": "https://api.trustedrouter.ai/v1",
    "ollama": "http://127.0.0.1:11434/v1",
    "studio": "http://127.0.0.1:8080/v1",
    "minicpm": "http://127.0.0.1:8000/v1",
    "chatgpt": "https://api.openai.com/v1",
    "custom": "",
}

PROVIDER_ENV_VARS: dict[str, str] = {
    "api": "OPENAI_API_KEY",
    "vercel": "AI_GATEWAY_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "custom": "GHOSTHANDS_CUSTOM_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "trustedrouter": "TRUSTEDROUTER_API_KEY",
    "routerlive": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
}

REPLY_VOICES: dict[str, tuple[str, ...]] = {
    "api": (
        "marin", "cedar", "alloy", "ash", "ballad",
        "coral", "echo", "sage", "shimmer", "verse",
    ),
    "gemini": (
        "", "Kore", "Puck", "Aoede", "Zephyr",
        "Charon", "Fenrir", "Leda", "Orus", "Sulafat",
    ),
}

LIVE_MODELS: dict[str, tuple[str, ...]] = {
    "gemini": ("gemini-4-live", "gemini-live-1", "gemini-3.8-live"),
    "routerlive": ("google/gemini-3.8-live",),
}

DEFAULT_MODELS: dict[str, str] = {
    "api": "gpt-realtime-2.1",
    "vercel": "google/gemini-4-neon-fast",
    "deepseek": "deepseek-flash",
    "custom": "",
    "openrouter": "google/gemini-4-neon",
    "trustedrouter": "anthropic/claude-haiku-5.5",
    "gemini": "gemini-4-live",
    "routerlive": "google/gemini-3.8-live",
    "ollama": "qwen3-vl:2b-instruct",
    "studio": "",
    "minicpm": "MiniCPM-o 4.5",
    "chatgpt": "gpt-6.3-astra",
}

_MODEL_ID_RE = re.compile(r"^[~a-zA-Z0-9._:/-]{1,160}$")


def get_reply_voice(provider: str, saved_voice: str = "") -> str | None:
    """Return a valid voice preset for the provider, or None if not supported."""
    choices = REPLY_VOICES.get(provider)
    if not choices:
        return None
    return saved_voice if saved_voice in choices else choices[0]


def valid_model(provider: str, model: str) -> bool:
    """Validate a model identifier for the given provider."""
    if not isinstance(model, str):
        return False
    m = model.strip()
    if not m:
        return False
    if provider == "minicpm":
        return m == DEFAULT_MODELS["minicpm"]
    if provider == "custom":
        return len(m) <= 256 and all(ord(ch) >= 32 for ch in m)
    return bool(_MODEL_ID_RE.match(m))


def is_live_only_model(model: str | None) -> bool:
    """Return True for WebSocket-only Live/Realtime models that cannot use REST chat/completions."""
    m = (model or "").strip().lower()
    if m.startswith("models/"):
        m = m[7:]
    if not m:
        return False
    all_live = {x.lower() for tup in LIVE_MODELS.values() for x in tup}
    return m in all_live or "live" in m and m.startswith(("gemini-", "google/gemini-")) or "realtime" in m
