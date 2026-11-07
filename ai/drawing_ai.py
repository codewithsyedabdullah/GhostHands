"""AI-Driven Vector Drawing Engine for MS Paint (zero hardcoded subject templates).

- Uses the active LLM to synthesize rich, layered JSON vector primitives for ANY subject.
- Supports all coordinate schemas (x1/y1/x2/y2, x/y/w/h, cx/cy/r, points, cubic Bezier).
- Pastes cleanly into MS Paint via Windows CF_DIB clipboard (Ctrl+V).
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from PIL import Image, ImageDraw

from dsa.graph import cubic_bezier_points
from os_control.input_controller import copy_image_to_clipboard, press_chord, wait
from os_control.launcher import open_app

_DRAW_SYSTEM_PROMPT = """You are a vector artist AI. Given a drawing subject, output ONLY a JSON array of 15 to 40 drawing primitives on a 960x640 canvas (x: 0..960, y: 0..640).
Supported primitive objects:
- {"type": "rect", "x1": int, "y1": int, "x2": int, "y2": int, "fill": "#hex", "outline": "#hex", "width": int}
- {"type": "rounded_rect", "x1": int, "y1": int, "x2": int, "y2": int, "radius": int, "fill": "#hex", "outline": "#hex", "width": int}
- {"type": "circle", "cx": int, "cy": int, "r": int, "fill": "#hex", "outline": "#hex", "width": int}
- {"type": "ellipse", "x1": int, "y1": int, "x2": int, "y2": int, "fill": "#hex", "outline": "#hex", "width": int}
- {"type": "polygon", "points": [[x,y], ...], "fill": "#hex", "outline": "#hex"}
- {"type": "line", "x1": int, "y1": int, "x2": int, "y2": int, "outline": "#hex", "width": int}
- {"type": "curve", "p0": [x,y], "p1": [x,y], "p2": [x,y], "p3": [x,y], "outline": "#hex", "width": int}
- {"type": "arc", "x1": int, "y1": int, "x2": int, "y2": int, "start": deg, "end": deg, "outline": "#hex", "width": int}
Output ONLY the JSON array. Make the drawing recognizable, well-proportioned, and detailed."""


def _norm_box(shape: dict[str, Any]) -> tuple[int, int, int, int]:
    """Normalize any bounding box schema (x1/y1/x2/y2, x/y/w/h, cx/cy/r) safely."""
    s = {str(k).lower(): v for k, v in shape.items()}
    if "x1" in s and "y1" in s and "x2" in s and "y2" in s:
        x1, y1, x2, y2 = int(float(s["x1"])), int(float(s["y1"])), int(float(s["x2"])), int(float(s["y2"]))
        return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)

    if "cx" in s and "cy" in s:
        cx, cy = float(s["cx"]), float(s["cy"])
        rx = float(s.get("rx") or s.get("r") or s.get("radius") or 40)
        ry = float(s.get("ry") or s.get("r") or s.get("radius") or rx)
        return int(cx - rx), int(cy - ry), int(cx + rx), int(cy + ry)

    if "x" in s and "y" in s:
        x, y = float(s["x"]), float(s["y"])
        if "r" in s or "radius" in s:
            r = float(s.get("r") or s.get("radius") or 40)
            return int(x - r), int(y - r), int(x + r), int(y + r)
        w = float(s.get("w") or s.get("width") or 80)
        h = float(s.get("h") or s.get("height") or 80)
        return int(x), int(y), int(x + w), int(y + h)

    return 100, 100, 220, 220


def render_primitives(
    primitives: list[dict[str, Any]],
    width: int = 960,
    height: int = 640,
    background: str = "#FFFFFF",
) -> Image.Image:
    """Render structured vector primitives onto a crisp PIL canvas."""
    img = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(img)

    for raw_shape in primitives:
        if not isinstance(raw_shape, dict):
            continue
        shape = {str(k).lower(): v for k, v in raw_shape.items()}
        kind = str(shape.get("type") or shape.get("shape") or "").lower()
        fill = shape.get("fill") or shape.get("color")
        outline = shape.get("outline") or shape.get("stroke") or "#1E293B"
        stroke = int(float(shape.get("width") or shape.get("stroke_width") or 3))

        if kind in {"rect", "rectangle", "box"}:
            x1, y1, x2, y2 = _norm_box(shape)
            draw.rectangle([x1, y1, x2, y2], fill=fill, outline=outline, width=stroke)
        elif kind == "rounded_rect":
            x1, y1, x2, y2 = _norm_box(shape)
            r = int(float(shape.get("radius") or 16))
            draw.rounded_rectangle([x1, y1, x2, y2], radius=r, fill=fill, outline=outline, width=stroke)
        elif kind in {"circle", "ellipse", "oval"}:
            x1, y1, x2, y2 = _norm_box(shape)
            draw.ellipse([x1, y1, x2, y2], fill=fill, outline=outline, width=stroke)
        elif kind == "line":
            pts = shape.get("points")
            if isinstance(pts, list) and len(pts) >= 2:
                coords = [(int(float(p[0])), int(float(p[1]))) for p in pts]
                draw.line(coords, fill=outline, width=stroke)
            else:
                x1, y1, x2, y2 = _norm_box(shape)
                draw.line([x1, y1, x2, y2], fill=outline, width=stroke)
        elif kind in {"polygon", "triangle"}:
            pts = [(int(float(p[0])), int(float(p[1]))) for p in shape.get("points", [])]
            if len(pts) >= 3:
                draw.polygon(pts, fill=fill, outline=outline)
        elif kind == "curve":
            if all(k in shape for k in ("p0", "p1", "p2", "p3")):
                pts = cubic_bezier_points(
                    tuple(shape["p0"]),
                    tuple(shape["p1"]),
                    tuple(shape["p2"]),
                    tuple(shape["p3"]),
                    steps=int(shape.get("steps") or 28),
                )
                draw.line(pts, fill=outline, width=stroke)
        elif kind == "arc":
            x1, y1, x2, y2 = _norm_box(shape)
            start = float(shape.get("start") or 0)
            end = float(shape.get("end") or 180)
            draw.arc([x1, y1, x2, y2], start=start, end=end, fill=outline, width=stroke)
        elif kind == "text":
            x = int(float(shape.get("x") or shape.get("x1") or 100))
            y = int(float(shape.get("y") or shape.get("y1") or 100))
            draw.text((x, y), str(shape.get("text") or ""), fill=outline)

    return img


def generate_ai_primitives(prompt: str, llm_client: Any = None) -> list[dict[str, Any]]:
    """Ask the LLM to generate vector primitives dynamically (no hardcoded subjects)."""
    if llm_client is None:
        raise ValueError("AI client required to generate vector primitives for MS Paint.")

    raw = llm_client.chat(
        [
            {"role": "system", "content": _DRAW_SYSTEM_PROMPT},
            {"role": "user", "content": f"Draw: {prompt}"},
        ],
        temperature=0.3,
    )
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, flags=re.IGNORECASE)
    text = fenced.group(1).strip() if fenced else raw.strip()
    start, end = text.find("["), text.rfind("]")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, list) and parsed:
            return parsed
    raise ValueError(f"AI did not return valid drawing primitives for '{prompt}'.")


def draw_in_paint(
    prompt: str,
    primitives: list[dict[str, Any]] | None = None,
    llm_client: Any = None,
    save_path: str | None = None,
    paste_into_paint: bool = True,
) -> str:
    """Render AI-generated vector primitives, optionally save PNG, and paste into MS Paint."""
    shapes = primitives if primitives else generate_ai_primitives(prompt, llm_client=llm_client)
    img = render_primitives(shapes)

    if save_path:
        out = os.path.abspath(os.path.expanduser(save_path))
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        img.save(out)

    if paste_into_paint:
        copied = copy_image_to_clipboard(img)
        if copied:
            open_app("mspaint")
            wait(1.2)
            press_chord("ctrl+v")
            return f"Drawn '{prompt}' and pasted into MS Paint."

    fallback_path = save_path or os.path.join(os.path.expanduser("~"), "Downloads", "ghosthands_drawing.png")
    os.makedirs(os.path.dirname(fallback_path) or ".", exist_ok=True)
    img.save(fallback_path)
    return fallback_path
