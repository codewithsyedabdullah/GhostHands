"""Axis-Aligned Bounding Box (AABB) geometry & BarBounds anchor clamping.

Direct Python port of GhostHands's app/bar-bounds.js plus spatial helpers for UI
element grounding and hit-testing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

COMPACT_BAR = {"width": 240, "height": 42}


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def left(self) -> float:
        return self.x

    @property
    def top(self) -> float:
        return self.y

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)

    def contains(self, px: float, py: float) -> bool:
        return self.left <= px <= self.right and self.top <= py <= self.bottom

    def intersects(self, other: Rect) -> bool:
        return not (
            self.right <= other.left
            or self.left >= other.right
            or self.bottom <= other.top
            or self.top >= other.bottom
        )

    def iou(self, other: Rect) -> float:
        ix1 = max(self.left, other.left)
        iy1 = max(self.top, other.top)
        ix2 = min(self.right, other.right)
        iy2 = min(self.bottom, other.bottom)
        inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
        union = self.area() + other.area() - inter
        return inter / union if union > 0 else 0.0

    def to_dict(self) -> dict[str, int]:
        return {
            "x": int(self.x),
            "y": int(self.y),
            "width": int(self.width),
            "height": int(self.height),
        }


class BarBounds:
    """Keep the floating bar anchored at top-center while clamping inside work area."""

    def __init__(self) -> None:
        self.center: float = 0.0
        self.top: int = 0
        self.last: dict[str, int] | None = None

    def anchor(self) -> dict[str, float] | None:
        if not self.last:
            return None
        return {"center": self.center, "top": self.last["y"]}

    def place(
        self,
        area: dict[str, int],
        current: dict[str, int] | None = None,
        size: dict[str, int] | None = None,
    ) -> dict[str, int]:
        target = size if size is not None else COMPACT_BAR

        def within(val: float, low: float, high: float) -> int:
            return int(min(high, max(low, math.ceil(val))))

        width = within(target["width"], 180, min(area["width"], 480))
        height = within(target["height"], COMPACT_BAR["height"], area["height"] - 24)

        if not current:
            self.center = area["x"] + area["width"] / 2.0
            self.top = area["y"] + 7
        elif self.last is None or current["x"] != self.last["x"] or current["y"] != self.last["y"]:
            last_w = self.last["width"] if self.last else current["width"]
            self.center = current["x"] + last_w / 2.0
            self.top = current["y"]

        x = max(
            area["x"],
            min(round(self.center - width / 2.0), area["x"] + area["width"] - width),
        )
        y = max(area["y"], min(self.top, area["y"] + area["height"] - height))
        self.last = {"x": int(x), "y": int(y), "width": int(width), "height": int(height)}
        return self.last

    def fit(
        self,
        display_bounds: dict[str, int],
        work_area: dict[str, int],
        primary_work_area: dict[str, int],
        current: dict[str, int],
        size: dict[str, int] | None = None,
    ) -> dict[str, int]:
        chosen_size = size if size is not None else (self.last or current)
        if (
            current["x"] + current["width"] <= display_bounds["x"]
            or current["y"] + current["height"] <= display_bounds["y"]
            or current["x"] >= display_bounds["x"] + display_bounds["width"]
            or current["y"] >= display_bounds["y"] + display_bounds["height"]
        ):
            return self.place(primary_work_area, None, chosen_size)
        return self.place(work_area, current, chosen_size)
