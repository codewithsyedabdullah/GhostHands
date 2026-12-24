"""Regression tests for the 'says it did it but didn't' bugs: scroll/click verification, strict app matching."""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from PIL import Image

from ai.gemini_live import (
    DESKTOP_TOOL_DECLARATIONS,
    GeminiLiveSession,
    build_system_instruction,
    execute_tool_call,
)
from os_control import actions, launcher, verify
from os_control.app_resolver import compact, resolve_app, score_name
from settings_store import UserSettings


def _page(seed: int = 1, h: int = 600, w: int = 320) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (rng.random((h, w)) * 255).astype(np.uint8)


def _img(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(arr, mode="L")


class TestAppResolver(unittest.TestCase):
    def test_open_code_is_exact_match_for_opencode_not_vscode(self) -> None:
        self.assertEqual(score_name("Open Code", "OpenCode"), 100)
        self.assertLess(score_name("code", "Visual Studio Code"), 75)
        self.assertLess(score_name("Open Code", "Visual Studio Code"), 75)
        m = resolve_app("Open Code", [("start_menu", {"visual studio code": "vsc.lnk", "opencode": "oc.lnk"})])
        self.assertEqual((m.name, m.target), ("opencode", "oc.lnk"))

    def test_short_word_never_auto_matches_longer_product(self) -> None:
        m = resolve_app("code", [("start_menu", {"visual studio code": "vsc.lnk"})])
        self.assertTrue(m is None or m.score < 75)

    def test_small_typo_still_matches(self) -> None:
        m = resolve_app("notepadd", [("start_menu", {"notepad": "n.lnk", "paint": "p.lnk"})])
        self.assertEqual(m.name, "notepad")
        self.assertGreaterEqual(m.score, 75)

    def test_unrelated_names_do_not_match(self) -> None:
        self.assertEqual(score_name("spotify", "slack"), 0)
        self.assertEqual(score_name("camera", "calculator"), 0)

    def test_ambiguity_is_flagged_not_guessed(self) -> None:
        m = resolve_app("studio", [("start_menu", {"studio one": "a", "studio two": "b"})])
        self.assertTrue(m is not None and m.ambiguous)

    def test_compact(self) -> None:
        self.assertEqual(compact("Open  Code!"), "opencode")


class TestLauncherStrictness(unittest.TestCase):
    def setUp(self) -> None:
        launcher.reset_launch_cooldowns()

    def _patch_sources(self, start: dict[str, str]):
        return (
            patch("os_control.launcher._discover_start_menu_apps", return_value=start),
            patch("os_control.launcher._discover_uwp_apps", return_value={}),
            patch("os_control.launcher._discover_installed_exes", return_value={}),
            patch("os_control.launcher._discover_path_commands", return_value={}),
            patch("os_control.launcher._lookup_registry_app_path", return_value=None),
        )

    def test_open_code_launches_opencode_when_installed(self) -> None:
        ps = self._patch_sources({"opencode": r"C:\Apps\OpenCode.lnk", "visual studio code": r"C:\Apps\VSCode.lnk"})
        with ps[0], ps[1], ps[2], ps[3], ps[4], patch("os_control.launcher._launch_native") as launch:
            launcher.open_app("Open Code")
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args[0], r"C:\Apps\OpenCode.lnk")
        self.assertEqual(launcher.open_app_info()["name"], "opencode")

    def test_open_code_falls_back_to_vscode_but_says_so(self) -> None:
        ps = self._patch_sources({})
        with ps[0], ps[1], ps[2], ps[3], ps[4], patch("os_control.launcher._launch_native") as launch:
            launcher.open_app("open code")
        self.assertEqual(launch.call_args.args[0], "code")
        info = launcher.open_app_info()
        self.assertTrue(info.get("verb_stripped"))

    def test_low_confidence_fuzzy_never_launches_a_lookalike(self) -> None:
        ps = self._patch_sources({"visual studio code": r"C:\Apps\VSCode.lnk"})
        with ps[0], ps[1], ps[2], ps[3], ps[4], \
             patch("os_control.launcher._launch_native", side_effect=RuntimeError("nope")) as launch:
            with self.assertRaises(RuntimeError) as ctx:
                launcher.open_app("opencodx")
        self.assertNotIn(r"C:\Apps\VSCode.lnk", [c.args[0] for c in launch.call_args_list])
        self.assertIn("Couldn't find", str(ctx.exception))

    def test_failed_launch_is_retryable_immediately(self) -> None:
        ps = self._patch_sources({})
        with ps[0], ps[1], ps[2], ps[3], ps[4], \
             patch("os_control.launcher._launch_native", side_effect=RuntimeError("nope")):
            with self.assertRaises(RuntimeError):
                launcher.open_app("zzzfakeapp")
            with self.assertRaises(RuntimeError) as ctx:  # must NOT come back as fake "(already opened)" success
                launcher.open_app("zzzfakeapp")
        self.assertIn("Couldn't find", str(ctx.exception))

    def test_local_command_keeps_full_phrase_for_ambiguous_code(self) -> None:
        from ai.local_commands import LocalCommands

        lc = LocalCommands()
        self.assertEqual(lc.match("open code"), {"action": "open_app", "target": "open code"})
        self.assertEqual(lc.match("open notepad"), {"action": "open_app", "target": "notepad"})


