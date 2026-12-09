"""Mouse control for GhostHands (PyAutoGUI wrapper)."""

from __future__ import annotations


def _pg():
    import pyautogui  # type: ignore

    pyautogui.FAILSAFE = True
    return pyautogui


def move_to(x: int, y: int, duration: float = 0.1) -> None:
    _pg().moveTo(x, y, duration=duration)


def click(x: int | None = None, y: int | None = None) -> None:
    _pg().click(x=x, y=y)


def scroll(amount: int) -> None:
    _pg().scroll(amount)
