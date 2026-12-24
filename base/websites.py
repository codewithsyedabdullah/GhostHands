"""Strict public HTTPS website validator (port of GhostHands app/websites.js)."""

from __future__ import annotations

import re
from typing import Any

_BLOCKED_TLDS = frozenset({
    "exe", "cmd", "bat", "msi", "ps1", "lnk", "app", "local",
    "internal", "localhost", "test", "invalid", "lan", "home", "arpa", "onion",
})
_HOST_RE = re.compile(r"^[a-z0-9.-]+$")
_TLD_RE = re.compile(r"^[a-z]{2,63}$")
_WEB_CMD_RE = re.compile(r"^(?:visit|va sur|go to) (https://[a-z0-9.-]+/?)$", re.I)


def parse_website(value: str | None) -> dict[str, str] | None:
    """Validate a public-looking HTTPS origin with no path, query, port, or creds."""
    if not isinstance(value, str) or len(value) > 270:
        return None
    text = value.strip().lower()
    host = re.sub(r"^https://", "", text).rstrip("/")
    if "." not in host or len(host) > 253 or not _HOST_RE.match(host):
        return None
    labels = host.split(".")
    if not _TLD_RE.match(labels[-1]) or labels[-1] in _BLOCKED_TLDS:
        return None
    if any(
        not label
        or len(label) > 63
        or label.startswith("-")
        or label.endswith("-")
        or label.startswith("xn--")
        for label in labels
    ):
        return None
    return {"action": "open_url", "url": f"https://{host}/", "text": f"https://{host}/"}


def web_command(text: str) -> dict[str, Any] | None:
    """Parse explicit 'visit https://...' / 'go to https://...' commands."""
    m = _WEB_CMD_RE.match((text or "").strip())
    if m:
        return parse_website(m.group(1))
    return None
