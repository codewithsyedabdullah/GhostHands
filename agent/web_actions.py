"""Offline web actions for GhostHands (Teammate 3: Perception & Automation).

Navigate to real pages, extract links/text, and click elements visible on screen.
Works with NO API key using plain HTTP + PyAutoGUI + optional RapidOCR.

No secrets are hardcoded. All network calls are best-effort and read-only.
"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


def _fetch(url: str, timeout: int = 15) -> str:
    """Best-effort GET. Returns HTML text or empty string on failure."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            enc = resp.headers.get_content_charset() or "utf-8"
            return data.decode(enc, errors="ignore")
    except Exception:  # noqa: BLE001 - network is best-effort
        return ""


def _strip_tags(html: str) -> str:
    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&[a-z]+;", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _links(html: str, base_url: str = "") -> list[dict[str, str]]:
    """Extract (text, url) anchor pairs from HTML."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        href = m.group(1).strip()
        text = re.sub(r"<[^>]+>", " ", m.group(2))
        text = re.sub(r"\s+", " ", text).strip()
        if not href or href.startswith("#"):
            continue
        full = urllib.parse.urljoin(base_url or "https://example.com", href)
        if full in seen:
            continue
        seen.add(full)
        out.append({"text": text, "url": full})
    return out


@dataclass
class WebPage:
    url: str
    title: str = ""
    text: str = ""
    links: list[dict[str, str]] = field(default_factory=list)


def fetch_page(url: str, timeout: int = 15) -> WebPage:
    """Fetch a page and return its title, visible text, and links."""
    html = _fetch(url, timeout=timeout)
    page = WebPage(url=url)
    if not html:
        return page
    tm = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if tm:
        page.title = re.sub(r"\s+", " ", tm.group(1)).strip()
    page.text = _strip_tags(html)
    page.links = _links(html, url)
    return page


# ------------------------------------------------------------------ site skills


def github_trending(max_repos: int = 5) -> list[dict[str, str]]:
    """Return top trending GitHub repositories: [{name, url, description}]."""
    html = _fetch("https://github.com/trending")
    if not html:
        return []
    repos: list[dict[str, str]] = []
    # GitHub trending wraps each repo in an <article class="Box-row"> ... </article>
    for block in re.finditer(r"<article[^>]*class=\"[^\"]*Box-row[^\"]*\"(.*?)</article>", html, re.S | re.I):
        block_html = block.group(0)
        name_m = re.search(r'<h1[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block_html, re.S | re.I)
        if not name_m:
            continue
        href = name_m.group(1).strip()
        name = re.sub(r"<[^>]+>", "", name_m.group(2))
        name = re.sub(r"\s+", " ", name).strip().replace(" / ", "/")
        desc_m = re.search(r'<p[^>]*>(.*?)</p>', block_html, re.S | re.I)
        desc = ""
        if desc_m:
            desc = re.sub(r"<[^>]+>", " ", desc_m.group(1))
            desc = re.sub(r"\s+", " ", desc).strip()
        url = "https://github.com" + href if href.startswith("/") else href
        repos.append({"name": name, "url": url, "description": desc})
        if len(repos) >= max_repos:
            break
    return repos


# ------------------------------------------------------------------ screen grounding (mouse actually moves/clicks)


def _capture_and_ocr() -> list[dict[str, Any]]:
    """Capture screen and OCR it. Returns list of {text, x, y, w, h}."""
    try:
        from perception.ocr import extract_text, is_ocr_available
        from perception.screen_capture import capture_screenshot

        if not is_ocr_available():
            return []
        shot = capture_screenshot(f"ground_{__import__('time').time()}.png")
        result = extract_text(shot)
        boxes: list[dict[str, Any]] = []
        for b in (result.boxes or []):
            box = b.get("box") or []
            if len(box) < 4:
                continue
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            boxes.append(
                {
                    "text": b.get("text", ""),
                    "x": int(min(xs)),
                    "y": int(min(ys)),
                    "w": int(max(xs) - min(xs)),
                    "h": int(max(ys) - min(ys)),
                    "confidence": b.get("confidence", 0.0),
                }
            )
        return boxes
    except Exception:  # noqa: BLE001
        return []


def find_text_on_screen(substring: str) -> dict[str, Any] | None:
    """Find the first OCR box whose text contains `substring` (case-insensitive)."""
    sub = substring.lower()
    for b in _capture_and_ocr():
        if sub in b["text"].lower():
            return b
    return None


def click_text_on_screen(substring: str) -> dict[str, Any]:
    """Click the center of the first screen element whose OCR text contains `substring`."""
    box = find_text_on_screen(substring)
    if box is None:
        return {"ok": False, "message": f"Could not find '{substring}' on screen (OCR)."}
    try:
        from execution.mouse import click

        cx = box["x"] + box["w"] // 2
        cy = box["y"] + box["h"] // 2
        click(cx, cy)
        return {
            "ok": True,
            "message": f"Clicked '{substring}' at ({cx}, {cy})",
            "x": cx,
            "y": cy,
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"Click failed: {exc}"}


def type_text_on_screen(text: str) -> dict[str, Any]:
    """Type `text` into the currently focused field (keyboard)."""
    try:
        from execution.keyboard import type_text

        type_text(text, interval=0.02)
        return {"ok": True, "message": f"Typed {len(text)} chars"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"Type failed: {exc}"}


# ------------------------------------------------------------------ convenience: save extracted text to a file


def save_text(path: str | Path, content: str) -> dict[str, Any]:
    """Write `content` to `path` (full access by default)."""
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return {"ok": True, "message": f"Wrote {p}", "path": str(p)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"Write failed: {exc}"}
