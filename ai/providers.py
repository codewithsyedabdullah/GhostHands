"""OpenAI-compatible provider presets, Base URL normalization, and /models discovery."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from dsa.lru_cache import LRUCache


@dataclass(frozen=True)
class ProviderPreset:
    id: str
    name: str
    base_url: str
    default_model: str
    requires_key: bool = True


PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        id="openai",
        name="OpenAI",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4o-mini",
    ),
    "openrouter": ProviderPreset(
        id="openrouter",
        name="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        default_model="openai/gpt-4o-mini",
    ),
    "deepseek": ProviderPreset(
        id="deepseek",
        name="DeepSeek",
        base_url="https://api.deepseek.com/v1",
        default_model="deepseek-chat",
    ),
    "gemini": ProviderPreset(
        id="gemini",
        name="Google Gemini (OpenAI-Compat)",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_model="gemini-2.5-flash",
    ),
    "anthropic": ProviderPreset(
        id="anthropic",
        name="Anthropic (OpenAI-Compat)",
        base_url="https://api.anthropic.com/v1",
        default_model="claude-3-5-sonnet-latest",
    ),
    "vercel": ProviderPreset(
        id="vercel",
        name="Vercel AI Gateway",
        base_url="https://ai-gateway.vercel.sh/v1",
        default_model="openai/gpt-4o-mini",
    ),
    "ollama": ProviderPreset(
        id="ollama",
        name="Ollama (Local)",
        base_url="http://localhost:11434/v1",
        default_model="qwen2.5-vl:7b",
        requires_key=False,
    ),
    "lmstudio": ProviderPreset(
        id="lmstudio",
        name="LM Studio (Local)",
        base_url="http://localhost:1234/v1",
        default_model="local-model",
        requires_key=False,
    ),
    "custom": ProviderPreset(
        id="custom",
        name="Custom OpenAI-Compatible API",
        base_url="https://api.openai.com/v1",
        default_model="",
        requires_key=True,
    ),
}

_MODEL_CACHE: LRUCache[str, list[str]] = LRUCache(capacity=16)


def normalize_base_url(raw_url: str) -> str:
    """Normalize any OpenAI-compatible base URL (strips trailing endpoint suffixes)."""
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        raise ValueError("Base URL cannot be empty.")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid Base URL: {raw_url!r}")

    for suffix in ("/chat/completions", "/completions", "/models"):
        if cleaned.lower().endswith(suffix):
            cleaned = cleaned[: -len(suffix)].rstrip("/")
            break
    return cleaned


def is_local_url(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def clear_model_cache() -> None:
    """Clear cached model lists (called when provider or API key changes)."""
    global _MODEL_CACHE
    _MODEL_CACHE = LRUCache(capacity=16)


def fetch_models(base_url: str, api_key: str = "", use_cache: bool = True) -> list[str]:
    """Query GET <base_url>/models and return sorted model IDs (keyed by API key hash)."""
    root = normalize_base_url(base_url)
    key_clean = (api_key or "").strip()
    key_hash = hashlib.sha256(key_clean.encode("utf-8")).hexdigest()[:12] if key_clean else "nokey"
    cache_key = f"{root}::{key_hash}"
    if use_cache:
        cached = _MODEL_CACHE.get(cache_key)
        if cached is not None:
            return cached

    req = urllib.request.Request(f"{root}/models", method="GET")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "GhostHands/7.0")
    if key_clean:
        req.add_header("Authorization", f"Bearer {key_clean}")

    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore").strip()[:160]
        except Exception:
            pass
        raise RuntimeError(f"Model fetch failed ({exc.code}): {detail or exc.reason}") from exc
    except Exception as exc:
        raise RuntimeError(f"Could not reach {root}/models: {exc}") from exc

    if isinstance(data, dict):
        items = data.get("data") or data.get("models") or []
    else:
        items = data
    models: list[str] = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                mid = str(item.get("id") or item.get("name") or "").strip()
                if mid:
                    models.append(mid)
            elif isinstance(item, str) and item.strip():
                models.append(item.strip())
    models = sorted(set(models))
    if models:
        _MODEL_CACHE.put(cache_key, models)
    return models
