"""Deterministic YouTube & Web Media launcher (opens 1 tab and auto-plays)."""

from __future__ import annotations

import re
import urllib.parse
import urllib.request

from os_control.launcher import open_url

_VIDEO_RENDERER_RE = re.compile(r'"videoRenderer"\s*:\s*\{\s*"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"')
_WATCH_HREF_RE = re.compile(r'/watch\?v=([A-Za-z0-9_-]{11})')
_VIDEO_ID_RE = re.compile(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"')
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

_FILLER_WORDS_RE = re.compile(
    r"\b(?:me|a\s+song|any\s+song|some\s+music|a\s+video|song|music|video|on\s+youtube|youtube|please)\b",
    re.I,
)


def clean_media_query(query: str) -> str:
    """Strip conversational filler like 'me a song on youtube of kanye west' -> 'kanye west'."""
    q = _FILLER_WORDS_RE.sub(" ", (query or "").strip())
    q = re.sub(r"^(?:of|by|from|for|to)\s+", "", q.strip(), flags=re.I)
    q = re.sub(r"\s+(?:of|by|from|for)$", "", q.strip(), flags=re.I)
    q = re.sub(r"\s+", " ", q).strip()
    return q or "top trending music video"


def resolve_youtube_video_url(query: str, timeout_s: float = 4.0) -> str:
    """Resolve a song/artist/video query to the first watch?v=...&autoplay=1 URL."""
    clean = clean_media_query(query)
    search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(clean)}"
    try:
        req = urllib.request.Request(
            search_url,
            headers={
                "User-Agent": _UA,
                "Accept-Language": "en-US,en;q=0.9",
                "Cookie": "SOCS=CAI",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            html = resp.read(1_500_000).decode("utf-8", errors="ignore")
        for pat in (_VIDEO_RENDERER_RE, _WATCH_HREF_RE, _VIDEO_ID_RE):
            match = pat.search(html)
            if match:
                return f"https://www.youtube.com/watch?v={match.group(1)}&autoplay=1"
    except Exception:
        pass
    return search_url


def play_youtube(query: str) -> str:
    """Open YouTube in ONE tab and play the requested song/video."""
    url = resolve_youtube_video_url(query)
    open_url(url)
    return f"Playing {clean_media_query(query)}"
