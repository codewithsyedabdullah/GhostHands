"""Idle WebSocket recovery & pre-connect retry (port of GhostHands app/live-recovery.js)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

RECOVERABLE_CODES = frozenset({1006, 1011, 1012, 1013, "ECONNRESET", "EPIPE", "ETIMEDOUT"})
RETRYABLE_PRECONNECT_ERRORS = frozenset({"EAI_AGAIN", "ECONNREFUSED", "UND_ERR_CONNECT_TIMEOUT"})


def recover_idle(state: dict[str, Any], code: int | str, reopen: Callable[[], Any]) -> bool:
    """Re-open a lost idle voice connection at most once per 60 seconds.

    Never replays audio, a user message, or a pending tool call.
    """
    now = time.monotonic()
    last = state.get("recovered_at")
    if (
        code not in RECOVERABLE_CODES
        or not state.get("streaming")
        or not state.get("ready")
        or state.get("closed")
        or state.get("turn")
        or state.get("pending")
        or state.get("executing_turn") is not None
        or state.get("speaking") not in (None, False)
        or (last is not None and (now - last) < 60.0)
    ):
        return False
    state["recovered_at"] = now
    state["reconnecting"] = True
    cb = state.get("on_status")
    if callable(cb):
        cb("Reconnecting…")
    reopen()
    return True


def mark_ready(state: dict[str, Any]) -> None:
    """Mark a live connection ready after initial connect or idle recovery."""
    state["ready"] = True
    if not state.get("reconnecting"):
        return
    state["reconnecting"] = False
    cb = state.get("on_status")
    if callable(cb):
        cb("Reconnected · New conversation")


async def retry_pre_connect(
    request_fn: Callable[[], Awaitable[Any]],
    delay_s: float = 0.25,
) -> Any:
    """Retry once on transient pre-connection failures only."""
    try:
        return await request_fn()
    except OSError as exc:
        code = getattr(exc, "strerror", "") or type(exc).__name__
        if not any(tag in str(exc) or tag == code for tag in RETRYABLE_PRECONNECT_ERRORS):
            raise
        await asyncio.sleep(delay_s)
        return await request_fn()
