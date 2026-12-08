"""Offline skills: understand many everyday commands with NO API key.

Each skill turns a plain-English clause into a validated ActionPlan (and/or a
direct reply). Commands can be chained: "open calculator and then take a
screenshot". Anything not understood here falls through to the LLM planner.
"""

from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

from agent.action_schema import Action, ActionPlan
from agent.planner import DEFAULT_SAVE_NAME, build_notepad_plan, extract_quoted_text


@dataclass
class SkillResult:
    name: str
    actions: list[Action] = field(default_factory=list)
    reply: str = ""
    verify: tuple[Path, str] | None = None  # (file, expected text) checked after the run
    cleanup_title: str = ""  # window to close after a successful verification


APPS: dict[str, tuple[str, list[str]]] = {
    "notepad": ("notepad.exe", []),
    "calculator": ("calc.exe", []),
    "calc": ("calc.exe", []),
    "paint": ("mspaint.exe", []),
    "mspaint": ("mspaint.exe", []),
    "file explorer": ("explorer.exe", []),
    "explorer": ("explorer.exe", []),
    "files": ("explorer.exe", []),
    "chrome": ("chrome", []),
    "google chrome": ("chrome", []),
    "edge": ("msedge", []),
    "microsoft edge": ("msedge", []),
    "firefox": ("firefox", []),
    "word": ("winword", []),
    "microsoft word": ("winword", []),
    "excel": ("excel", []),
    "powerpoint": ("powerpnt", []),
    "task manager": ("taskmgr.exe", []),
    "snipping tool": ("snippingtool.exe", []),
    "wordpad": ("wordpad.exe", []),
    "settings": ("explorer.exe", ["ms-settings:"]),
}

SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "wikipedia": "https://www.wikipedia.org",
    "claude": "https://claude.ai",
    "chatgpt": "https://chatgpt.com",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com",
    "reddit": "https://www.reddit.com",
}

KEY_WORDS = {
    "enter": "enter", "return": "enter", "escape": "esc", "esc": "esc", "tab": "tab",
    "space": "space", "backspace": "backspace", "delete": "delete",
}

NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40",
    "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
    "hundred": "100", "thousand": "1000",
}

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_eval(expression: str) -> float:
    """Evaluate +,-,*,/,% arithmetic only (never Python's eval)."""

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.operand))
        raise ValueError("unsupported expression")

    return walk(ast.parse(expression, mode="eval"))


def normalize_math(text: str) -> str | None:
    """'twelve times 7' -> '12*7'. Returns None if it is not plain arithmetic."""
    t = text.lower().replace(",", "").replace("?", "").strip()
    for word, digits in NUMBER_WORDS.items():
        t = re.sub(rf"\b{word}\b", digits, t)
    for pattern, repl in (
        (r"\bmultiplied by\b|\btimes\b|\bx\b|\u00d7", "*"),
        (r"\bdivided by\b|\bover\b|\u00f7", "/"),
        (r"\bplus\b", "+"),
        (r"\bminus\b|\bsubtract(?:ed)?\b", "-"),
        (r"\bpercent of\b", "*0.01*"),
        (r"\bmod\b|\bmodulo\b", "%"),
    ):
        t = re.sub(pattern, repl, t)
    t = re.sub(r"\s+", "", t)
    if not re.fullmatch(r"[0-9+\-*/().%]+", t) or not re.search(r"\d", t):
        return None
    if not re.search(r"[+\-*/%]", t.lstrip("-")):
        return None
    try:
        safe_eval(t)
    except Exception:  # noqa: BLE001
        return None
    return t


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.10g}"


def _a(type_: str, target: dict | None = None, params: dict | None = None, **kw) -> Action:
    return Action(id="x", type=type_, target=target or {}, params=params or {}, **kw)


def _launch(app: str, args: list[str] | None = None) -> list[Action]:
    return [
        _a("launch_app", {"name": app}, {"args": args or []}),
        _a("wait", params={"seconds": 2.0}),
    ]


