"""Regression tests for hardened Windows launcher (eliminates raw Start-Process errors)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from os_control import launcher
from tools.system import run_shell


class TestLauncherHardening(unittest.TestCase):
    def test_no_raw_powershell_start_process_in_launch_native(self) -> None:
        with patch("os_control.launcher.platform.system", return_value="Windows"), \
             patch("os_control.launcher.os.startfile", side_effect=OSError("not found"), create=True), \
             patch("os_control.launcher.shutil.which", return_value=None), \
             patch("os_control.launcher._lookup_registry_app_path", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                launcher._launch_native("nonexistent_app_xyz")
            msg = str(ctx.exception)
            self.assertNotIn("Start-Process", msg)
            self.assertIn("Couldn't launch", msg)

    def test_web_fallback_triggers_when_protocol_missing(self) -> None:
        with patch("os_control.launcher._launch_native", side_effect=RuntimeError("not installed")), \
             patch("os_control.launcher.open_url", return_value="https://open.spotify.com") as mock_url:
            out = launcher.open_app("spotify")
            self.assertEqual(out, "https://open.spotify.com")
            mock_url.assert_called_once_with("https://open.spotify.com")

    def test_missing_app_gives_friendly_message(self) -> None:
        with patch("os_control.launcher._discover_start_menu_apps", return_value={}), \
             patch("os_control.launcher._discover_uwp_apps", return_value={}), \
             patch("os_control.launcher._lookup_registry_app_path", return_value=None), \
             patch("os_control.launcher._launch_native", side_effect=RuntimeError("not found")):
            with self.assertRaises(RuntimeError) as ctx:
                launcher.open_app("totally_fake_app_999")
            self.assertIn("Couldn't find 'totally_fake_app_999'", str(ctx.exception))

    def test_run_shell_empty_command(self) -> None:
        self.assertEqual(run_shell("   "), "Empty command.")



    def test_multistep_open_command_not_hijacked(self) -> None:
        from ai.local_commands import LocalCommands

        lc = LocalCommands()
        # Must go to AI orchestrator instead of open_app("notepad and write hello")
        self.assertIsNone(lc.match("open notepad and write hello"))
        self.assertIsNone(lc.match("open chrome then go to github"))
        # Single-app open stays instant 0ms
        self.assertEqual(lc.match("open notepad"), {"action": "open_app", "target": "notepad"})
        # YouTube search works instantly
        res = lc.match("open youtube and search python tutorial")
        self.assertIsNotNone(res)
        self.assertEqual(res["action"], "open_url")
        self.assertIn("youtube.com/results?search_query=python+tutorial", res["url"])


    def test_camera_and_head_text_overlay(self) -> None:
        from ai.local_commands import LocalCommands
        from ai.orchestrator import AgentOrchestrator
        from settings_store import UserSettings

        lc = LocalCommands()
        self.assertEqual(lc.match("open camera"), {"action": "open_app", "target": "camera"})
        self.assertEqual(
            lc.match("make name abdullah on my head"),
            {"action": "overlay_text", "text": "Abdullah", "x": 500, "y": 180},
        )
        self.assertEqual(
            lc.match("overlay hello world"),
            {"action": "overlay_text", "text": "Hello World", "x": 500, "y": 240},
        )
        self.assertEqual(lc.match("clear overlay"), {"action": "clear_drawings"})

        orch = AgentOrchestrator(UserSettings(speak_replies=False))
        with patch("ai.orchestrator.draw_text_overlay") as mock_draw:
            out = orch._execute_step({"action": "overlay_text", "text": "Abdullah", "x": 500, "y": 180})
            self.assertEqual(out, "Displayed text overlay")
            mock_draw.assert_called_once_with("Abdullah", x=500.0, y=180.0)

if __name__ == "__main__":
    unittest.main()
