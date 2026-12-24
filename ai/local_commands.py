"""Deterministic instant command matcher backed by DSA PrefixTrie & RingBuffer.

Handles common real-world requests (YouTube playback, Google search, app/folder opening,
fullscreen, tabs, window controls, scrolling, media) in 0 LLM calls so even low-power
AI models never loop or open 10 duplicate tabs.
"""

from __future__ import annotations

import platform
import re
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

from dsa.ring_buffer import RingBuffer
from dsa.trie import PrefixTrie

_SHORTCUT_MAP: dict[str, str] = {
    "new tab": "primary+t",
    "open a new tab": "primary+t",
    "open new tab": "primary+t",
    "close tab": "primary+w",
    "next tab": "ctrl+tab",
    "previous tab": "ctrl+shift+tab",
    "prev tab": "ctrl+shift+tab",
    "last tab": "primary+9",
    "reopen closed tab": "primary+shift+t",
    "refresh": "primary+r",
    "refresh page": "primary+r",
    "reload": "primary+r",
    "reload page": "primary+r",
    "address bar": "primary+l",
    "find on page": "primary+f",
    "zoom in": "primary+=",
    "zoom out": "primary+-",
    "reset zoom": "primary+0",
    "page down": "pagedown",
    "page up": "pageup",
    "select all": "primary+a",
    "copy selection": "primary+c",
    "paste": "primary+v",
    "undo": "primary+z",
    "save": "primary+s",
    "bold the selection": "primary+b",
    "italicize the selection": "primary+i",
    "underline the selection": "primary+u",
    "volume up": "volumeup",
    "volume down": "volumedown",
    "mute": "mute",
    "unmute": "mute",
    "play": "space",
    "pause": "space",
    "play pause": "space",
    "minimize": "win+down",
    "minimize window": "win+down",
    "maximize": "win+up",
    "maximize window": "win+up",
    "close window": "alt+f4",
    "close app": "alt+f4",
    "pause video": "space",
    "resume": "space",
}

_NAV_MAP: dict[str, tuple[str, str]] = {
    "go back": ("primary+[", "alt+left"),
    "go forward": ("primary+]", "alt+right"),
    "switch apps": ("primary+tab", "alt+tab"),
    "scroll to the top": ("primary+up", "ctrl+home"),
    "scroll to the bottom": ("primary+down", "ctrl+end"),
}


def _clean_spoken(text: str) -> str:
    s = text.strip().lower().rstrip(".!?").strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"^(?:hey,?\s+)?(?:ghost\s*hands|ghosthands),?\s+", "", s)
    s = re.sub(r"^(?:can you |could you |please,?\s+)", "", s)
    s = re.sub(r",?\s+please$", "", s)
    return s.strip()