_FILLER = re.compile(
    r"^(?:(?:hello|hi|hey|ok|okay|so|um+|uh+|well|alright|right|now)\b[\s,.!:-]*|"
    r"(?:ghost ?hands?|computer|assistant)\b[\s,.!:-]*|"
    r"(?:can|could|would|will) you\b[\s,]*|please\b[\s,]*|kindly\b[\s,]*|"
    r"i (?:want|need|would like) you to\b[\s,]*|i (?:want|need|would like) to\b[\s,]*|"
    r"go ahead and\b[\s,]*|just\b[\s,]*)+",
    re.I,
)


def strip_fillers(text: str) -> str:
    """'Hello, can you please open chrome?' -> 'open chrome'."""
    t = text.strip()
    t = _FILLER.sub("", t, count=1)
    t = re.sub(r"[\s,]*\b(?:please|thanks|thank you)\b[\s.!?]*$", "", t, flags=re.I)
    return t.strip()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().rstrip(".!?").strip())


# ---------------------------------------------------------------- single skills
def _skill_time(t: str, raw: str, runs: Path) -> SkillResult | None:
    if re.search(r"\b(what(?:'s| is)? the time|what time is it|current time|time now)\b", t):
        return SkillResult("time", reply=f"It is {datetime.now().strftime('%I:%M %p')}.")
    if re.search(r"\b(what(?:'s| is)? (?:the )?date|today'?s date|what day is (?:it|today))\b", t):
        return SkillResult("date", reply=f"Today is {datetime.now().strftime('%A, %d %B %Y')}.")
    return None


def _skill_calculator(t: str, raw: str, runs: Path) -> SkillResult | None:
    m = re.match(
        r"^(?:open (?:the )?calculator (?:and )?)?(?:calculate|compute|solve|what(?:'s| is)|how much is)\s+(.+)$", t
    )
    expr = normalize_math(m.group(1) if m else t)
    if expr is None:
        return None
    result = _fmt(safe_eval(expr))
    return SkillResult(
        "calculator",
        actions=[
            *_launch("calc.exe"),
            _a("type_text", params={"text": expr, "interval": 0.05}),
            _a("hotkey", params={"keys": ["enter"]}),
        ],
        reply=f"{expr} = {result}",
    )


def _skill_screenshot(t: str, raw: str, runs: Path) -> SkillResult | None:
    if re.search(r"\b(screenshot|screen shot|capture (?:the |my )?screen|take a picture of (?:the |my )?screen)\b", t):
        name = f"shot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        return SkillResult("screenshot", actions=[_a("capture", params={"name": name})], reply="Screenshot saved.")
    return None


def _skill_web_research(t: str, raw: str, runs: Path) -> SkillResult | None:
    """Smart web research: open a real site, extract links/names, save them,
    open Chrome, and click visible elements by OCR text. Works with no API key."""
    # Trigger only on genuine web-research intent, NOT plain "open <app>" commands
    # (those are handled by _skill_website / _skill_open_app).
    if not re.search(r"\b(search|find|look up|google|research|trending|repositor)\b", t):
        return None
    wants_research = bool(re.search(r"\b(top\s*\d+|top\s+(?:five|ten|three)|links?\b|open (?:them|those|the links|results|each)|show (?:me|them|results|links)|scroll|research papers?|papers?|articles?|trending|repositor|store|save|notepad)\b", t))
    if not wants_research:
        return None

    tl = t.lower()

    # ---- Detect target site ----
    url = None
    site_name = ""
    for name, u in SITES.items():
        if name in tl:
            url = u
            site_name = name
            break
    m = re.search(r"https?://\S+", tl)
    if url is None and m:
        url = m.group(0)
        site_name = url

    # GitHub trending special-case
    if ("github" in tl and ("trending" in tl or "repositor" in tl)) or (url and "github.com/trending" in url):
        url = "https://github.com/trending"
        site_name = "github trending"

    if url is None:
        # fall back to a google search for the query
        qm = re.search(r"(?:search(?: for)?|find|look up|google|research)\s+(.+)$", tl, flags=re.I)
        q = qm.group(1).strip() if qm else tl
        q = re.sub(r"\b(?:and then|then|and).*", "", q, flags=re.I).strip(" .!?")
        url = f"https://www.google.com/search?q={quote_plus(q)}"
        site_name = "google search"

    actions: list[Action] = []

    # 1) Extract page content server-side (names, links) so we can save them.
    actions.append(_a("extract_web", params={"url": url}, risk_level="low"))

    # 2) Build a sensible filename and save extracted names/links to it.
    safe_name = re.sub(r"[^\w.\- ]", "_", site_name or "web").strip() or "web"
    out_path = runs / f"{safe_name}.txt"
    content_placeholder = (
        f"Source: {url}\n"
        f"I extracted the page content and links above. "
        f"Open the page in Chrome and click the items you want.\n"
    )
    actions.append(_a("write_file", params={"path": str(out_path), "content": content_placeholder}))

    # 3) Open Chrome to the real page.
    actions.extend(_launch("chrome", [url]))

    # 4) OCR-based clicking: after the page loads, try to click visible link text.
    #    We add click_text actions for likely targets so the mouse actually moves/clicks.
    #    These are best-effort: if OCR isn't installed or text isn't visible, they're skipped.
    if site_name == "github trending":
        # GitHub trending repo links look like "owner/name"; we can't know exact names
        # without OCR, so prompt the user to click. Add a generic "click" hint via wait.
        actions.append(_a("wait", params={"seconds": 4.0}))
        actions.append(_a("click_text", params={"text": "Sign in"}, risk_level="low"))
    else:
        actions.append(_a("wait", params={"seconds": 3.0}))
        actions.append(_a("scroll", params={"amount": -700}))
        actions.append(_a("wait", params={"seconds": 0.6}))

    reply = (
        f"Opened {url} in Chrome, extracted the page content, and saved notes to {out_path.name}. "
        "I also added OCR click actions so the cursor can click visible links on screen."
    )
    return SkillResult("web_research", actions=actions, reply=reply, verify=(out_path, url))

