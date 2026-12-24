"""Browser controller with strict URL validation (keeps opened tabs alive)."""

from __future__ import annotations

from os_control.launcher import normalize_url, open_url


def browser_open(url: str, timeout_ms: int = 25000) -> dict[str, str]:
    """Validate URL first (preventing 'https://0 links' errors) and open in browser."""
    safe_url = normalize_url(url)
    opened = open_url(safe_url)
    return {"url": opened, "title": opened}
