"""Unit tests for the 4 ported GhostHands superfast & smart technologies."""

from __future__ import annotations

import unittest

from ai.chat_stream import iter_sse_events
from ai.hinglish import normalize_hinglish_command, romanize_hinglish
from ai.pointing_fast import match_label_coords
from os_control.desktop_state import describe_windows, find_open_site, find_open_window


class TestGhostHandsFastTech(unittest.TestCase):
    def test_sse_streaming_handles_split_chunks_and_done(self) -> None:
        chunks = [
            b'data: {"choices":[{"delta":{"content":"Hel',
            b'lo "}}]}\r\n\r\ndata: {"choices":[{"delta":{"content":"world"},',
            b'"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n',
        ]
        events = list(iter_sse_events(iter(chunks)))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["choices"][0]["delta"]["content"], "Hello ")
        self.assertEqual(events[1]["choices"][0]["delta"]["content"], "world")

    def test_hinglish_romanization_and_fast_command_mapping(self) -> None:
        self.assertEqual(romanize_hinglish("ठीक है, यूट्यूब खोल दिया"), "theek hai, YouTube khol diya")
        self.assertEqual(normalize_hinglish_command("chrome kholo"), "open chrome")
        self.assertEqual(normalize_hinglish_command("niche scroll karo"), "scroll down")

    def test_pointing_fast_unambiguous_label_match(self) -> None:
        words = [
            {"text": "Sign", "confidence": 0.95, "flags": 0, "rect": {"left": 100, "top": 200, "right": 150, "bottom": 230}},
            {"text": "In", "confidence": 0.92, "flags": 2, "rect": {"left": 155, "top": 200, "right": 180, "bottom": 230}},
        ]
        coords = match_label_coords(words, "the Sign In button", width=1000, height=1000)
        self.assertEqual(coords, (140, 215))

        # Ambiguous duplicate label must return None (safety!)
        dup = words + [
            {"text": "Sign", "confidence": 0.95, "flags": 0, "rect": {"left": 400, "top": 200, "right": 450, "bottom": 230}},
            {"text": "In", "confidence": 0.92, "flags": 2, "rect": {"left": 455, "top": 200, "right": 480, "bottom": 230}},
        ]
        self.assertIsNone(match_label_coords(dup, "Sign In", width=1000, height=1000))

    def test_desktop_state_find_site_window_and_describe(self) -> None:
        windows = [
            {"name": "Chrome", "app": "chrome.exe", "title": "Lo-fi Beats - YouTube - Google Chrome", "minimized": False},
            {"name": "Notepad", "app": "notepad.exe", "title": "notes.txt - Notepad", "minimized": True},
        ]
        yt = find_open_site(windows, "https://www.youtube.com/watch?v=123")
        self.assertIsNotNone(yt)
        self.assertEqual(yt["name"], "Chrome")

        np_win = find_open_window(windows, "notepad")
        self.assertIsNotNone(np_win)
        self.assertEqual(np_win["app"], "notepad.exe")

        desc = describe_windows(windows)
        self.assertIn("1. Chrome:", desc)
        self.assertIn("(minimized)", desc)


if __name__ == "__main__":
    unittest.main()
