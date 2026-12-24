"""Regression tests: GhostHands has one UI window and one voice/Live session."""

from __future__ import annotations

import inspect
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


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


class TestGhostHandsLiveUI(unittest.TestCase):
    def test_live_button_states_are_distinct(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win.palette = MagicMock(
            surface="#111111", border="#222222", accent_text="#333333", accent="#444444"
        )
        labels = {}
        for state in ("off", "connecting", "live", "reconnecting", "error"):
            GhostHandsBarWindow._style_live_btn(win, state)
            labels[state] = win.live_btn.setText.call_args[0][0]
        self.assertEqual(labels["live"], "■ Live On")
        self.assertEqual(labels["connecting"], "◌ Connecting")
        self.assertEqual(labels["reconnecting"], "↻ Reconnecting")
        self.assertEqual(labels["error"], "↻ Retry Live")
        self.assertEqual(labels["off"], "Live")

    def test_typed_command_uses_live_socket_instead_of_rest(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win._busy = False
        win._last_submit_at = 0.0
        win._is_live_active.return_value = True
        win.input_ed.text.return_value = "  open notepad  "
        GhostHandsBarWindow._submit_text(win)
        win._live_session.send_text.assert_called_once_with("open notepad")
        win._run_prompt_async.assert_not_called()
        win.input_ed.remember.assert_called_once_with("open notepad")

    def test_live_error_state_invites_retry_and_restores_mic(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win._live_session = None
        win._user_muted = False
        win.settings = MagicMock(always_listen=True)
        win.listener.is_running = False
        GhostHandsBarWindow._on_live_state(win, "error", "1011 internal error")
        self.assertEqual(win._live_state, "error")
        win._style_live_btn.assert_called_once_with("error")
        win._start_voice.assert_called_once()
        reply = win.signals.reply.emit.call_args[0][0]
        self.assertIn("1011", reply)

    def test_short_err_maps_known_failures_to_helpful_text(self) -> None:
        from ui.ghosthands_bar_ui import _short_err

        self.assertIn("API key", _short_err("API_KEY_INVALID"))
        self.assertIn("reconnecting", _short_err("server returned 1011"))
        self.assertIn("Rate limit", _short_err("429 too many requests"))

    def test_command_history_recall(self) -> None:
        from PySide6.QtWidgets import QApplication

        from ui.ghosthands_bar_ui import _CommandLineEdit

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        ed = _CommandLineEdit()
        ed.remember("first command")
        ed.remember("second command")
        self.assertEqual(ed.history, ["second command", "first command"])


    def test_submit_debounce_prevents_duplicate_commands(self) -> None:
        import time

        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win._busy = False
        win._last_submit_at = time.monotonic()
        win.input_ed.text.return_value = "open notepad"
        GhostHandsBarWindow._submit_text(win)
        win._live_session.send_text.assert_not_called()
        win._run_prompt_async.assert_not_called()

    def test_status_updates_are_coalesced(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win._status_timer.isActive.return_value = False
        win._live_state = "off"
        win._busy = False
        win.subtitle_lbl.text.return_value = ""
        GhostHandsBarWindow._set_status(win, "● Working…", True)
        self.assertEqual(win._pending_status, ("● Working…", True))
        win._status_timer.start.assert_called_once()
        GhostHandsBarWindow._flush_status(win)
        win.subtitle_lbl.setText.assert_called_once_with("● Working…")

    def test_audio_level_hysteresis_prevents_flicker(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win._live_state = "off"
        win._busy = False
        win.listener.is_running = True
        win._level_display = 0.18
        win._level_target = 0.18
        win.mic_btn.text.return_value = "● Listening"
        GhostHandsBarWindow._tick_level(win)
        win.mic_btn.setText.assert_called_with("◉ Hearing")

        win.mic_btn.text.return_value = "◉ Hearing"
        win._level_display = 0.12
        win._level_target = 0.12
        GhostHandsBarWindow._tick_level(win)
        self.assertEqual(win.mic_btn.setText.call_count, 1)

        win._level_display = 0.05
        win._level_target = 0.05
        GhostHandsBarWindow._tick_level(win)
        win.mic_btn.setText.assert_called_with("● Listening")


    def test_voice_commands_require_wake_word_when_enabled(self) -> None:
        from ui.ghosthands_bar_ui import GhostHandsBarWindow

        win = MagicMock()
        win._busy = False
        win._is_live_active.return_value = False
        win.settings = MagicMock(
            base_url="",
            api_key="",
            voice_language="en",
            whisper_model="base",
            require_wake_word=True,
            wake_word="hey ghosthands",
        )
        with patch("ui.ghosthands_bar_ui.transcribe_wav", return_value="open notepad"):
            GhostHandsBarWindow._on_voice_wav(win, b"fake-wav")
        win._run_prompt_async.assert_not_called()

        with patch("ui.ghosthands_bar_ui.transcribe_wav", return_value="Hey GhostHands, open notepad"):
            GhostHandsBarWindow._on_voice_wav(win, b"fake-wav")
        win._run_prompt_async.assert_called_once_with("open notepad")

        win._run_prompt_async.reset_mock()
        with patch("ui.ghosthands_bar_ui.transcribe_wav", return_value="No, no, no, no, no, no"):
            GhostHandsBarWindow._on_voice_wav(win, b"fake-wav")
        win._run_prompt_async.assert_not_called()


if __name__ == "__main__":
    unittest.main()
