"""Verified desktop actions: do the thing, LOOK at what happened, report the truth.

Every function returns a dict the model can trust:

    {"ok": bool,          # the action had the intended, observable effect
     "verified": bool|None,   # True = confirmed on screen; False = no effect seen; None = cannot be checked
     "message": str,      # one honest sentence to relay to the user
     ...details}

Nothing here ever returns "ok" just because a function call did not raise.
"""

from __future__ import annotations

import math
import os
import platform
import re
import time
from typing import Any

from dsa.levenshtein import edit_distance
from os_control import verify
from os_control.app_resolver import compact

_IS_WIN = platform.system().lower() == "windows"
_INTERACTIVE = frozenset({
    "Button", "TabItem", "ListItem", "MenuItem", "Hyperlink", "Edit", "ComboBox",
    "CheckBox", "RadioButton", "TreeItem", "SplitButton",
})
_CLICK_CHANGE_THRESHOLD = 0.004


# --------------------------------------------------------------------------- UIA label matching (pure)

def find_element(
    controls: list[dict[str, Any]],
    label: str,
    near: tuple[float, float] | None = None,
    screen_diag: float = 2200.0,
) -> tuple[dict[str, Any], str] | None:
    """Best UIA control for a spoken/typed label: exact > whole word > substring > close typo.

    Interactive roles beat decorative text, and when several controls tie the one nearest `near` wins.
    Returns (control, match_kind) or None. Never returns a weak guess.
    """
    q = (label or "").strip().lower()
    if not q:
        return None
    wb = re.compile(rf"\b{re.escape(q)}\b")
    best: tuple[float, dict[str, Any], str] | None = None
    for c in controls:
        name = str(c.get("name") or "").strip().lower()
        if not name:
            continue
        if name == q:
            s, kind = 100.0, "exact"
        elif wb.search(name):
            s, kind = 80.0, "word"
        elif len(q) >= 3 and q in name:
            s, kind = 62.0, "substring"
        elif len(q) >= 5 and len(name) <= len(q) + 3 and edit_distance(q, name) <= 2:
            s, kind = 55.0, "close"
        else:
            continue
        if c.get("role") in _INTERACTIVE:
            s += 6
        if near is not None and "x" in c and "y" in c:
            dist = math.hypot(float(c["x"]) - near[0], float(c["y"]) - near[1])
            s -= min(12.0, dist / screen_diag * 40.0)
        if best is None or s > best[0]:
            best = (s, c, kind)
    return (best[1], best[2]) if best else None


def _inside(c: dict[str, Any], px: int, py: int, pad: int = 4) -> bool:
    try:
        return c["l"] - pad <= px <= c["r"] + pad and c["t"] - pad <= py <= c["b"] + pad
    except KeyError:
        return False


def smallest_interactive_at(controls: list[dict[str, Any]], px: int, py: int, max_area: float) -> dict[str, Any] | None:
    """Smallest interactive control whose rectangle contains the point (for snapping to a button's centre)."""
    hits = []
    for c in controls:
        if c.get("role") in _INTERACTIVE and _inside(c, px, py, pad=0):
            area = max(1, (c["r"] - c["l"]) * (c["b"] - c["t"]))
            if area <= max_area:
                hits.append((area, c))
    return min(hits, key=lambda t: t[0])[1] if hits else None


# --------------------------------------------------------------------------- helpers

def _fail(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "verified": False, "message": message, "error": message, **extra}


def _ensure_target_window() -> dict[str, Any] | None:
    """Make sure keyboard/wheel input will reach the user's real app, not GhostHands' own orb/bar."""
    tgt = verify.get_target_window()
    if tgt is None:
        return None
    fg = verify.foreground_summary()
    if fg.get("own") or fg.get("hwnd") != tgt["hwnd"]:
        verify.activate_window(tgt["hwnd"])
    return tgt


def _screen_diag() -> float:
    from os_control.input_controller import _primary_monitor_rect

    _, _, w, h = _primary_monitor_rect()
    return math.hypot(w, h)


# --------------------------------------------------------------------------- scroll