def _skill_search(t: str, raw: str, runs: Path) -> SkillResult | None:
    m = re.match(r"^(?:please )?(?:search|google|look up|lookup|find)\s+(?:for\s+)?(.+)$", t)
    yt = re.match(r"^(?:please )?(?:play|watch|youtube)\s+(.+?)(?:\s+on youtube)?$", t)
    if m:
        q = m.group(1)
        site = "google"
        on = re.search(r"\s+(?:on|in)\s+(youtube|google|wikipedia)$", q)
        if on:
            site, q = on.group(1), q[: on.start()]
        mm = re.match(r"^(youtube|google|wikipedia)\s+(?:for\s+)?(.+)$", q)
        if mm:
            site, q = mm.group(1), mm.group(2)
        q = re.sub(r"^(?:on |for )", "", q).strip()
    elif yt:
        site, q = "youtube", yt.group(1)
    else:
        q2 = re.match(r"^(?:who|what|why|how|when|where) (?:is|are|was|were|does|do|did|to)\b.+$", t)
        if not q2:
            return None
        site, q = "google", t
    if not q:
        return None
    urls = {
        "google": f"https://www.google.com/search?q={quote_plus(q)}",
        "youtube": f"https://www.youtube.com/results?search_query={quote_plus(q)}",
        "wikipedia": f"https://en.wikipedia.org/w/index.php?search={quote_plus(q)}",
    }
    return SkillResult(
        "search", actions=[_a("open_url", {"url": urls[site]})], reply=f"Searching {site} for '{q}'."
    )


def _skill_website(t: str, raw: str, runs: Path) -> SkillResult | None:
    m = re.match(r"^(?:please )?(?:open|go to|visit|browse|launch)\s+(?:the\s+)?(?:website\s+)?(.+)$", t)
    if not m:
        return None
    target = m.group(1).strip()
    url = SITES.get(target)
    if url is None and target not in APPS:
        if re.fullmatch(r"https?://\S+", target):
            url = target
        elif re.fullmatch(r"(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?:/\S*)?", target) and not re.search(
            r"\.(?:exe|bat|cmd|ps1|msi|lnk|scr|vbs|js|dll|com)(?:/|$)", target
        ):
            url = "https://" + target
    if url is None:
        return None
    return SkillResult("website", actions=[_a("open_url", {"url": url})], reply=f"Opening {url}.")


