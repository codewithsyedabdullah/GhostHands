"""Regression tests: GhostHands has one UI window and one voice/Live session."""

from __future__ import annotations

import inspect
import unittest
from unittest.mock import MagicMock, patch


class TestSingleGhostHandsUI(unittest.TestCase):
    def test_main_launches_one_bar_window_for_bar_and_orb_modes(self) -> None:
        import main

        with (
            patch("os_control.input_controller._ensure_dpi_aware"),
            patch("ui.ghosthands_bar_ui.launch_ghosthands_bar_ui") as launch,
        ):
            with patch("sys.argv", ["main.py"]):
                self.assertEqual(main.main(), 0)
            launch.assert_called_once_with(theme_mode="dark", orb_mode=False)

        with (
            patch("os_control.input_controller._ensure_dpi_aware"),
            patch("ui.ghosthands_bar_ui.launch_ghosthands_bar_ui") as launch,
        ):
            with patch("sys.argv", ["main.py", "--orb"]):
                self.assertEqual(main.main(), 0)
            launch.assert_called_once_with(theme_mode="dark", orb_mode=True)

    def test_no_second_window_switch_remains(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        self.assertFalse(hasattr(GhostHandsBarWindow, "_switch_to_orb"))
        self.assertTrue(hasattr(GhostHandsBarWindow, "_toggle_orb_mode"))

    def test_orb_mode_only_changes_presentation(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        source = inspect.getsource(GhostHandsBarWindow._set_orb_mode)
        self.assertNotIn(".stop()", source)
        self.assertNotIn("GhostHandsOrbWindow", source)

        win = MagicMock()
        win._orb_mode = False
        GhostHandsBarWindow._toggle_orb_mode(win)
        win._set_orb_mode.assert_called_once_with(True)


if __name__ == "__main__":
    unittest.main()