def verified_scroll(
    dy: int,
    nx: float | None = None,
    ny: float | None = None,
    direction: str | None = None,
) -> dict[str, Any]:
    """Scroll the page/pane the user means, then PROVE the content moved (and in the right direction)."""
    from os_control.input_controller import norm_to_px, press_chord, px_to_norm, scroll

    amount = int(dy or 0)
    if direction:
        d = direction.strip().lower()
        amount = abs(amount or 400) * (-1 if d.startswith("up") else 1)
    if amount == 0:
        amount = 400
    want = "down" if amount > 0 else "up"

    if not _IS_WIN:
        scroll(amount)
        return {"ok": True, "verified": None, "message": f"Sent scroll {want} (cannot verify on this OS)."}

    tgt = _ensure_target_window()
    if tgt is None:
        return _fail("No external window to scroll - GhostHands only sees its own windows. Open or click the app first.")
    left, t, r, b = tgt["rect"]
    if nx is not None and ny is not None:
        px, py = norm_to_px(nx, ny)
    else:
        px, py = (left + r) // 2, t + int((b - t) * 0.55)
    px, py = max(left + 4, min(r - 4, px)), max(t + 4, min(b - 4, py))
    region = (left, t, r, b)

    before = verify.grab_gray(region)
    scroll(amount, px, py)
    time.sleep(0.32)
    det = verify.detect_vertical_scroll(before, verify.grab_gray(region))
    method = "wheel"

    if not det["changed"]:  # some apps ignore wheel events: give the window real focus and use the keyboard
        verify.activate_window(tgt["hwnd"])
        key = "pagedown" if amount > 0 else "pageup"
        for _ in range(max(1, min(5, round(abs(amount) / 600) or 1))):
            press_chord(key)
            time.sleep(0.05)
        time.sleep(0.32)
        det2 = verify.detect_vertical_scroll(before, verify.grab_gray(region))
        if det2["changed"]:
            det, method = det2, "keyboard"

    at = list(px_to_norm(px, py))
    title = tgt["title"][:60]
    if not det["changed"]:
        return {
            "ok": False, "verified": False, "method": method, "window": title, "at": at,
            "message": (
                f"Scrolled {want} but NOTHING moved in '{title}'. It may already be at the {'bottom' if want == 'down' else 'top'}, "
                "or the area under the cursor is not scrollable. Do NOT tell the user it scrolled; "
                "retry with scroll(x, y) placed over the content."
            ),
        }
    moved = det.get("direction")
    if moved and moved != want:
        return {
            "ok": False, "verified": True, "method": method, "window": title, "at": at,
            "message": f"Content moved {moved} but {want} was requested (page may use natural scrolling). Check the screen.",
        }
    return {
        "ok": True, "verified": True, "method": method, "window": title, "at": at,
        "message": f"Scrolled {want} in '{title}' (confirmed: content moved).",
    }


# --------------------------------------------------------------------------- click

def verified_click(
    nx: float | None = None,
    ny: float | None = None,
    target: str | None = None,
    button: str = "left",
    clicks: int = 1,
) -> dict[str, Any]:
    """Click with accuracy checks: snap to the labelled UIA control, then report what actually happened."""
    from os_control.input_controller import _native_move_and_click, norm_to_px, px_to_norm

    label = (target or "").strip()
    px = py = None
    if nx is not None and ny is not None:
        px, py = norm_to_px(nx, ny)
    if px is None and not label:
        return _fail("click needs x,y (0..1000) or a target label.")

    snapped_from = None
    snap_note = ""
    if _IS_WIN and (label or px is not None):
        from os_control.screen_capture import list_ui_elements

        controls = list_ui_elements(timeout_s=2.5 if (label and px is None) else 1.4, limit=150)
        if label and controls:
            hit = find_element(controls, label, near=(px, py) if px is not None else None, screen_diag=_screen_diag())
            if hit:
                el, kind = hit
                if px is None or not _inside(el, px, py, pad=6):
                    if px is not None:
                        snapped_from = (px, py)
                        snap_note = f" Re-aimed from your coordinates to the '{el['name']}' control ({kind} match)."
                px, py = int(el["x"]), int(el["y"])
        elif px is not None and controls:
            from os_control.input_controller import _primary_monitor_rect

            _, _, mw, mh = _primary_monitor_rect()
            el = smallest_interactive_at(controls, px, py, max_area=0.08 * mw * mh)
            if el is not None:
                px, py = int(el["x"]), int(el["y"])

    if px is None:
        return _fail(
            f"Could not find a control labelled '{label}' on screen. Call observe to get names/coordinates, "
            "or pass x,y from the screenshot ruler."
        )

    fg_before = verify.foreground_summary()
    before = verify.grab_gray(None)
    _native_move_and_click(px, py, button=button, clicks=clicks)
    try:
        from ui.cursor_overlay import COMPANION

        COMPANION.fly_to(px, py, label=label or "Click")
    except Exception:
        pass
    time.sleep(0.38)
    after = verify.grab_gray(None)
    ratio = verify.diff_ratio(before, after)
    fg_after = verify.foreground_summary()
    under = verify.element_at_point(px, py) if _IS_WIN else None
    title_changed = bool(fg_after.get("title")) and fg_after.get("title") != fg_before.get("title")
    effect = ratio > _CLICK_CHANGE_THRESHOLD or title_changed

    at = list(px_to_norm(px, py))
    under_txt = f" Element under cursor: '{under['name']}' [{under['role']}]." if under and under.get("name") else ""
    mismatch = bool(label and under and under.get("name") and compact(label) not in compact(under["name"])
                    and compact(under["name"]) not in compact(label))
    verb = {"left": "Clicked", "right": "Right-clicked"}.get(button, "Clicked")
    if clicks == 2:
        verb = "Double-clicked"
    if effect and not mismatch:
        msg = f"{verb} at ({at[0]},{at[1]}); the screen reacted.{under_txt}{snap_note}"
        ok, verified = True, True
    elif effect and mismatch:
        msg = (f"{verb} at ({at[0]},{at[1]}) and the screen changed, but the element hit was '{under['name']}', "
               f"not '{label}'. Check the screen before saying it worked.{snap_note}")
        ok, verified = True, False
    else:
        msg = (f"{verb} at ({at[0]},{at[1]}) but NO visible change followed.{under_txt}{snap_note} "
               "It may have missed. Look at the screen; do not claim success unless the expected result is visible.")
        ok, verified = False, False
    return {
        "ok": ok, "verified": verified, "message": msg, "at": at, "element_hit": under,
        "snapped": bool(snapped_from), "screen_changed": round(ratio, 4), "window": fg_after.get("title", "")[:60],
    }


