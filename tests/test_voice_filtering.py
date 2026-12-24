"""Regression tests for ambient-speech filtering and wake-word gating."""

from __future__ import annotations

import unittest

from ai.voice import clean_transcript, strip_wake_word
from settings_store import UserSettings
from ui.ghosthands_bar_ui import _VOICE_THRESHOLDS


class TestVoiceFiltering(unittest.TestCase):
    def test_clean_transcript_rejects_hallucinations_and_loops(self) -> None:
        self.assertEqual(clean_transcript("Thanks for watching!"), "")
        self.assertEqual(clean_transcript("Bye-bye."), "")
        self.assertEqual(clean_transcript("No, no, no, no, no, no, no, no, no"), "")
        self.assertEqual(clean_transcript("   "), "")
        self.assertEqual(clean_transcript("!!!"), "")
        self.assertEqual(clean_transcript("  open   notepad "), "open notepad")

    def test_strip_wake_word(self) -> None:
        self.assertEqual(strip_wake_word("Hey GhostHands, open notepad"), "open notepad")
        self.assertEqual(strip_wake_word("ghosthands open camera"), "open camera")
        self.assertEqual(strip_wake_word("hey ghost hands"), "")
        self.assertIsNone(strip_wake_word("Thanks for watching"))
        self.assertEqual(strip_wake_word("Hey Ghost Hands, open notepad"), "open notepad")
        self.assertEqual(strip_wake_word("Okay Ghosthands notepad"), "notepad")
        self.assertEqual(strip_wake_word("OK ghost hands mute"), "mute")
        self.assertIsNone(strip_wake_word("Okay let's go"))
        self.assertIsNone(strip_wake_word("Your voice sounds great"))

    def test_sensitivity_thresholds_are_ordered(self) -> None:
        self.assertGreater(_VOICE_THRESHOLDS["low"], _VOICE_THRESHOLDS["balanced"])
        self.assertGreater(_VOICE_THRESHOLDS["balanced"], _VOICE_THRESHOLDS["high"])
        self.assertTrue(UserSettings().voice_sensitivity)
        self.assertTrue(UserSettings().require_wake_word)


if __name__ == "__main__":
    unittest.main()