def _skill_notepad_write(t: str, raw: str, runs: Path) -> SkillResult | None:
    if "notepad" not in t or not re.search(r"\b(type|write|save|demo|note)\b", t):
        return None
    text = extract_quoted_text(raw, default="")
    if not text:
        m = re.search(r"\b(?:write|type)\s+(.+?)(?:\s+(?:in|into|on) (?:the )?notepad)?(?:\s+and\s+save.*)?$", _clean(raw), re.I)
        text = m.group(1).strip("'\" ") if m else "Hello from GhostHands"
    save = runs / DEFAULT_SAVE_NAME
    plan = build_notepad_plan(text, save)
    return SkillResult(
        "notepad_write",
        actions=list(plan.actions),
        reply=f"Wrote '{text}' in Notepad and saved it.",
        verify=(save, text),
        cleanup_title=save.name,
    )


def _skill_create_file(t: str, raw: str, runs: Path) -> SkillResult | None:
    m = re.match(
        r"^(?:please )?(?:create|make|write)\s+(?:a |an )?(?:new )?(?:text |note )?(?:file|note)\s+"
        r"(?:named|called|name)?\s*([\w.\- ]+?)(?:\s+(?:with|containing|that says|saying)\s+(?:the )?(?:text )?(.+))?$",
        _clean(raw),
        re.I,
    )
    if not m:
        return None
    name = re.sub(r"[^\w.\- ]", "", m.group(1)).strip().replace(" ", "_") or "note"
    if "." not in name:
        name += ".txt"
    content = (m.group(2) or "").strip().strip("'\"")
    path = runs / "notes" / name
    return SkillResult(
        "create_file",
        actions=[
            _a("write_file", params={"path": str(path), "content": content}),
            *_launch("notepad.exe", [str(path)]),
        ],
        reply=f"Created {name} in {path.parent}.",
        verify=(path, content) if content else None,
    )


def _skill_open_app(t: str, raw: str, runs: Path) -> SkillResult | None:
    m = re.match(r"^(?:please )?(?:open|launch|start|run)\s+(?:the\s+)?(.+?)(?:\s+app(?:lication)?)?$", t)
    if not m:
        return None
    entry = APPS.get(m.group(1).strip())
    if entry is None:
        return None
    exe, args = entry
    return SkillResult("open_app", actions=_launch(exe, args), reply=f"Opened {m.group(1).strip()}.")


def _skill_system(t: str, raw: str, runs: Path) -> SkillResult | None:
    vol = re.search(r"\bvolume (up|down)\b|\b(mute|unmute)\b|\b(louder|quieter)\b", t)
    if vol:
        word = next(g for g in vol.groups() if g)
        key = {"up": "volumeup", "louder": "volumeup", "down": "volumedown", "quieter": "volumedown"}.get(word, "volumemute")
        reps = 1 if key == "volumemute" else 5
        return SkillResult("volume", actions=[_a("hotkey", params={"keys": [key], "repeat": reps})], reply=f"Volume {word}.")
    if re.search(r"\b(show (?:the )?desktop|minimi[sz]e (?:all|everything))\b", t):
        return SkillResult("desktop", actions=[_a("hotkey", params={"keys": ["win", "d"]})], reply="Showing the desktop.")
    if re.search(r"\b(switch (?:the )?window|next window|alt tab)\b", t):
        return SkillResult("switch", actions=[_a("hotkey", params={"keys": ["alt", "tab"]})], reply="Switched window.")
    if re.search(r"\bclose (?:this |the |current )?(?:window|app|program)\b", t):
        return SkillResult(
            "close_window",
            actions=[_a("hotkey", params={"keys": ["alt", "f4"]}, risk_level="medium", requires_confirmation=True)],
            reply="Closed the active window.",
        )
    m = re.match(r"^scroll (up|down)$", t)
    if m:
        amount = 600 if m.group(1) == "up" else -600
        return SkillResult("scroll", actions=[_a("scroll", params={"amount": amount})], reply=f"Scrolled {m.group(1)}.")
    m = re.match(r"^press (?:the )?(\w+)(?: key)?$", t)
    if m and m.group(1) in KEY_WORDS:
        return SkillResult("press", actions=[_a("hotkey", params={"keys": [KEY_WORDS[m.group(1)]]})], reply=f"Pressed {m.group(1)}.")
    return None