# --------------------------------------------------------------------------- keyboard

def verified_type(text: str, press_enter: bool = False) -> dict[str, Any]:
    from os_control.input_controller import press_chord, type_text

    if not text:
        return _fail("type needs non-empty text.")
    tgt = _ensure_target_window() if _IS_WIN else None
    region = tgt["rect"] if tgt else None
    fg = verify.foreground_summary()
    if _IS_WIN and fg.get("own"):
        return _fail("Keyboard focus is on GhostHands itself, not the target app. Click the text field first.")
    before = verify.grab_gray(region)
    type_text(text)
    if press_enter:
        time.sleep(0.05)
        press_chord("enter")
    time.sleep(0.3)
    ratio = verify.diff_ratio(before, verify.grab_gray(region))
    preview = text if len(text) <= 40 else text[:37] + "..."
    if not _IS_WIN or before is None:
        return {"ok": True, "verified": None, "message": f"Typed {preview!r} (cannot verify)."}
    if ratio < 0.0008:
        return {
            "ok": False, "verified": False, "window": fg.get("title", "")[:60],
            "message": f"Typed {preview!r} but nothing changed on screen - no text field was focused. Click the field first.",
        }
    return {"ok": True, "verified": True, "window": fg.get("title", "")[:60],
            "message": f"Typed {preview!r}{' and pressed Enter' if press_enter else ''}; the screen updated."}


def verified_press(chord: str) -> dict[str, Any]:
    from os_control.input_controller import press_chord

    if not chord:
        return _fail("press needs a key or chord.")
    tgt = _ensure_target_window() if _IS_WIN else None
    region = tgt["rect"] if tgt else None
    fg_before = verify.foreground_summary()
    before = verify.grab_gray(region)
    press_chord(chord)
    time.sleep(0.3)
    ratio = verify.diff_ratio(before, verify.grab_gray(region))
    fg_after = verify.foreground_summary()
    changed = ratio > 0.002 or fg_after.get("title") != fg_before.get("title")
    if not _IS_WIN or before is None:
        return {"ok": True, "verified": None, "message": f"Pressed {chord} (cannot verify)."}
    return {
        "ok": True, "verified": bool(changed),
        "message": f"Pressed {chord}; " + ("the screen reacted." if changed else "no visible change (some keys have no visual effect)."),
    }


def verified_focus(query: str) -> dict[str, Any]:
    from os_control.window_manager import focus_window

    got = focus_window(query)
    if not got:
        wins = [w["title"][:50] for w in verify.list_external_windows(8)]
        return _fail(f"No open window matches '{query}'. Open windows: {wins}")
    time.sleep(0.15)
    fg = verify.foreground_summary()
    ok = compact(got) in compact(fg.get("title", "")) or compact(fg.get("title", "")) in compact(got)
    if not ok:
        return {"ok": False, "verified": False, "message": f"Tried to focus '{got}' but '{fg.get('title','')[:50]}' is still in front."}
    return {"ok": True, "verified": True, "message": f"Focused '{got}'.", "window": got[:60]}


# --------------------------------------------------------------------------- open app

