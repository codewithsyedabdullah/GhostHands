"""Unrestricted OS & Browser Automation package."""

from os_control.browser import browser_open
from os_control.input_controller import (
    click,
    copy_image_to_clipboard,
    drag_bezier,
    move,
    normalize_chord,
    press_chord,
    scroll,
    type_text,
    wait,
)
from os_control.launcher import normalize_url, open_app, open_url
from os_control.screen_capture import capture_screen_base64, list_ui_elements
from os_control.window_manager import focus_window, list_windows

__all__ = [
    "browser_open",
    "capture_screen_base64",
    "click",
    "copy_image_to_clipboard",
    "drag_bezier",
    "focus_window",
    "list_ui_elements",
    "list_windows",
    "move",
    "normalize_chord",
    "normalize_url",
    "open_app",
    "open_url",
    "press_chord",
    "scroll",
    "type_text",
    "wait",
]