class TestScrollDetection(unittest.TestCase):
    def test_detects_scroll_down(self) -> None:
        pg = _page()
        det = verify.detect_vertical_scroll(_img(pg[0:300]), _img(pg[60:360]))
        self.assertTrue(det["changed"])
        self.assertEqual(det["direction"], "down")

    def test_detects_scroll_up(self) -> None:
        pg = _page()
        det = verify.detect_vertical_scroll(_img(pg[100:400]), _img(pg[40:340]))
        self.assertTrue(det["changed"])
        self.assertEqual(det["direction"], "up")

    def test_identical_frames_mean_no_scroll(self) -> None:
        pg = _page()
        det = verify.detect_vertical_scroll(_img(pg[0:300]), _img(pg[0:300]))
        self.assertFalse(det["changed"])

    def test_unknown_capture_does_not_claim_failure(self) -> None:
        self.assertTrue(verify.detect_vertical_scroll(None, None)["changed"])


class TestFindElement(unittest.TestCase):
    CONTROLS = [
        {"name": "Search", "role": "Edit", "x": 500, "y": 80},
        {"name": "Search results", "role": "Text", "x": 500, "y": 300},
        {"name": "Save", "role": "Button", "x": 100, "y": 900},
        {"name": "Save as", "role": "MenuItem", "x": 200, "y": 40},
    ]

    def test_exact_beats_substring(self) -> None:
        el, kind = actions.find_element(self.CONTROLS, "Save")
        self.assertEqual((el["name"], kind), ("Save", "exact"))

    def test_interactive_beats_text(self) -> None:
        el, _ = actions.find_element(self.CONTROLS, "search")
        self.assertEqual(el["role"], "Edit")

    def test_weak_guess_rejected(self) -> None:
        self.assertIsNone(actions.find_element(self.CONTROLS, "Bluetooth"))


class TestVerifiedScroll(unittest.TestCase):
    def _env(self, frames):
        tgt = {"hwnd": 7, "title": "Docs - Chrome", "rect": (0, 0, 1000, 800), "process": "chrome"}
        it = iter(frames)
        return (
            patch.object(actions, "_IS_WIN", True),
            patch.object(actions, "_ensure_target_window", return_value=tgt),
            patch.object(verify, "grab_gray", side_effect=lambda *a, **k: next(it)),
            patch.object(verify, "activate_window", return_value=True),
            patch("os_control.input_controller.scroll"),
            patch("os_control.input_controller.press_chord"),
            patch("os_control.actions.time.sleep"),
        )

    def test_reports_success_only_when_content_moved(self) -> None:
        pg = _page()
        ps = self._env([_img(pg[0:300]), _img(pg[60:360])])
        with ps[0], ps[1], ps[2], ps[3], ps[4] as sc, ps[5], ps[6]:
            res = actions.verified_scroll(400)
        self.assertTrue(res["ok"] and res["verified"])
        self.assertEqual(res["method"], "wheel")
        sc.assert_called_once()
        self.assertIsNotNone(sc.call_args.args[1])  # wheel is sent at an explicit point, not wherever the cursor was

    def test_reports_failure_when_nothing_moves(self) -> None:
        pg = _page()
        same = _img(pg[0:300])
        ps = self._env([same, same, same])
        with ps[0], ps[1], ps[2], ps[3], ps[4], ps[5] as keys, ps[6]:
            res = actions.verified_scroll(400)
        self.assertFalse(res["ok"])
        self.assertFalse(res["verified"])
        self.assertIn("NOTHING moved", res["message"])
        keys.assert_called()  # keyboard fallback was attempted before giving up

    def test_keyboard_fallback_recovers_wheel_failure(self) -> None:
        pg = _page()
        same = _img(pg[0:300])
        ps = self._env([same, same, _img(pg[60:360])])
        with ps[0], ps[1], ps[2], ps[3], ps[4], ps[5], ps[6]:
            res = actions.verified_scroll(400)
        self.assertTrue(res["ok"])
        self.assertEqual(res["method"], "keyboard")