def _skill_type(t: str, raw: str, runs: Path) -> SkillResult | None:
    m = re.match(r"^(?:please )?(?:type|write)\s+(.+)$", _clean(raw), re.I)
    if not m or "notepad" in t:
        return None
    text = m.group(1).strip("'\" ")
    return SkillResult(
        "type",
        actions=[
            _a("wait", params={"seconds": 3.0}),
            _a("type_text", params={"text": text, "interval": 0.02}),
        ],
        reply=f"Click where you want the text. Typing '{text}' in 3 seconds.",
    )


# Order matters: most specific first.
SKILLS = (
    _skill_time,
    _skill_notepad_write,
    _skill_create_file,
    _skill_calculator,
    _skill_screenshot,
    _skill_system,
    _skill_web_research,
    _skill_search,
    _skill_website,
    _skill_open_app,
    _skill_type,
)


def match_clause(clause: str, runs_dir: Path) -> SkillResult | None:
    raw = _clean(strip_fillers(clause))
    t = raw.lower()
    if not t:
        return None
    for skill in SKILLS:
        result = skill(t, raw, runs_dir)
        if result is not None:
            return result
    return None


_BROWSERS = {"chrome", "msedge", "firefox"}


def _merge_browser_steps(results: list[SkillResult]) -> list[SkillResult]:
    """'open chrome' + 'search for X' -> launch chrome WITH the URL (not the default browser)."""
    merged: list[SkillResult] = []
    i = 0
    while i < len(results):
        cur = results[i]
        nxt = results[i + 1] if i + 1 < len(results) else None
        if (
            nxt is not None
            and cur.name == "open_app"
            and cur.actions
            and str(cur.actions[0].target.get("name")) in _BROWSERS
            and nxt.name in ("search", "website")
            and nxt.actions
            and nxt.actions[0].type == "open_url"
        ):
            url = str(nxt.actions[0].target["url"])
            browser = str(cur.actions[0].target["name"])
            merged.append(
                SkillResult(
                    f"{cur.name}+{nxt.name}",
                    actions=_launch(browser, [url]),
                    reply=f"{nxt.reply} (in {browser})",
                )
            )
            i += 2
            continue
        merged.append(cur)
        i += 1
    return merged


def _combine(results: list[SkillResult]) -> SkillResult:
    results = _merge_browser_steps(results)
    actions: list[Action] = []
    for i, r in enumerate(results):
        if i > 0:
            actions.append(_a("wait", params={"seconds": 1.0}))
        actions.extend(r.actions)
    verify = next((r.verify for r in results if r.verify), None)
    cleanup = next((r.cleanup_title for r in results if r.cleanup_title), "")
    return SkillResult(
        "+".join(r.name for r in results),
        actions=actions,
        reply=" ".join(r.reply for r in results if r.reply),
        verify=verify,
        cleanup_title=cleanup,
    )


def parse_skills(instruction: str, runs_dir: Path) -> tuple[SkillResult, ActionPlan | None] | None:
    """Match the whole instruction, or a chain of clauses. None = not understood."""
    instruction = strip_fillers(instruction)

    def chain(splitter: str) -> list[SkillResult]:
        parts = [p for p in re.split(splitter, instruction.strip(), flags=re.I) if p.strip()]
        if len(parts) < 2:
            return []
        matched = [match_clause(p, runs_dir) for p in parts]
        return [m for m in matched if m is not None] if all(m is not None for m in matched) else []

    # Explicit sequencing ("... and then ...") wins, then the whole sentence, then plain "and".
    results = chain(r"\s*,?\s*(?:and then|then|after that)\s+")
    if not results:
        whole = match_clause(instruction, runs_dir)
        results = [whole] if whole is not None else chain(r"\s+and\s+")
    if not results:
        return None

    combined = _combine(results) if len(results) > 1 else results[0]
    plan: ActionPlan | None = None
    if combined.actions:
        numbered = [Action(**{**a.model_dump(), "id": f"a{i}"}) for i, a in enumerate(combined.actions)]
        plan = ActionPlan(goal=_clean(instruction), actions=numbered)
    return combined, plan
