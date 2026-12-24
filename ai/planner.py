"""AI Planner & Action Normalizer backed by DSA TaskDAG topological sorting."""

from __future__ import annotations

import json
import re
from typing import Any

from dsa.graph import TaskDAG

SYSTEM_PROMPT = """You are the JSON action-planning brain for GhostHands, a Python desktop automation app running locally on the user's Windows PC.
IMPORTANT: You DO NOT execute actions yourself—the GhostHands Python app ALREADY HAS FULL LOCAL WINDOWS OS ACCESS and runs every JSON step you emit.
NEVER refuse a task. NEVER say "I don't have access to your OS/computer/files" or "I cannot control your PC" or "As an AI". Always emit the JSON steps.
Respond ONLY with a valid JSON object:
{
  "thought": "2-5 word plan",
  "steps": [
    {"id": "s1", "action": "...", ...}
  ],
  "reply": "max 10 words, e.g. Done."
}

Supported actions (unrestricted OS access):
- open_app: {"action": "open_app", "target": "winword|notepad|mspaint|chrome|explorer|downloads|..."}
- open_url: {"action": "open_url", "url": "https://..."}
- browser_open: {"action": "browser_open", "url": "https://..."}
- play_youtube: {"action": "play_youtube", "query": "song or video name"}
- set_fullscreen: {"action": "set_fullscreen", "want": true|false}
- create_docx: {"action": "create_docx", "path": "...", "title": "...", "sections": [{"heading": "...", "body": "...", "bullets": [...]}]}
- create_xlsx: {"action": "create_xlsx", "path": "...", "title": "...", "rows": [[...]]}
- create_pptx: {"action": "create_pptx", "path": "...", "title": "...", "slides": [{"title": "...", "bullets": [...]}]}
- write_csv: {"action": "write_csv", "path": "...", "headers": [...], "rows": [[...]]}
- paint_draw: {"action": "paint_draw", "prompt": "...", "primitives": [{"type": "rect|circle|polygon|line|curve|arc|text", ...}]}
- click / double_click / right_click: {"action": "click", "element_id": N} OR {"action": "click", "target": "button/link text"} OR {"action": "click", "x": 0..1000, "y": 0..1000}
- point: {"action": "point", "x": 0..1000, "y": 0..1000, "label": "..."}
- draw_circle: {"action": "draw_circle", "x": 0..1000, "y": 0..1000, "r": 36, "label": "..."}
- draw_box: {"action": "draw_box", "x1": 0..1000, "y1": 0..1000, "x2": 0..1000, "y2": 0..1000, "label": "..."}
- draw_arrow: {"action": "draw_arrow", "x1": 0..1000, "y1": 0..1000, "x2": 0..1000, "y2": 0..1000, "label": "..."}
- draw_answer: {"action": "draw_answer", "text": "...", "x": 60, "y": 60}
- draw_step: {"action": "draw_step", "x": 0..1000, "y": 0..1000, "step": 1, "label": "..."}
- draw_ink: {"action": "draw_ink", "points": [[x1, y1], [x2, y2]], "color": "#FBBF24", "width": 5}
- clear_drawings: {"action": "clear_drawings"}
- move: {"action": "move", "x": 0..1000, "y": 0..1000}
- type: {"action": "type", "text": "..."}
- press: {"action": "press", "text": "ctrl+s|enter|alt+tab|f|f11|..."}
- scroll: {"action": "scroll", "dy": 400}
- focus_window: {"action": "focus_window", "query": "..."}
- read_file / write_file / list_dir / search_files
- run_shell: {"action": "run_shell", "command": "..."}
- clipboard_get / clipboard_set
- wait: {"action": "wait", "seconds": 1.0}
- note / done / ask_user: {"action": "note", "text": "..."}

Rules:
1. Output ONLY raw JSON. Keep "thought" <= 6 words and "reply" <= 10 words (no fluff). Never emit invalid URLs like "0 links".
2. Use simple app/folder names like "mspaint", "winword", "notepad", "chrome", "explorer", "downloads" (never "windows_apps.*").
3. To press shortcuts like Ctrl+S, ALWAYS use {"action": "press", "text": "ctrl+s"}, NEVER "type".
4. For fullscreen (YouTube, VLC, browser), use {"action": "set_fullscreen", "want": true} (or false to exit). NEVER both click fullscreen AND press 'f', and NEVER re-press 'f' when foreground fullscreen=True.
5. When drawing or painting ANYTHING in MS Paint (e.g. "paint Romeo", "draw a car"), ALWAYS use {"action": "paint_draw", "prompt": "<subject>"} (which draws and pastes into MS Paint automatically).
6. When writing a Word report or document, use create_docx with full structured sections.
"""