class TestLiveToolHonesty(unittest.TestCase):
    def _orch(self):
        orch = MagicMock()
        orch.settings.mode = "drive"
        orch.safety_gate.check_step.return_value = MagicMock(decision="allow", reason="ok")
        return orch

    def test_scroll_result_carries_verified_flag(self) -> None:
        fake = {"ok": False, "verified": False, "message": "Scrolled down but NOTHING moved"}
        with patch("ai.gemini_live.actions.verified_scroll", return_value=fake):
            res = execute_tool_call("scroll", {"dy": 400}, self._orch())
        self.assertFalse(res["ok"])
        self.assertFalse(res["verified"])
        self.assertIn("NOTHING moved", res["result"])

    def test_scroll_passes_x_y_through(self) -> None:
        with patch("ai.gemini_live.actions.verified_scroll", return_value={"ok": True, "verified": True, "message": "m"}) as m:
            execute_tool_call("scroll", {"dy": -300, "x": 500, "y": 600}, self._orch())
        m.assert_called_once_with(-300, nx=500.0, ny=600.0, direction=None)

    def test_click_element_uses_verified_click_by_name(self) -> None:
        with patch("ai.gemini_live.actions.verified_click", return_value={"ok": True, "verified": True, "message": "ok"}) as m:
            execute_tool_call("click_element", {"name": "System"}, self._orch())
        m.assert_called_once_with(target="System", clicks=1)

    def test_repeated_scrolls_are_not_swallowed_but_repeated_opens_are(self) -> None:
        s = UserSettings(api_key="k", confirmations=True)
        session = GeminiLiveSession(settings=s, api_key="k", enable_audio_io=False, on_status=lambda m: None)
        session.orchestrator = MagicMock()
        calls_run: list[str] = []

        def _fake_exec(name, args, *a, **k):
            calls_run.append(name)
            return {"ok": True, "result": "x"}

        class WS:
            sent: list[str] = []

            async def send(self, t: str) -> None:
                self.sent.append(t)

        ws = WS()
        msg = json.dumps({"toolCall": {"functionCalls": [
            {"id": "1", "name": "scroll", "args": {"dy": 400}},
            {"id": "2", "name": "scroll", "args": {"dy": 400}},
            {"id": "3", "name": "open_app", "args": {"target": "notepad"}},
            {"id": "4", "name": "open_app", "args": {"target": "notepad"}},
        ]}})
        with patch("ai.gemini_live.execute_tool_call", side_effect=_fake_exec):
            asyncio.run(session.handle_server_message(msg, ws, None))
        self.assertEqual(calls_run, ["scroll", "scroll", "open_app"])
        reply = json.loads(ws.sent[-1])["toolResponse"]["functionResponses"]
        self.assertTrue(reply[3]["response"]["skipped"])

    def test_system_instruction_is_honest_about_vision(self) -> None:
        self.assertIn("screenshot", build_system_instruction(True))
        self.assertIn("OFF", build_system_instruction(False))
        self.assertNotIn("NEVER say you cannot see the screen", build_system_instruction(False))

    def test_tool_declarations_are_well_formed(self) -> None:
        names = [d["name"] for d in DESKTOP_TOOL_DECLARATIONS]
        self.assertEqual(len(names), len(set(names)))
        for n in ("observe", "scroll", "click", "click_element", "open_app", "wait"):
            self.assertIn(n, names)
        open_decl = next(d for d in DESKTOP_TOOL_DECLARATIONS if d["name"] == "open_app")
        self.assertNotIn("chrome, paint, code", open_decl["description"])
        self.assertIn("EXACTLY", open_decl["description"])
        scroll_decl = next(d for d in DESKTOP_TOOL_DECLARATIONS if d["name"] == "scroll")
        self.assertIn("x", scroll_decl["parameters"]["properties"])


if __name__ == "__main__":
    unittest.main()
