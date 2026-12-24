"""True SSE streaming chat completions client (ported from GhostHands app/chat-stream.js).

Streams tokens live as they arrive so replies feel instant instead of blocking
until the full response body finishes downloading.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

from ai.providers import normalize_base_url

MAX_STREAM_BYTES = 1024 * 1024


class IncompleteStreamError(RuntimeError):
    """Raised when an SSE stream closes before an explicit finish or [DONE]."""


def iter_sse_events(byte_chunks: Iterator[bytes]) -> Iterator[dict[str, Any]]:
    """Parse raw UTF-8 SSE byte chunks into decoded JSON event payloads."""
    total = 0
    partial = ""
    data_lines: list[str] = []
    last_cr = False

    for chunk in byte_chunks:
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_STREAM_BYTES:
            raise RuntimeError("Model stream response exceeded 1 MB limit.")
        text = chunk.decode("utf-8", errors="replace")
        if last_cr and text.startswith("\n"):
            text = text[1:]
        last_cr = text.endswith("\r")

        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        parts = (partial + normalized).split("\n")
        partial = parts.pop()

        for line in parts:
            if line.startswith("data:"):
                payload = line[5:].lstrip(" ")
                data_lines.append(payload)
            elif line.lower().startswith("event:") and line.split(":", 1)[1].strip().lower() == "error":
                raise RuntimeError("Model stream reported an error event.")
            elif not line and data_lines:
                raw = "\n".join(data_lines).strip()
                data_lines.clear()
                if raw == "[DONE]":
                    return
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise RuntimeError("Invalid JSON frame in model stream.") from exc
                if isinstance(obj, dict):
                    yield obj


def stream_chat_completion(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    api_key: str = "",
    temperature: float = 0.2,
    max_tokens: int = 1024,
    timeout_s: float = 35.0,
    on_token: Callable[[str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> str:
    """OpenAI-compatible SSE streaming call with live token callback."""
    root = normalize_base_url(base_url)
    payload = {
        "model": model.strip(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    req = urllib.request.Request(
        f"{root}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "text/event-stream")
    req.add_header("User-Agent", "GhostHands/0.7-GhostHandsStream")
    if api_key.strip():
        req.add_header("Authorization", f"Bearer {api_key.strip()}")

    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "text/event-stream" not in ctype:
            data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            content = str((choices[0].get("message") or {}).get("content") or "") if choices else ""
            if on_token and content:
                on_token(content)
            return content.strip()

        def _chunks() -> Iterator[bytes]:
            while True:
                if should_stop and should_stop():
                    return
                block = resp.read(2048)
                if not block:
                    break
                yield block

        collected: list[str] = []
        finished = False
        for event in iter_sse_events(_chunks()):
            if should_stop and should_stop():
                break
            if event.get("error"):
                raise RuntimeError("Model stream failed.")
            choices = event.get("choices") or []
            if not choices:
                continue
            choice = choices[0]
            delta = choice.get("delta") or {}
            piece = delta.get("content")
            if isinstance(piece, str) and piece:
                collected.append(piece)
                if on_token:
                    on_token(piece)
            if choice.get("finish_reason") is not None:
                finished = True
                break

        if not finished and not (should_stop and should_stop()) and not collected:
            raise IncompleteStreamError("The model stream ended early.")
        return "".join(collected).strip()