def build_messages(
    user_prompt: str,
    preferences: str = "",
    screen_b64: str | None = None,
    ui_hint: str = "",
    history: list[dict[str, Any]] | None = None,
    foreground_info: dict[str, Any] | None = None,
    app_notes: list[str] | None = None,
    mode: str = "drive",
) -> list[dict[str, Any]]:
    sys_msg = SYSTEM_PROMPT
    if mode == "guide":
        sys_msg += (
            "\nGUIDE MODE ACTIVE (GhostHands): Do NOT click, type, press keys, or open apps. "
            "Instead, teach and guide the user on screen using `point`, `draw_circle`, "
            "`draw_box`, `draw_arrow`, and `draw_answer`!\n"
        )
    elif mode == "dry_run":
        sys_msg += (
            "\nDRY-RUN MODE ACTIVE (GhostHands): Plan normally; pointer actions will preview "
            "on screen without clicking.\n"
        )
    if preferences.strip():
        sys_msg += f"\nUser preferences:\n{preferences.strip()}\n"
    if app_notes:
        sys_msg += "\nPer-app notes for active window:\n" + "\n".join(f"- {n}" for n in app_notes) + "\n"

    msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_msg}]
    if history:
        msgs.extend(history)

    full_text = user_prompt
    if foreground_info and foreground_info.get("title"):
        full_text += (
            f"\n\nForeground window: \"{foreground_info['title']}\" "
            f"(fullscreen={bool(foreground_info.get('is_fullscreen'))})"
        )
    if ui_hint.strip():
        full_text += f"\n\nActive window controls:\n{ui_hint.strip()}"

    if screen_b64:
        msgs.append({
            "role": "user",
            "content": [
                {"type": "text", "text": full_text},
                {"type": "image_url", "image_url": {"url": screen_b64}},
            ],
        })
    else:
        msgs.append({"role": "user", "content": full_text})
    return msgs


def _extract_json(raw_text: str) -> dict[str, Any]:
    import ast

    text = (raw_text or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()

    candidates: list[str] = []
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    astart, aend = text.find("["), text.rfind("]")
    if astart != -1 and aend > astart and (start == -1 or astart < start):
        candidates.append(text[astart : aend + 1])

    for cand in candidates:
        cleaned = re.sub(r",\s*([}\]])", r"\1", cand)
        for parser in (json.loads, ast.literal_eval):
            try:
                obj = parser(cleaned)
                if isinstance(obj, dict):
                    return obj
                if isinstance(obj, list):
                    return {"thought": "", "steps": obj, "reply": "Done."}
            except Exception:
                continue
    return {"thought": "", "steps": [{"action": "note", "text": raw_text.strip()}], "reply": raw_text.strip()}


def normalize_step(step: Any) -> dict[str, Any]:
    if not isinstance(step, dict):
        return {"action": "note", "text": str(step)}
    out = dict(step)
    act = str(out.get("action") or out.get("type") or "note").strip().lower()
    alias = {
        "open": "open_app",
        "launch": "open_app",
        "launch_app": "open_app",
        "open_website": "open_url",
        "open_link": "open_url",
        "goto": "browser_open",
        "navigate": "browser_open",
        "navigate_to": "browser_open",
        "play_video": "play_youtube",
        "play_song": "play_youtube",
        "youtube": "play_youtube",
        "hotkey": "press",
        "press_key": "press",
        "shortcut": "press",
        "type_text": "type",
        "input_text": "type",
        "click_element": "click",
        "left_click": "click",
        "fullscreen": "set_fullscreen",
        "circle": "draw_circle",
        "box": "draw_box",
        "arrow": "draw_arrow",
        "answer_card": "draw_answer",
        "clarification": "ask_user",
        "answer": "note",
        "finish": "done",
    }
    out["action"] = alias.get(act, act)
    if out["action"] == "press" and not out.get("text") and isinstance(out.get("keys"), list):
        out["text"] = "+".join(str(k).strip().lower() for k in out["keys"] if str(k).strip())
    if out["action"] == "open_app" and not out.get("target") and out.get("app"):
        out["target"] = out["app"]
    if out["action"] in {"open_url", "browser_open"} and not out.get("url"):
        out["url"] = out.get("target") or out.get("website") or out.get("link") or out.get("text") or ""
    if out["action"] == "play_youtube" and not out.get("query"):
        out["query"] = out.get("song") or out.get("video") or out.get("target") or out.get("text") or ""
    return out


def parse_and_order_plan(raw_response: str) -> dict[str, Any]:
    """Parse LLM JSON plan and topologically order steps via dsa.TaskDAG."""
    parsed = _extract_json(raw_response)
    raw_steps = parsed.get("steps") or []
    if not isinstance(raw_steps, list):
        raw_steps = [raw_steps]

    steps = [normalize_step(s) for s in raw_steps]
    id_to_step: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for idx, st in enumerate(steps):
        sid = str(st.get("id") or f"step_{idx}")
        st["id"] = sid
        id_to_step[sid] = st
        ordered_ids.append(sid)

    dag = TaskDAG()
    for sid in ordered_ids:
        dag.add_node(sid)
    for st in steps:
        sid = st["id"]
        deps = st.get("depends_on") or []
        if isinstance(deps, str):
            deps = [deps]
        for dep in deps:
            if dep in id_to_step:
                dag.add_edge(dep, sid)

    try:
        sorted_ids = dag.topological_sort()
        ordered_steps = [id_to_step[sid] for sid in sorted_ids]
    except ValueError:
        ordered_steps = steps

    return {
        "thought": str(parsed.get("thought") or ""),
        "steps": ordered_steps,
        "reply": str(parsed.get("reply") or ""),
    }
