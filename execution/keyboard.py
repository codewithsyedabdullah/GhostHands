"""Keyboard control for GhostHands.

Wraps PyAutoGUI when available. Functions are mockable in tests.
"""

from __future__ import annotations

import time


def _pg():
    import pyautogui  # type: ignore

    pyautogui.FAILSAFE = True
    return pyautogui


def type_text(text: str, interval: float = 0.02) -> None:
    _pg().write(text, interval=interval)


def hotkey(*keys: str) -> None:
    _pg().hotkey(*keys)


def press(key: str) -> None:
    _pg().press(key)


def wait(seconds: float) -> None:
    time.sleep(seconds)
