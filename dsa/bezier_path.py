"""Human-like pointer trajectories using minimum-jerk easing & quadratic Bezier curves.

Direct Python port of GhostHands's app/motion.js with integer clamping guarantees
so overshoot and arc control points never escape screen bounds.
"""

from __future__ import annotations

import math
import random as _random
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: float
    y: float


@dataclass(frozen=True)
class TimedPoint:
    x: int
    y: int
    t: int  # milliseconds from start


@dataclass(frozen=True)
class WheelStep:
    dy: int
    delay: int  # milliseconds


def minimum_jerk(t: float) -> float:
    """5th-order minimum-jerk polynomial easing on [0, 1]."""
    return t * t * t * (10.0 - 15.0 * t + 6.0 * t * t)


def clamp_to(bounds: dict | None, x: float, y: float) -> tuple[float, float]:
    """Clamp logical pixel coordinates to display bounds {x, y, width, height}."""
    if not bounds:
        return x, y
    bx, by = bounds["x"], bounds["y"]
    bw, bh = bounds["width"], bounds["height"]
    cx = min(bx + bw - 1, max(bx, x))
    cy = min(by + bh - 1, max(by, y))
    return cx, cy


def duration(distance: float, slow: bool = False) -> int:
    """Fitts's law movement duration in milliseconds."""
    base, per, low, high = (200, 105, 170, 900) if slow else (150, 85, 120, 700)
    time_ms = base + per * math.log2(1.0 + distance / 24.0)
    return round(min(high, max(low, time_ms)))


def stroke(
    a: tuple[float, float],
    b: tuple[float, float],
    time_ms: float,
    bend: float,
    rand: Callable[[], float],
    step: float,
) -> list[dict[str, float]]:
    """Generate one curved, eased quadratic Bezier stroke from a to b."""
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    cx = (a[0] + b[0]) / 2.0 - (dy / length) * bend
    cy = (a[1] + b[1]) / 2.0 + (dx / length) * bend
    count = max(1, round(time_ms / step))
    phase = rand() * math.pi * 2.0
    tremor = min(1.2, length / 300.0)
    points: list[dict[str, float]] = []
    for i in range(1, count + 1):
        u = minimum_jerk(i / count)
        v = 1.0 - u
        wobble = math.sin(phase + u * math.pi * 3.0) * tremor * math.sin(u * math.pi)
        px = v * v * a[0] + 2.0 * v * u * cx + u * u * b[0] - (dy / length) * wobble
        py = v * v * a[1] + 2.0 * v * u * cy + u * u * b[1] + (dx / length) * wobble
        points.append({"x": px, "y": py, "t": (time_ms * i) / count})
    return points


def human_path(
    start: dict | tuple[float, float],
    end: dict | tuple[float, float],
    *,
    slow: bool = False,
    bounds: dict | None = None,
    rand: Callable[[], float] | None = None,
    step: int = 8,
) -> list[TimedPoint]:
    """Build a human-like pointer path ending exactly on ``end``.

    Time complexity: O(duration / step).
    """
    rng = rand if rand is not None else _random.random
    sx, sy = (start["x"], start["y"]) if isinstance(start, dict) else start
    ex, ey = (end["x"], end["y"]) if isinstance(end, dict) else end
    ex_i, ey_i = int(round(ex)), int(round(ey))
    dx = ex - sx
    dy = ey - sy
    distance = math.hypot(dx, dy)
    if distance < 2.0:
        return [TimedPoint(x=ex_i, y=ey_i, t=0)]

    time_ms = duration(distance, slow)
    sign = -1.0 if rng() < 0.5 else 1.0
    bend = sign * min(80.0, distance * (0.03 + rng() * 0.08))

    if distance > 240.0:
        over = min(14.0, distance * 0.025) * (0.6 + rng() * 0.4)
        ux, uy = dx / distance, dy / distance
        px, py = clamp_to(bounds, ex + ux * over - uy * over * 0.3, ey + uy * over + ux * over * 0.3)
        main_ms = round(time_ms * 0.84)
        settle_ms = max(70, time_ms - main_ms)
        raw = stroke((sx, sy), (px, py), main_ms, bend, rng, step)
        raw.extend(
            {"x": p["x"], "y": p["y"], "t": p["t"] + main_ms}
            for p in stroke((px, py), (ex, ey), settle_ms, 0.0, rng, step)
        )
    else:
        raw = stroke((sx, sy), (ex, ey), time_ms, bend, rng, step)

    route: list[TimedPoint] = []
    for p in raw:
        qx, qy = clamp_to(bounds, round(p["x"]), round(p["y"]))
        qxi, qyi = int(qx), int(qy)
        if route and route[-1].x == qxi and route[-1].y == qyi:
            continue
        route.append(TimedPoint(x=qxi, y=qyi, t=round(p["t"])))

    if not route or route[-1].x != ex_i or route[-1].y != ey_i:
        route.append(TimedPoint(x=ex_i, y=ey_i, t=time_ms))
    return route


def settle_before_click(rand: Callable[[], float] | None = None) -> int:
    """Short varied pause in milliseconds before pressing mouse button."""
    rng = rand if rand is not None else _random.random
    return round(45.0 + rng() * 55.0)


def wheel_path(dy: int) -> list[WheelStep]:
    """Split a scroll delta into integer 120-unit wheel detents."""
    count = min(16, max(1, math.floor(abs(dy) / 120.0)))
    result: list[WheelStep] = []
    sent = 0
    for i in range(1, count + 1):
        total = dy if i == count else round((dy * i) / count / 120.0) * 120
        delay = 0 if i == 1 else round(16.0 + 24.0 * abs((2.0 * i) / count - 1.0))
        result.append(WheelStep(dy=int(total - sent), delay=delay))
        sent = total
    return result
