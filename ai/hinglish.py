"""Fast Devanagari-to-Hinglish romanizer & Roman-Urdu command normalizer (ported from GhostHands app/hinglish.js)."""

from __future__ import annotations

import re
import unicodedata

_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
_NUKTA = {"क": "q", "ख": "kh", "ग": "gh", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f", "य": "y"}
_VOWELS = {
    "अ": "a", "आ": "A", "इ": "i", "ई": "I", "उ": "u", "ऊ": "U",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o",
}
_SIGNS = {
    "ा": "A", "ि": "i", "ी": "I", "ु": "u", "ू": "U",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o",
}
_VIRAMA = "्"
_DOT = "़"
_NASALS = {"ं", "ँ"}

_WORDS = {
    unicodedata.normalize("NFC", k): v
    for k, v in {
        "है": "hai", "हैं": "hain", "मैं": "main", "में": "mein", "नहीं": "nahi",
        "ठीक": "theek", "खोलो": "kholo", "खोल": "khol", "करो": "karo", "दिया": "diya",
        "बंद": "band", "ऊपर": "upar", "नीचे": "neeche", "क्लिक": "click", "स्क्रीन": "screen",
        "यूट्यूब": "YouTube", "सर्च": "search", "वीडियो": "video", "बटन": "button",
        "ओपन": "open", "टाइप": "type", "ब्राउज़र": "browser", "क्रोम": "Chrome",
        "विंडो": "window", "गूगल": "Google", "सेटिंग्स": "settings", "फ़ाइल": "file",
        "फोल्डर": "folder", "ऐप": "app", "लिंक": "link", "पेज": "page", "टैब": "tab",
        "मैसेज": "message", "ईमेल": "email", "ओके": "okay", "प्लीज": "please",
    }.items()
}

_DEVA_RE = re.compile(r"[\u0900-\u097F]+")
_HAS_DEVA_RE = re.compile(r"[\u0900-\u097F]")
_LABIAL_RE = re.compile(r"^(?:p|ph|b|bh|m|f)$")


def _parse_word(word: str) -> list[dict[str, object]]:
    units: list[dict[str, object]] = []
    for ch in word:
        last = units[-1] if units else None
        if ch in _CONSONANTS:
            units.append({"raw": ch, "c": _CONSONANTS[ch], "v": "a*", "initial": False, "nasal": False, "anusvara": False})
        elif ch in _VOWELS:
            units.append({"raw": ch, "c": "", "v": _VOWELS[ch], "initial": True, "nasal": False, "anusvara": False})
        elif ch == _DOT and last and last["raw"] in _NUKTA:
            last["c"] = _NUKTA[str(last["raw"])]
        elif ch in _SIGNS and last and last["c"]:
            last["v"] = _SIGNS[ch]
        elif ch == _VIRAMA and last and last["c"]:
            last["v"] = ""
        elif ch in _NASALS and last:
            last["nasal"] = True
            last["anusvara"] = ch == "ं"
    return units


def _romanize_word(word: str) -> str:
    clean = word.replace("\u200c", "").replace("\u200d", "")
    if clean in _WORDS:
        return _WORDS[clean]
    units = _parse_word(clean)
    if not units:
        return ""
    n = len(units)
    if n > 1 and units[-1]["v"] == "a*" and not units[-1]["nasal"]:
        units[-1]["v"] = ""
    for i in range(n - 2, 0, -1):
        u = units[i]
        if u["v"] == "a*" and not u["nasal"] and u["c"]:
            if units[i - 1]["v"] != "" and units[i + 1]["c"] and units[i + 1]["v"] != "":
                u["v"] = ""
    out: list[str] = []
    for i, u in enumerate(units):
        nxt = units[i + 1] if i + 1 < n else None
        end = i == n - 1
        closed = nxt is not None and nxt["v"] == ""
        c = str(u["c"])
        v = "a" if u["v"] == "a*" else str(u["v"])
        if c == "v" and v not in {"i", "I", "u", "U", "ri"}:
            c = "w"
        if v == "A":
            v = "aa" if (u["initial"] or closed or (u["nasal"] and end)) else "a"
        elif v == "I":
            v = "ee" if closed else "i"
        elif v == "U":
            v = "oo" if (closed or (u["nasal"] and end)) else "u"
        nasal = ""
        if u["nasal"]:
            if v == "e" and end:
                v = "ei"
            nasal = "m" if (u["anusvara"] and nxt and _LABIAL_RE.match(str(nxt["c"]))) else "n"
        out.append(c + v + nasal)
    return "".join(out)


def romanize_hinglish(text: str) -> str:
    """Convert Devanagari speech transcripts into natural Latin-letter Hinglish."""
    if not text or not _HAS_DEVA_RE.search(text):
        return text
    norm = unicodedata.normalize("NFC", text).replace("।", ".").replace("॥", ".")
    return _DEVA_RE.sub(lambda m: _romanize_word(m.group(0)), norm)


_ROMAN_CMD_REPLACEMENTS = (
    (re.compile(r"\b(?:niche|neeche)\s+scroll\s+karo\b", re.I), "scroll down"),
    (re.compile(r"\b(?:upar|oopar)\s+scroll\s+karo\b", re.I), "scroll up"),
    (re.compile(r"^(.+?)\s+(?:kholo|khol\s+do|open\s+karo)$", re.I), r"open \1"),
    (re.compile(r"^(.+?)\s+(?:band\s+karo|close\s+karo)$", re.I), r"close \1"),
)


def normalize_hinglish_command(prompt: str) -> str:
    """Romanize and map common Hinglish/Roman-Urdu commands to fast local English commands."""
    text = romanize_hinglish((prompt or "").strip())
    for pat, repl in _ROMAN_CMD_REPLACEMENTS:
        if pat.search(text):
            text = pat.sub(repl, text).strip()
            break
    return text
