"""Web research helpers for GhostHands (no API key required).

Uses lightweight DuckDuckGo HTML results so the agent can find real links,
show them to the user, and then open/scroll them in the browser.
"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass


@dataclass
class WebLink:
    title: str
    url: str


def _decode_ddg(href: str) -> str:
    # DuckDuckGo often wraps URLs as /l/?uddg=<encoded>
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    qs = urllib.parse.parse_qs(parsed.query)
    if "uddg" in qs and qs["uddg"]:
        return urllib.parse.unquote(qs["uddg"][0])
    return href


def search_web(query: str, max_results: int = 5, timeout: int = 15) -> list[WebLink]:
    """Return top web results for a query (best-effort, no API key)."""
    q = (query or "").strip()
    if not q:
        return []
    url = "https://duckduckgo.com/html/?" + urllib.parse.urlencode({"q": q})
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GhostHands/1.0",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        # Fallback: Bing HTML endpoint (best effort)
        try:
            url2 = "https://www.bing.com/search?" + urllib.parse.urlencode({"q": q})
            req2 = urllib.request.Request(url2, headers=req.headers)
            with urllib.request.urlopen(req2, timeout=timeout) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
        except Exception:
            return []

    links: list[WebLink] = []
    seen: set[str] = set()

    # DuckDuckGo html: <a rel="nofollow" class="result__a" href="...">TITLE</a>
    for m in re.finditer(r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        href = _decode_ddg(m.group(1))
        title = re.sub(r"<[^>]+>", "", m.group(2))
        title = re.sub(r"\s+", " ", title).strip()
        if not href.startswith("http"):
            continue
        if href in seen:
            continue
        # skip duckduckgo internal links
        if "duckduckgo.com" in href:
            continue
        seen.add(href)
        links.append(WebLink(title=title or href, url=href))
        if len(links) >= max_results:
            break

    # Fallback parse for generic anchors
    if not links:
        for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
            href = m.group(1)
            title = re.sub(r"<[^>]+>", "", m.group(2))
            title = re.sub(r"\s+", " ", title).strip()
            if href in seen or any(x in href for x in ["duckduckgo.com", "bing.com", "go.microsoft.com"]):
                continue
            seen.add(href)
            links.append(WebLink(title=title or href, url=href))
            if len(links) >= max_results:
                break
    return links


def format_links(links: list[WebLink]) -> str:
    if not links:
        return "No results found."
    lines = []
    for i, link in enumerate(links, 1):
        lines.append(f"{i}. {link.title}\n   {link.url}")
    return "\n".join(lines)