class LocalCommands:
    """Instant O(L) local command resolver using PrefixTrie + RingBuffer scroll memory."""

    def __init__(self, now_fn: Callable[[], float] = time.monotonic) -> None:
        self._now = now_fn
        self._scroll_memory: RingBuffer[tuple[float, int]] = RingBuffer(capacity=8)
        self._trie = PrefixTrie()
        for phrase, chord in _SHORTCUT_MAP.items():
            self._trie.insert(phrase, {"action": "press", "text": chord})
        is_mac = platform.system().lower() == "darwin"
        for phrase, (mac_chord, win_chord) in _NAV_MAP.items():
            self._trie.insert(phrase, {"action": "press", "text": mac_chord if is_mac else win_chord})

    def reset(self) -> None:
        self._scroll_memory.clear()

    def completed(self, step: dict[str, Any]) -> None:
        if step.get("action") == "scroll" and step.get("dy"):
            direction = 1 if int(step["dy"]) > 0 else -1
            self._scroll_memory.append((self._now(), direction))

    def match(self, raw_input: str) -> dict[str, Any] | None:
        raw = (raw_input or "").strip()
        if not raw:
            return None

        from base.websites import web_command

        wc = web_command(raw)
        if wc is not None:
            return wc
        rec_m = re.match(r"^record\s+(\d+)(?:\s+seconds?)?$", raw, flags=re.IGNORECASE)
        if rec_m:
            return {"action": "record", "seconds": int(rec_m.group(1))}

        literal = re.match(r"^(type|label)\s+([\s\S]+)$", raw, flags=re.IGNORECASE)
        if literal:
            act = literal.group(1).lower()
            out: dict[str, Any] = {"action": act, "text": literal.group(2)}
            if act == "label":
                out.update({"x": 500, "y": 400})
            return out

        text = _clean_spoken(raw)

        # 1. Deterministic YouTube playback (0ms, 1 tab, strips filler words!)
        yt_m = re.match(
            r"^(?:open\s+youtube\s+(?:and\s+)?play\s+(.+)|play\s+(.+?)(?:\s+on\s+youtube)?)$",
            text,
        )
        if yt_m and text not in {"play", "play pause"}:
            from tools.web_media import clean_media_query

            raw_q = (yt_m.group(1) or yt_m.group(2) or "").strip()
            if raw_q and not re.match(r"^(?:this|that|it|pause)$", raw_q):
                return {"action": "play_youtube", "query": clean_media_query(raw_q)}

        # 2. Deterministic Google Search (1 tab, no LLM loop!)
        gs_m = re.match(
            r"^(?:search\s+(?:google\s+for|for\s+(.+?)\s+on\s+google)|google\s+(.+)|search\s+(.+?)\s+on\s+google)$",
            text,
        )
        if gs_m:
            q = next((g for g in gs_m.groups() if g), "").strip()
            if not q and text.startswith("search google for "):
                q = text[len("search google for ") :].strip()
            if q:
                return {"action": "open_url", "url": f"https://www.google.com/search?q={urllib.parse.quote_plus(q)}"}

        # 3. Fullscreen intent (verified against foreground window rect before & after)
        if re.match(
            r"^(?:(?:put|make|go|enter|switch)\s+(?:it\s+|this\s+|the\s+video\s+|the\s+screen\s+)?(?:in|to|into)?\s*)?full\s*screen$",
            text,
        ):
            return {"action": "set_fullscreen", "want": True}
        if re.match(r"^(?:exit|leave|close|quit)\s+full\s*screen$", text):
            return {"action": "set_fullscreen", "want": False}

        # 4. 15-second RingBuffer follow-up for "again", "a little more", "another page"
        last_scroll = self._scroll_memory.latest()
        if last_scroll and (self._now() - last_scroll[0]) < 15.0:
            if re.match(r"^(?:a little more|a bit more|scroll a little more)$", text):
                return {"action": "scroll", "dy": last_scroll[1] * 200}
            if re.match(r"^(?:again|once more|keep scrolling|another page|one more page)$", text):
                return {"action": "scroll", "dy": last_scroll[1] * 600}

        # 5. GhostHands-style page / half-page scroll
        page_m = re.match(
            r"^(?:scroll|go|move)\s+(up|down)\s+(?:a\s+|one\s+)?(half\s+(?:a\s+)?|full\s+)?(?:page|screen)$",
            text,
        )
        if page_m:
            direction, kind = page_m.groups()
            dy = 450 if (kind and "half" in kind) else 900
            return {"action": "scroll", "dy": -dy if direction == "up" else dy}

        # 5b. Clear floating text/drawings overlay
        if re.match(r"^(?:clear|remove|hide)\s+(?:the\s+)?(?:overlay|text|name|drawings?)$", text):
            return {"action": "clear_drawings"}

        # 5c. Instant click-through text overlay on ANY window (e.g. "put name Abdullah on my head")
        head_m = re.match(
            r"^(?:put|make|show|write|place|display|overlay)\s+(?:the\s+)?(?:name|text|label)?\s*(.+?)\s+(?:on|over|above)\s+(?:my\s+)?head$",
            text,
        )
        if head_m:
            label = head_m.group(1).strip().strip('"').strip("'")
            if label:
                return {"action": "overlay_text", "text": label.title() if label.islower() else label, "x": 500, "y": 180}

        ov_m = re.match(
            r"^(?:overlay\s+(.+)|(?:put|write|show|display)\s+(?:text\s+|name\s+)?(.+?)\s+on\s+(?:my\s+|the\s+)?screen)$",
            text,
        )
        if ov_m:
            label = (ov_m.group(1) or ov_m.group(2) or "").strip().strip('"').strip("'")
            if label:
                return {"action": "overlay_text", "text": label.title() if label.islower() else label, "x": 500, "y": 240}

        # 6. Instant YouTube search (all natural phrasings -> 0ms, 1 tab!)
        yts_patterns = (
            r"^open\s+youtube\s+(?:and\s+)?(?:search|look\s+up|find)(?:\s+for)?\s+(.+)$",
            r"^(?:search|look\s+up|find)\s+(?:for\s+)?(.+?)\s+(?:on|in)\s+youtube$",
            r"^(?:search|look\s+up|find)\s+youtube\s+(?:for\s+)?(.+)$",
            r"^youtube\s+(?:search|find)\s+(?:for\s+)?(.+)$",
        )
        for pat in yts_patterns:
            yts_m = re.match(pat, text)
            if yts_m:
                q = yts_m.group(1).strip().strip('"').strip("'")
                if q:
                    return {
                        "action": "open_url",
                        "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}",
                    }

        # 6b. Never hijack multi-step commands like "open notepad and type hello" into open_app()
        if re.search(r"\b(?:and|then)\b|[,;]", text):
            return None

        # 6c. 'open <site> on/in chrome/edge/browser' -> 1 tab in 0ms
        site_in_br = re.match(
            r"^open\s+(?:(?:my|the)\s+)?(.+?)\s+(?:on|in)\s+(?:google\s+)?(?:chrome|edge|browser|brave|firefox)$",
            text,
        )
        if site_in_br:
            site = site_in_br.group(1).strip()
            known_sites = {
                "youtube": "https://www.youtube.com",
                "google": "https://www.google.com",
                "gmail": "https://mail.google.com",
                "github": "https://github.com",
                "chatgpt": "https://chatgpt.com",
                "gemini": "https://gemini.google.com",
                "reddit": "https://www.reddit.com",
                "twitter": "https://x.com",
                "x": "https://x.com",
                "instagram": "https://www.instagram.com",
                "whatsapp": "https://web.whatsapp.com",
                "spotify": "https://open.spotify.com",
                "netflix": "https://www.netflix.com",
            }
            if site in known_sites:
                return {"action": "open_url", "url": known_sites[site]}
            if re.match(r"^(?:https?://)?[a-z0-9.-]+\.[a-z]{2,}(?:/.*)?$", site):
                return {"action": "open_url", "url": site}

        # 6d. Unrestricted single-app open command: "open <anything>" (URL or app/folder in 0ms)
        open_m = re.match(r"^open\s+(?:(?:my|the)\s+)?(.+?)(?:\s+folder|\s+directory)?$", text)
        if open_m:
            target = open_m.group(1).strip()
            if re.match(r"^(?:https?://)?[a-z0-9.-]+\.[a-z]{2,}(?:/.*)?$", target):
                return {"action": "open_url", "url": target}
            if target and len(target.split()) <= 4 and not re.search(r"\b(and|then|to|in|on)\b", target):
                # "open code" can mean the app *named* "Open Code"/"OpenCode" as well as VS Code's "code".
                # Hand the launcher the whole phrase so an exact installed-app match wins before the VS Code alias.
                if target == "code":
                    target = "open code"
                return {"action": "open_app", "target": target}

        # 7. Exact Trie lookup O(L)
        trie_hit = self._trie.search(text)
        if trie_hit:
            return dict(trie_hit)

        # 8. Scroll commands
        scroll_m = re.match(
            r"^scroll\s+(up|down)(?:\s+(a little(?: bit)?|a bit|more|again|\d+))?$",
            text,
        )
        if scroll_m:
            direction, amount = scroll_m.groups()
            if amount and amount.startswith("a "):
                dy = 200
            elif not amount or amount in {"more", "again"}:
                dy = 600
            else:
                dy = int(amount)
            return {"action": "scroll", "dy": -dy if direction == "up" else dy}

        # 9. Clicks & screenshots
        if text == "click":
            return {"action": "click"}
        if text in {"double click", "double-click"}:
            return {"action": "double_click"}
        if text in {"right click", "right-click"}:
            return {"action": "right_click"}
        if re.match(r"^(?:take a |copy a )?screenshot$", text):
            return {"action": "screenshot"}

        # 10. Key chord: "press ctrl+t"
        press_m = re.match(r"^press\s+([a-z0-9+.,/\[\]-]+)$", text)
        if press_m:
            return {"action": "press", "text": press_m.group(1)}

        return None
