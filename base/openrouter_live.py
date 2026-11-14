"""OpenRouter Live Realtime WebSocket wire builders (port of GhostHands app/gemini-wire.js router())."""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from ai.gemini_live import DEFAULT_SYSTEM_INSTRUCTION, DESKTOP_TOOL_DECLARATIONS

ROUTER_LIVE_SAMPLE_RATE = 24000
DEFAULT_ROUTER_LIVE_MODEL = "google/gemini-3.8-live"


def build_router_ws_url(model: str = DEFAULT_ROUTER_LIVE_MODEL) -> str:
    """Build the OpenRouter Live alpha realtime WebSocket URL."""
    return "wss://openrouter.ai/api/alpha/realtime?model=" + urllib.parse.quote(model, safe="")


def build_router_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key.strip()}", "X-Title": "GhostHands GhostHands"}


def build_router_setup(
    instructions: str = DEFAULT_SYSTEM_INSTRUCTION,
    tools: list[dict[str, Any]] | None = None,
    silence_duration_ms: int = 260,
) -> dict[str, Any]:
    tool_list = DESKTOP_TOOL_DECLARATIONS if tools is None else tools
    return {
        "type": "session.update",
        "session": {
            "type": "realtime",
            "output_modalities": ["audio"],
            "instructions": instructions,
            "tools": tool_list,
            "audio": {
                "input": {
                    "format": {"type": "audio/pcm", "rate": ROUTER_LIVE_SAMPLE_RATE},
                    "turn_detection": {"type": "server_vad", "silence_duration_ms": silence_duration_ms},
                }
            },
        },
    }


def build_router_audio(base64_pcm24: str) -> dict[str, Any]:
    return {"type": "input_audio_buffer.append", "audio": base64_pcm24}


def build_router_image(base64_jpeg: str) -> dict[str, Any]:
    return {
        "type": "conversation.item.create",
        "item": {
            "type": "message",
            "role": "user",
            "content": [{"type": "input_image", "image_url": f"data:image/jpeg;base64,{base64_jpeg}"}],
        },
    }


def build_router_text(text: str) -> list[dict[str, Any]]:
    return [
        {
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": text}],
            },
        },
        {"type": "response.create"},
    ]


def parse_router_event(event: dict[str, Any]) -> dict[str, Any]:
    """Normalize an OpenRouter Live server event into GhostHands's unified shape."""
    etype = event.get("type")
    if etype == "session.created":
        return {"setup": True}
    if etype == "session.updated":
        return {"ready": True}
    if etype == "input_audio_buffer.speech_started":
        return {"started": True}
    if etype == "input_audio_buffer.speech_stopped":
        return {"spoken": True}
    if etype == "conversation.item.input_audio_transcription.completed":
        tx = str(event.get("transcript") or "")
        return {"spoken": bool(tx.strip()), "transcript": tx}
    if etype in ("response.output_audio.delta", "response.audio.delta"):
        return {"pcm": [event.get("delta", "")]}
    if etype in ("response.output_audio_transcript.delta", "response.output_text.delta"):
        return {"delta": event.get("delta", "")}
    if etype == "response.done":
        resp = event.get("response") or {}
        status = resp.get("status")
        if status == "cancelled":
            return {"interrupted": True}
        if status != "completed":
            return {"error": True}
        calls = [i for i in (resp.get("output") or []) if i.get("type") == "function_call"]
        out: dict[str, Any] = {}
        if resp.get("usage"):
            out["usage"] = resp["usage"]
        if not calls:
            out["done"] = True
            return out
        parsed = []
        for c in calls:
            args = None
            if c.get("status") == "completed" and c.get("arguments"):
                try:
                    args = json.loads(c["arguments"])
                except json.JSONDecodeError:
                    args = None
            parsed.append({"id": c.get("call_id"), "name": c.get("name"), "args": args})
        out["calls"] = parsed
        return out
    if etype == "error":
        return {"error": True}
    if etype == "openrouter.session.cost":
        return {"cost": event.get("cost_dollars")}
    return {}
