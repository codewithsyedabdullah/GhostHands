"""Pure-Python OpenAI-compatible Chat Completions client with retries, instant cancellation & hard timeout."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from ai.providers import is_local_url, normalize_base_url

_TRANSIENT_CODES = {429, 500, 502, 503, 504}



def _flatten_messages_to_strings(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert multimodal list content into plain strings for text-only OpenAI-compatible models."""
    out: list[dict[str, Any]] = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            parts = [str(p.get("text", "")) for p in c if isinstance(p, dict) and p.get("type") == "text"]
            out.append({**m, "content": "\n".join(p for p in parts if p).strip()})
        else:
            out.append(m)
    return out



def _is_ollama_url(base_url: str) -> bool:
    low = (base_url or "").lower()
    return is_local_url(low) and ":11434" in low


def _to_ollama_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert OpenAI chat messages (with data:image/... URLs) to Ollama native /api/chat format."""
    out: list[dict[str, Any]] = []
    for m in messages:
        role = str(m.get("role") or "user")
        content = m.get("content")
        if isinstance(content, list):
            texts: list[str] = []
            images: list[str] = []
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text":
                    t = str(part.get("text") or "").strip()
                    if t:
                        texts.append(t)
                elif part.get("type") == "image_url":
                    url_obj = part.get("image_url")
                    url = url_obj.get("url", "") if isinstance(url_obj, dict) else str(url_obj or "")
                    if "," in url:
                        images.append(url.split(",", 1)[1].strip())
                    elif url:
                        images.append(url.strip())
            item: dict[str, Any] = {"role": role, "content": "\n".join(texts)}
            if images:
                item["images"] = images
            out.append(item)
        else:
            out.append({"role": role, "content": str(content or "")})
    return out


class LLMError(RuntimeError):
    """Raised on API auth, quota, rate-limit, or network failures."""


class LLMClient:
    """Zero-dependency OpenAI-compatible HTTP client supporting any Base URL & model."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        model: str = "gpt-4o-mini",
        cloud_timeout_s: float = 35.0,
        local_timeout_s: float = 120.0,
        max_retries: int = 1,
    ) -> None:
        self.base_url = normalize_base_url(base_url)
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout_s = local_timeout_s if is_local_url(self.base_url) else cloud_timeout_s
        self.max_retries = max(0, max_retries)

    def _sleep_cancellable(self, seconds: float, should_stop: Callable[[], bool] | None) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if should_stop and should_stop():
                raise LLMError("Stopped by user.")
            time.sleep(min(0.1, max(0.0, end - time.monotonic())))

    def _single_attempt(
        self,
        req: urllib.request.Request,
        should_stop: Callable[[], bool] | None,
    ) -> tuple[dict[str, Any] | None, int | None, LLMError | None]:
        result_box: dict[str, Any] = {}
        done_evt = threading.Event()

        def _fetch() -> None:
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    result_box["data"] = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                result_box["code"] = exc.code
                if exc.code in {401, 403}:
                    result_box["error"] = LLMError(f"Authentication failed ({exc.code}). Check your API key.")
                elif exc.code == 402:
                    result_box["error"] = LLMError("Provider reports insufficient credits (402).")
                elif exc.code == 429:
                    result_box["error"] = LLMError("Rate limit reached (429). Please try again shortly.")
                elif exc.code in {502, 503, 504}:
                    result_box["error"] = LLMError(
                        f"Upstream model server is temporarily busy ({exc.code}). Please try again or switch model."
                    )
                else:
                    detail = exc.read().decode("utf-8", errors="ignore")[:300]
                    result_box["error"] = LLMError(f"API error {exc.code}: {detail or exc.reason}")
            except Exception as exc:
                result_box["error"] = LLMError(f"Request to {self.base_url} failed: {exc}")
            finally:
                done_evt.set()

        threading.Thread(target=_fetch, daemon=True).start()

        deadline = time.monotonic() + self.timeout_s + 2.0
        while not done_evt.wait(timeout=0.1):
            if should_stop and should_stop():
                raise LLMError("Stopped by user.")
            if time.monotonic() >= deadline:
                return None, 504, LLMError(f"Timed out waiting for {self.model} after {int(self.timeout_s)}s.")

        return result_box.get("data"), result_box.get("code"), result_box.get("error")

    def chat(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 1024,
        should_stop: Callable[[], bool] | None = None,
    ) -> str:
        if should_stop and should_stop():
            raise LLMError("Stopped by user.")
        if not self.model:
            raise LLMError("No model selected. Open Settings and choose or fetch a model.")

        if _is_ollama_url(self.base_url):
            ollama_root = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
            o_msgs = _to_ollama_messages(messages)
            # Qwen3/Qwen3-VL builds that ignore top-level `think: false` still respect `/no_think`
            if "qwen3" in self.model.lower() and o_msgs:
                last_c = str(o_msgs[-1].get("content") or "")
                if "/no_think" not in last_c:
                    o_msgs[-1]["content"] = (last_c + "\n/no_think").strip()
            ollama_payload = {
                "model": self.model,
                "messages": o_msgs,
                "stream": False,
                "think": False,
                "keep_alive": "30m",
                "options": {
                    "temperature": min(temperature, 0.15),
                    "num_predict": min(max_tokens, 320),
                    "num_ctx": 2048,
                },
            }
            ollama_body = json.dumps(ollama_payload).encode("utf-8")
            ollama_req = urllib.request.Request(
                f"{ollama_root}/api/chat",
                data=ollama_body,
                method="POST",
            )
            ollama_req.add_header("Content-Type", "application/json")
            ollama_req.add_header("User-Agent", "GhostHands/7.0")
            raw_o, code_o, err_o = self._single_attempt(ollama_req, should_stop)
            if err_o is None and raw_o is not None:
                msg_o = raw_o.get("message") or {}
                content_o = str(msg_o.get("content") or "").strip()
                if content_o:
                    return content_o
            # If Ollama returned 400 (e.g. older version without `think`), retry once without `think`
            if code_o == 400 and "think" in str(err_o or "").lower():
                ollama_payload.pop("think", None)
                ollama_req = urllib.request.Request(
                    f"{ollama_root}/api/chat",
                    data=json.dumps(ollama_payload).encode("utf-8"),
                    method="POST",
                )
                ollama_req.add_header("Content-Type", "application/json")
                ollama_req.add_header("User-Agent", "GhostHands/7.0")
                raw_o, code_o, err_o = self._single_attempt(ollama_req, should_stop)
                if err_o is None and raw_o is not None:
                    msg_o = raw_o.get("message") or {}
                    content_o = str(msg_o.get("content") or "").strip()
                    if content_o:
                        return content_o
            if err_o is not None and code_o not in {404}:
                raise err_o

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        body = json.dumps(payload).encode("utf-8")

        last_error: LLMError | None = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=body,
                method="POST",
            )
            req.add_header("Content-Type", "application/json")
            req.add_header("User-Agent", "GhostHands/7.0")
            if self.api_key:
                req.add_header("Authorization", f"Bearer {self.api_key}")

            raw, code, err = self._single_attempt(req, should_stop)
            if err is None and raw is not None:
                choices = raw.get("choices") or []
                if not choices:
                    raise LLMError("Model returned no choices.")
                message = choices[0].get("message") or {}
                content = message.get("content") or ""
                if isinstance(content, list):
                    parts = [p.get("text", "") for p in content if isinstance(p, dict)]
                    content = "\n".join(parts)
                return str(content).strip()

            last_error = err or LLMError("Unknown API error.")
            err_lower = str(last_error).lower()
            if code == 400 and ("must be a string" in err_lower or "image_url" in err_lower or "multimodal" in err_lower):
                flat = _flatten_messages_to_strings(payload["messages"])
                if flat != payload["messages"]:
                    payload["messages"] = flat
                    body = json.dumps(payload).encode("utf-8")
                    continue
            if code in _TRANSIENT_CODES and attempt < self.max_retries:
                self._sleep_cancellable(1.0 * (2 ** attempt), should_stop)
                continue
            raise last_error

        raise last_error or LLMError("Request failed.")

    def list_models(self) -> list[str]:
        """Fetch available model IDs from /models (with Ollama /api/tags fallback)."""
        from ai.providers import fetch_models

        try:
            models = fetch_models(self.base_url, api_key=self.api_key, use_cache=False)
            if models:
                return models
        except Exception as first_err:
            if is_local_url(self.base_url) and self.base_url.endswith("/v1"):
                tags_url = self.base_url[:-3] + "/api/tags"
                try:
                    req = urllib.request.Request(tags_url, method="GET")
                    req.add_header("Accept", "application/json")
                    with urllib.request.urlopen(req, timeout=6.0) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    models = [str(m.get("name") or "").strip() for m in (data.get("models") or []) if isinstance(m, dict)]
                    models = sorted(set(m for m in models if m))
                    if models:
                        return models
                except Exception:
                    pass
            raise first_err
        return []