def _expected_markers(info: dict[str, Any]) -> tuple[set[str], set[str]]:
    """(process stems, title tokens) a correctly launched window should show."""
    procs: set[str] = set()
    toks: set[str] = set()
    target = str(info.get("target") or "")
    name = str(info.get("name") or "")
    base = os.path.splitext(os.path.basename(target.replace("\\", "/")))[0].lower()
    if target.lower().endswith(".exe") and base:
        procs.add(base)
    for cand in (name, base):
        c = compact(cand)
        if len(c) >= 4:
            toks.add(c)
    return procs, toks


def verified_open_app(target: str, timeout_s: float = 6.0) -> dict[str, Any]:
    """Launch an app and confirm a window for THAT app (not a lookalike) actually appeared."""
    from os_control import launcher

    requested = (target or "").strip()
    if not requested:
        return _fail("open_app needs an app name.")
    before = {w["hwnd"] for w in verify.list_external_windows(40)} if _IS_WIN else set()
    try:
        launcher.open_app(requested)
    except Exception as exc:
        return _fail(str(exc), requested=requested)
    info = launcher.open_app_info()
    name = str(info.get("name") or requested)
    kind = str(info.get("kind") or "")
    norm_req = launcher._normalize_app_query(requested)
    exact = compact(norm_req) == compact(name) or (int(info.get("score") or 0) >= 95 and not info.get("verb_stripped"))

    base = {"requested": requested, "launched": name, "kind": kind, "exact_match": bool(exact), "substituted": not exact}
    if kind == "duplicate":
        return {"ok": True, "verified": None, "message": f"'{requested}' was launched moments ago; not opening a second copy.", **base}
    if not _IS_WIN:
        return {"ok": True, "verified": None, "message": f"Launched {name} (cannot verify on this OS).", **base}

    procs, toks = _expected_markers(info)
    kind_unverifiable = kind in {"web", "shell", "known"} and not procs

    def _match() -> dict[str, Any] | None:
        for w in verify.list_external_windows(40):
            title_c = compact(w["title"])
            if (w.get("process") and w["process"] in procs) or any(t in title_c for t in toks):
                return w
        return None

    found = verify.wait_until(_match, timeout_s=3.0 if kind_unverifiable else timeout_s, interval_s=0.3)
    if found:
        verify.activate_window(found["hwnd"])
        msg = f"Opened {name} - window '{found['title'][:50]}' is on screen."
        if not exact:
            msg = (f"No app named exactly '{requested}' was found; the closest match was '{name}'. " + msg +
                   " Tell the user which app actually opened.")
        return {"ok": True, "verified": True, "message": msg, "window": found["title"][:60], **base}

    new = [w for w in verify.list_external_windows(40) if w["hwnd"] not in before]
    if new:
        w = new[0]
        if kind_unverifiable:
            return {"ok": True, "verified": None, "window": w["title"][:60], **base,
                    "message": f"Launched {name}; a new window '{w['title'][:50]}' appeared (cannot confirm it is the right one)."}
        return {
            "ok": False, "verified": False, "window": w["title"][:60], **base,
            "message": (f"Launched '{name}' but the window that appeared is '{w['title'][:50]}' "
                        f"(process '{w.get('process') or '?'}'), which does NOT match '{requested}'. "
                        "Tell the user this was not the requested app."),
        }
    if kind_unverifiable:
        return {"ok": True, "verified": None, **base, "message": f"Launched {name}; no window confirmation available - check the screen."}
    return {"ok": False, "verified": False, **base,
            "message": f"Started '{name}' but no window for it appeared within {int(timeout_s)}s. It may still be loading or may have failed."}


# --------------------------------------------------------------------------- observe

def observe_screen(limit: int = 25) -> dict[str, Any]:
    """Ground truth snapshot: front window, open windows, clickable controls with 0..1000 coords, cursor."""
    from os_control.input_controller import cursor_pos, px_to_norm
    from os_control.screen_capture import list_ui_elements

    fg = verify.foreground_summary()
    tgt = verify.get_target_window()
    wins = [{"title": w["title"][:70], "app": w.get("process", "")} for w in verify.list_external_windows(12)]
    controls = list_ui_elements(timeout_s=1.4, limit=limit) if _IS_WIN else []
    cur = cursor_pos()
    return {
        "ok": True,
        "foreground": (fg.get("title") or "")[:80],
        "foreground_is_ghosthands": bool(fg.get("own")),
        "target_window": (tgt or {}).get("title", "")[:80],
        "open_windows": wins,
        "controls": [
            {"name": c["name"], "role": c["role"], "x": c["nx"], "y": c["ny"]} for c in controls[:limit]
        ],
        "cursor": list(px_to_norm(*cur)) if cur else None,
        "message": "Snapshot taken. Coordinates are 0..1000.",
    }
