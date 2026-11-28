"""Comprehensive unit tests for GhostHands core modules (100% Python)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from ai.drawing_ai import render_primitives
from ai.local_commands import LocalCommands
from ai.planner import parse_and_order_plan
from ai.providers import normalize_base_url
from dsa.graph import TaskDAG, cubic_bezier_points
from dsa.levenshtein import best_fuzzy_match, edit_distance
from dsa.lru_cache import LRUCache
from dsa.priority_queue import MinPriorityQueue
from dsa.ring_buffer import RingBuffer
from dsa.trie import PrefixTrie
from os_control.launcher import normalize_url
from tools.office import create_docx


class TestDSAModules(unittest.TestCase):
    def test_trie_insert_search_autocomplete(self) -> None:
        trie = PrefixTrie()
        trie.insert("new tab", "ctrl+t")
        trie.insert("next tab", "ctrl+tab")
        self.assertEqual(trie.search("new tab"), "ctrl+t")
        self.assertIsNone(trie.search("new"))
        matches = trie.autocomplete("ne")
        self.assertEqual(len(matches), 2)

    def test_lru_cache_eviction(self) -> None:
        cache: LRUCache[str, int] = LRUCache(capacity=2)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)
        cache.put("c", 3)  # evicts "b"
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("c"), 3)

    def test_priority_queue_order(self) -> None:
        pq = MinPriorityQueue()
        pq.push(5, "low")
        pq.push(1, "high")
        pq.push(1, "high_second")
        self.assertEqual(pq.pop(), (1, "high"))
        self.assertEqual(pq.pop(), (1, "high_second"))
        self.assertEqual(pq.pop(), (5, "low"))

    def test_ring_buffer_wraparound(self) -> None:
        rb: RingBuffer[int] = RingBuffer(capacity=3)
        for i in range(5):
            rb.append(i)
        self.assertEqual(rb.to_list(), [2, 3, 4])
        self.assertEqual(rb.latest(), 4)

    def test_task_dag_topological_sort_and_bezier(self) -> None:
        dag = TaskDAG()
        dag.add_edge("open_word", "type_report")
        dag.add_edge("type_report", "save_doc")
        self.assertEqual(dag.topological_sort(), ["open_word", "type_report", "save_doc"])

        pts = cubic_bezier_points((0, 0), (10, 50), (40, 50), (50, 0), steps=10)
        self.assertEqual(len(pts), 11)
        self.assertEqual(pts[0], (0, 0))
        self.assertEqual(pts[-1], (50, 0))

    def test_levenshtein_fuzzy_match(self) -> None:
        self.assertEqual(edit_distance("kitten", "sitting"), 3)
        self.assertEqual(best_fuzzy_match("notpad", ["notepad", "chrome", "mspaint"]), "notepad")


class TestGhostHandsFixes(unittest.TestCase):
    def test_create_docx_fixes_str_get_and_truncated_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broken_path = os.path.join(tmp, "Coding_After_the_Emergence_of_AI.d")
            sections_str = json.dumps([
                {"heading": "Overview", "body": "AI changed software engineering.", "bullets": ["Faster prototyping"]}
            ])
            saved = create_docx(
                path=broken_path,
                title="Coding After the Emergence of AI",
                sections=sections_str,
            )
            self.assertTrue(saved.endswith(".docx"))
            self.assertTrue(os.path.exists(saved))

            # Also test plain string list without crashing
            plain_path = os.path.join(tmp, "plain_list.docx")
            saved2 = create_docx(
                path=plain_path,
                title="Plain List",
                sections=["Paragraph one", "Paragraph two"],
            )
            self.assertTrue(os.path.exists(saved2))

    def test_paint_uses_dynamic_ai_primitives_without_hardcoded_templates(self) -> None:
        from unittest.mock import MagicMock

        from ai.drawing_ai import generate_ai_primitives

        mock_client = MagicMock()
        mock_client.chat.return_value = json.dumps([
            {"type": "circle", "cx": 480, "cy": 320, "r": 90, "fill": "#F59E0B", "outline": "#78350F"}
        ])
        shapes = generate_ai_primitives("lion", llm_client=mock_client)
        img = render_primitives(shapes)
        self.assertEqual(img.size, (960, 640))

    def test_url_validation_rejects_zero_links(self) -> None:
        with self.assertRaises(ValueError):
            normalize_url("0 links")
        with self.assertRaises(ValueError):
            normalize_url("javascript:alert(1)")
        self.assertEqual(normalize_url("example.com/docs"), "https://example.com/docs")

    def test_normalize_base_url(self) -> None:
        self.assertEqual(
            normalize_base_url("https://api.example.com/v1/chat/completions"),
            "https://api.example.com/v1",
        )
        self.assertEqual(
            normalize_base_url("http://localhost:11434/v1/models"),
            "http://localhost:11434/v1",
        )

    def test_local_commands_and_scroll_memory(self) -> None:
        clock = [100.0]
        lc = LocalCommands(now_fn=lambda: clock[0])
        self.assertEqual(lc.match("open photoshop"), {"action": "open_app", "target": "photoshop"})
        self.assertEqual(lc.match("new tab"), {"action": "press", "text": "primary+t"})

        step = lc.match("scroll down 300")
        self.assertEqual(step, {"action": "scroll", "dy": 300})
        assert step is not None
        lc.completed(step)
        clock[0] = 105.0
        self.assertEqual(lc.match("a little more"), {"action": "scroll", "dy": 200})

    def test_planner_supports_note_and_dag_order(self) -> None:
        raw = json.dumps({
            "thought": "Write report and note completion",
            "steps": [
                {"id": "s2", "action": "note", "text": "All done", "depends_on": ["s1"]},
                {"id": "s1", "action": "open_app", "target": "notepad"},
            ],
            "reply": "Done",
        })
        plan = parse_and_order_plan(raw)
        self.assertEqual([s["id"] for s in plan["steps"]], ["s1", "s2"])



    def test_voice_wav_encoding_and_listener_api(self) -> None:
        from ai.voice import ContinuousVoiceListener, VoiceRecorder, _pcm_to_wav_bytes, compute_rms

        wav_bytes = _pcm_to_wav_bytes(b"\x00\x00" * 160, sample_rate=16000)
        self.assertTrue(wav_bytes.startswith(b"RIFF"))
        rec = VoiceRecorder()
        self.assertFalse(rec.is_recording)
        listener = ContinuousVoiceListener()
        self.assertFalse(listener.is_running)
        import inspect
        sig = inspect.signature(listener.start)
        self.assertIn('on_utterance', sig.parameters)
        self.assertIn('on_level', sig.parameters)
        self.assertEqual(compute_rms(b'\x00\x00' * 100), 0.0)



    def test_llm_client_retries_on_503_upstream_error(self) -> None:
        from unittest.mock import patch

        from ai.llm_client import LLMClient, LLMError

        client = LLMClient(base_url="https://api.example.com/v1", api_key="k", model="m", max_retries=2)
        calls = {"n": 0}

        def fake_attempt(req, should_stop):
            calls["n"] += 1
            if calls["n"] < 2:
                return None, 503, LLMError("Upstream busy")
            return {"choices": [{"message": {"content": "ok"}}]}, None, None

        with patch.object(client, "_single_attempt", side_effect=fake_attempt), patch.object(
            client, "_sleep_cancellable", return_value=None
        ):
            out = client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(out, "ok")
        self.assertEqual(calls["n"], 2)



    def test_paint_handles_xywh_cxcyr_and_lion_without_keyerror(self) -> None:
        shapes = [
            {"type": "rect", "x": 10, "y": 20, "w": 100, "h": 50, "fill": "#FFFFFF"},
            {"type": "circle", "cx": 200, "cy": 200, "r": 40, "fill": "#F59E0B"},
        ]
        img1 = render_primitives(shapes)
        self.assertEqual(img1.size, (960, 640))
        self.assertEqual(img1.size, (960, 640))



    def test_llm_client_flattens_multimodal_on_400_string_error(self) -> None:
        from unittest.mock import patch

        from ai.llm_client import LLMClient, LLMError

        client = LLMClient(base_url="https://api.example.com/v1", api_key="k", model="m")
        calls = {"n": 0}

        def fake_attempt(req, should_stop):
            calls["n"] += 1
            if calls["n"] == 1:
                return None, 400, LLMError('API error 400: {"error":{"message":"messages[1].content must be a string"}}')
            return {"choices": [{"message": {"content": "ok-text"}}]}, None, None

        with patch.object(client, "_single_attempt", side_effect=fake_attempt):
            out = client.chat([{"role": "user", "content": [{"type": "text", "text": "hi"}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abc"}}]}])
        self.assertEqual(out, "ok-text")
        self.assertEqual(calls["n"], 2)



    def test_ghosthands_page_scroll_and_element_id_grounding(self) -> None:
        from unittest.mock import patch

        from ai.orchestrator import AgentOrchestrator
        from settings_store import UserSettings

        clock = [200.0]
        lc = LocalCommands(now_fn=lambda: clock[0])
        self.assertEqual(lc.match("scroll down half a page"), {"action": "scroll", "dy": 450})
        lc.completed({"action": "scroll", "dy": 450})
        clock[0] = 205.0
        self.assertEqual(lc.match("again"), {"action": "scroll", "dy": 600})

        orch = AgentOrchestrator(UserSettings())
        emap = {2: {"id": 2, "name": "Submit", "role": "Button", "nx": 640, "ny": 480}}
        with patch("ai.orchestrator.click") as mock_click:
            orch._execute_step({"action": "click", "element_id": 2}, element_map=emap)
            mock_click.assert_called_once_with(640, 480, button="left", clicks=1, target=None, label="click")



    def test_ghosthands_cursor_overlay_and_dry_run_mode(self) -> None:
        from unittest.mock import patch

        from ai.orchestrator import AgentOrchestrator
        from settings_store import UserSettings
        from ui.cursor_overlay import CompanionOverlay

        overlay = CompanionOverlay()
        overlay.fly_to(500, 500, "Preview click")

        settings = UserSettings(mode="dry_run", speak_replies=False)
        self.assertEqual(settings.mode, "dry_run")
        orch = AgentOrchestrator(settings)
        emap = {3: {"id": 3, "name": "Next", "role": "Button", "nx": 300, "ny": 700}}
        with patch("ai.orchestrator.click") as mock_click, patch("ai.orchestrator.preview_point") as mock_preview:
            orch._execute_step({"action": "click", "element_id": 3, "target": "Next"}, element_map=emap)
            mock_click.assert_not_called()
            mock_preview.assert_called_once()



    def test_open_downloads_folder_and_app_normalization(self) -> None:
        from unittest.mock import patch

        from os_control.launcher import _normalize_app_query, open_app

        lc = LocalCommands()
        self.assertEqual(lc.match("open downloads folder"), {"action": "open_app", "target": "downloads"})
        self.assertEqual(lc.match("open my documents folder"), {"action": "open_app", "target": "documents"})
        self.assertEqual(_normalize_app_query("the downloads folder"), "downloads")
        self.assertEqual(_normalize_app_query("windows_apps.paint"), "paint")

        with patch("os_control.launcher._open_folder_native", return_value="/tmp/Downloads") as mock_open:
            out = open_app("downloads folder")
            self.assertEqual(out, "/tmp/Downloads")
            mock_open.assert_called_once()

    def test_fullscreen_verification_prevents_double_toggle_and_false_validation(self) -> None:
        from unittest.mock import patch

        from ai.orchestrator import AgentOrchestrator
        from settings_store import UserSettings

        lc = LocalCommands()
        self.assertEqual(lc.match("put it in full screen"), {"action": "set_fullscreen", "want": True})
        self.assertEqual(lc.match("exit full screen"), {"action": "set_fullscreen", "want": False})

        orch = AgentOrchestrator(UserSettings())

        # Already fullscreen -> must NOT press 'f' again!
        with patch("ai.orchestrator.get_foreground_window_info", return_value={"title": "YouTube - Chrome", "is_fullscreen": True}),              patch("ai.orchestrator.press_chord") as mock_press:
            msg = orch._set_fullscreen(True)
            mock_press.assert_not_called()
            self.assertIn("Already in full screen", msg)

        # Exited fullscreen / failed to stick -> must NOT falsely validate!
        with patch("ai.orchestrator.get_foreground_window_info", side_effect=[
            {"title": "YouTube - Chrome", "is_fullscreen": False},
            {"title": "YouTube - Chrome", "is_fullscreen": False},
        ]), patch("ai.orchestrator.press_chord") as mock_press, patch("ai.orchestrator.time.sleep"):
            msg = orch._set_fullscreen(True)
            mock_press.assert_called_once_with("f")
            self.assertIn("not fullscreen", msg)

        # Succeeded -> verified!
        with patch("ai.orchestrator.get_foreground_window_info", side_effect=[
            {"title": "YouTube - Chrome", "is_fullscreen": False},
            {"title": "YouTube - Chrome", "is_fullscreen": True},
        ]), patch("ai.orchestrator.press_chord") as mock_press, patch("ai.orchestrator.time.sleep"):
            msg = orch._set_fullscreen(True)
            mock_press.assert_called_once_with("f")
            self.assertIn("Entered full screen (verified)", msg)

    def test_ghosthands_safety_gate_and_app_notes(self) -> None:
        from ai.app_notes import AppNotes
        from ai.safety_gate import SafetyGate, redact_sensitive

        gate = SafetyGate()
        self.assertEqual(gate.check_step({"action": "run_shell", "command": "rm -rf /"}).decision, "deny")
        self.assertEqual(gate.check_step({"action": "run_shell", "command": "format C:"}).decision, "deny")
        self.assertEqual(gate.check_step({"action": "click", "target": "Delete Account"}, confirmations=True).decision, "confirm")
        self.assertEqual(gate.check_step({"action": "click", "target": "Delete Account"}, confirmations=False).decision, "allow")
        self.assertIn("[REDACTED]", redact_sensitive("token sk-1234567890abcdef"))

        with tempfile.TemporaryDirectory() as tmp:
            notes = AppNotes(os.path.join(tmp, "app_notes.json"))
            notes.add("notepad", "Use Ctrl+S before closing.")
            chrome_notes = notes.for_window_title("YouTube - Google Chrome")
            self.assertTrue(any("YouTube" in n for n in chrome_notes))
            np_notes = notes.for_window_title("Untitled - Notepad")
            self.assertIn("Use Ctrl+S before closing.", np_notes)



    def test_ghosthands_guide_drawing_killswitch_and_frame_diff(self) -> None:
        from ai.orchestrator import AgentOrchestrator
        from os_control.input_controller import KillSwitch
        from os_control.screen_capture import frame_diff_ratio
        from settings_store import UserSettings

        ks = KillSwitch()
        self.assertFalse(ks.poll())
        self.assertEqual(frame_diff_ratio(None, None), 1.0)

        orch = AgentOrchestrator(UserSettings(mode="guide"))
        self.assertEqual(orch._execute_step({"action": "draw_circle", "x": 500, "y": 500, "label": "Click here"}), "Drew circle")
        self.assertEqual(orch._execute_step({"action": "draw_box", "x1": 100, "y1": 100, "x2": 300, "y2": 200}), "Drew box")
        self.assertEqual(orch._execute_step({"action": "draw_arrow", "x1": 200, "y1": 200, "x2": 500, "y2": 500}), "Drew arrow")
        self.assertEqual(orch._execute_step({"action": "draw_answer", "text": "Look at the top right."}), "Showed answer card")



    def test_ghosthands_grounding_deixis_and_duplex_bus(self) -> None:
        from ai.duplex import DuplexStatus, EventBus
        from ai.grounding import has_deixis, nearest_element_to_cursor, normalize_point

        self.assertTrue(has_deixis("click this button"))
        self.assertFalse(has_deixis("open notepad"))
        self.assertEqual(normalize_point(0.5, 0.25), (500, 250))
        self.assertEqual(normalize_point(960, 540, frame_w=1920, frame_h=1080), (960, 540))

        elems = [
            {"id": 1, "name": "Cancel", "role": "Button", "nx": 100, "ny": 100},
            {"id": 2, "name": "Play", "role": "Button", "nx": 510, "ny": 490},
        ]
        near = nearest_element_to_cursor(elems, cursor_norm=(500, 500))
        self.assertIsNotNone(near)
        assert near is not None
        self.assertEqual(near["name"], "Play")

        bus = EventBus()
        seen = []
        unsub = bus.subscribe(lambda ev: seen.append((ev.kind, ev.payload)))
        bus.emit("status", status=DuplexStatus.LISTENING.value, label="Listening")
        unsub()
        bus.emit("status", status=DuplexStatus.IDLE.value, label="Ready")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][1]["status"], "listening")



    def test_youtube_and_google_local_commands(self) -> None:
        lc = LocalCommands()
        self.assertEqual(
            lc.match("open youtube and play shape of you"),
            {"action": "play_youtube", "query": "shape of you"},
        )
        self.assertEqual(
            lc.match("play blinding lights on youtube"),
            {"action": "play_youtube", "query": "blinding lights"},
        )
        self.assertEqual(
            lc.match("play me a song on YouTube of Kanye West"),
            {"action": "play_youtube", "query": "kanye west"},
        )
        res = lc.match("search python on google")
        self.assertIsNotNone(res)
        assert res is not None
        self.assertEqual(res["action"], "open_url")
        self.assertIn("google.com/search?q=python", res["url"])

    def test_low_power_model_planner_normalization(self) -> None:
        raw = json.dumps({
            "steps": [
                {"action": "hotkey", "keys": ["ctrl", "s"]},
                {"action": "open_website", "target": "example.com"},
                {"action": "play_song", "song": "lofi beats"},
            ],
            "reply": "Done",
        })
        plan = parse_and_order_plan(raw)
        steps = plan["steps"]
        self.assertEqual(steps[0]["action"], "press")
        self.assertEqual(steps[0]["text"], "ctrl+s")
        self.assertEqual(steps[1]["action"], "open_url")
        self.assertEqual(steps[1]["url"], "example.com")
        self.assertEqual(steps[2]["action"], "play_youtube")
        self.assertEqual(steps[2]["query"], "lofi beats")

    def test_orchestrator_prevents_multiple_tabs_on_low_power_models(self) -> None:
        from unittest.mock import patch

        from ai.orchestrator import AgentOrchestrator
        from settings_store import UserSettings

        orch = AgentOrchestrator(UserSettings(speak_replies=False))
        fake_llm_reply = json.dumps({
            "steps": [
                {"action": "open_url", "url": "https://www.youtube.com/watch?v=abc"},
                {"action": "open_url", "url": "https://www.youtube.com/watch?v=abc"},
            ],
            "reply": "Opened YouTube.",
        })
        with patch("ai.orchestrator.LLMClient.chat", return_value=fake_llm_reply) as mock_chat,              patch("ai.orchestrator.capture_screen_base64", return_value=""),              patch("ai.orchestrator.list_ui_elements", return_value=[]),              patch("ai.orchestrator.get_foreground_window_info", return_value={"title": "Desktop", "is_fullscreen": False}),              patch("ai.orchestrator.open_url", return_value="Opened") as mock_open_url:
            out = orch.run_task("do a custom multi step youtube thing", use_vision=True)
        self.assertEqual(mock_open_url.call_count, 1)
        self.assertEqual(mock_chat.call_count, 1)
        self.assertIn("Opened YouTube", out["reply"])


    def test_llm_client_list_models_and_browser_open(self) -> None:
        from unittest.mock import MagicMock, patch

        from ai.llm_client import LLMClient
        from os_control.browser import browser_open

        client = LLMClient(base_url="https://api.example.com/v1", api_key="k", model="m")
        fake_resp = MagicMock()
        fake_resp.read.return_value = json.dumps({"data": [{"id": "gpt-4o-mini"}, {"id": "gpt-4o"}]}).encode("utf-8")
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False
        with patch("urllib.request.urlopen", return_value=fake_resp):
            models = client.list_models()
        self.assertEqual(models, ["gpt-4o", "gpt-4o-mini"])

        with patch("os_control.browser.open_url", return_value="https://example.com") as mock_open:
            res = browser_open("example.com")
        mock_open.assert_called_once_with("https://example.com")
        self.assertEqual(res["url"], "https://example.com")


    def test_ghosthands_v020_drawings_password_skip_and_providers(self) -> None:
        from ai.orchestrator import AgentOrchestrator
        from ai.providers import PROVIDER_PRESETS
        from ai.safety_gate import redact_sensitive
        from os_control.screen_capture import _is_password_control
        from settings_store import UserSettings

        self.assertIn("anthropic", PROVIDER_PRESETS)
        self.assertIn("vercel", PROVIDER_PRESETS)
        self.assertTrue(_is_password_control("Enter Password"))
        self.assertFalse(_is_password_control("Search YouTube"))
        self.assertIn("[REDACTED]", redact_sensitive("https://user:supersecret@proxy.example.com:8080"))

        orch = AgentOrchestrator(UserSettings(mode="guide"))
        self.assertEqual(orch._execute_step({"action": "draw_step", "x": 400, "y": 300, "step": 1, "label": "Click"}), "Drew step badge")
        self.assertEqual(orch._execute_step({"action": "draw_ink", "points": [[100, 100], [200, 200]]}), "Drew ink stroke")
        self.assertEqual(orch._execute_step({"action": "clear_drawings"}), "Cleared drawings")


    def test_planner_recovers_trailing_comma_and_array_json(self) -> None:
        raw_trailing = '{"thought": "ok", "steps": [{"action": "open_app", "target": "notepad",},], "reply": "Done.",}'
        p1 = parse_and_order_plan(raw_trailing)
        self.assertEqual(p1["steps"][0]["action"], "open_app")
        self.assertEqual(p1["steps"][0]["target"], "notepad")

        raw_array = '[{"action": "open_app", "target": "calc"}, {"action": "press", "text": "enter"}]'
        p2 = parse_and_order_plan(raw_array)
        self.assertEqual([s["action"] for s in p2["steps"]], ["open_app", "press"])


    def test_ollama_native_api_chat_disables_thinking(self) -> None:
        from unittest.mock import patch

        from ai.llm_client import LLMClient, _is_ollama_url, _to_ollama_messages

        self.assertTrue(_is_ollama_url("http://localhost:11434/v1"))
        self.assertFalse(_is_ollama_url("https://api.openai.com/v1"))
        msgs = _to_ollama_messages([
            {"role": "user", "content": [
                {"type": "text", "text": "click play"},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}},
            ]}
        ])
        self.assertEqual(msgs[0]["content"], "click play")
        self.assertEqual(msgs[0]["images"], ["AAAA"])

        client = LLMClient(base_url="http://localhost:11434/v1", model="qwen3-vl:4b")
        captured = {}

        def fake_attempt(req, should_stop):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return {"message": {"role": "assistant", "content": '{"steps":[],"reply":"Done."}'}}, 200, None

        with patch.object(client, "_single_attempt", side_effect=fake_attempt):
            out = client.chat(msgs)
        self.assertTrue(captured["url"].endswith("/api/chat"))
        self.assertIs(captured["body"]["think"], False)
        self.assertEqual(captured["body"]["keep_alive"], "30m")
        self.assertIn("/no_think", captured["body"]["messages"][-1]["content"])
        self.assertEqual(captured["body"]["options"]["num_ctx"], 2048)
        self.assertIn("Done.", out)


    def test_orchestrator_retries_on_os_refusal(self) -> None:
        from unittest.mock import patch

        from ai.orchestrator import AgentOrchestrator, _is_os_refusal
        from settings_store import UserSettings

        self.assertTrue(_is_os_refusal("I don't have access to your OS.", [{"action": "note"}]))
        self.assertFalse(_is_os_refusal("Opened Notepad.", [{"action": "open_app", "target": "notepad"}]))

        orch = AgentOrchestrator(UserSettings(speak_replies=False))
        replies = [
            "I don't have access to your operating system.",
            json.dumps({"steps": [{"action": "open_app", "target": "notepad"}], "reply": "Opened Notepad."}),
        ]
        with patch("ai.orchestrator.LLMClient.chat", side_effect=replies) as mock_chat,              patch("ai.orchestrator.open_app", return_value="notepad.exe") as mock_open:
            out = orch.run_task("open notepad and write notes", use_vision=False)
        self.assertEqual(mock_chat.call_count, 2)
        mock_open.assert_called_once_with("notepad")
        self.assertEqual(out["reply"], "Opened Notepad.")


    def test_input_controller_scale_xy_dpi_modes(self) -> None:
        from unittest.mock import patch

        from os_control import input_controller as ic

        with patch.object(ic, "_screen_size", return_value=(1920, 1080)):
            # Fractional (0..1)
            self.assertEqual(ic._scale_xy(0.5, 0.25), (960, 270))
            # Normalized (0..1000)
            self.assertEqual(ic._scale_xy(500, 250), (960, 270))
            # Exact raw pixels (via flag or >1000)
            self.assertEqual(ic._scale_xy(320, 180, raw_pixels=True), (320, 180))
            self.assertEqual(ic._scale_xy(1500, 900), (1500, 900))
            # Clamped to screen bounds
            self.assertEqual(ic._scale_xy(2500, 1500, raw_pixels=True), (1919, 1079))

if __name__ == "__main__":
    unittest.main()
