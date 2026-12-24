"""Unit tests for ai.gemini_live (BidiGenerateContent WebSocket client)."""

from __future__ import annotations

import asyncio
import base64
import json
import unittest
from unittest.mock import MagicMock

from ai.gemini_live import (
    DESKTOP_TOOL_DECLARATIONS,
    GeminiLiveSession,
    build_audio_chunk_message,
    build_setup_message,
    build_text_message,
    build_tool_response_message,
    build_video_frame_message,
    build_ws_url,
    execute_tool_call,
    normalize_model_name,
    resolve_api_key,
)
from settings_store import UserSettings


class _FakeWS:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, data: str) -> None:
        self.sent.append(json.loads(data))


class TestGeminiLiveHelpers(unittest.TestCase):
    def test_build_ws_url_and_missing_key(self) -> None:
        url = build_ws_url("AIzaTest123")
        self.assertIn("v1beta", url)
        self.assertIn("BidiGenerateContent?key=AIzaTest123", url)
        with self.assertRaises(ValueError):
            build_ws_url("   ")

    def test_normalize_model_name(self) -> None:
        self.assertEqual(normalize_model_name("gemini-live-1"), "models/gemini-live-1")
        self.assertEqual(normalize_model_name("models/gemini-4-live"), "models/gemini-4-live")
        self.assertEqual(normalize_model_name(""), "models/gemini-live-1")

    def test_build_setup_message_audio_and_text(self) -> None:
        audio_msg = build_setup_message(model="gemini-live-1", voice="Kore")
        setup = audio_msg["setup"]
        self.assertEqual(setup["model"], "models/gemini-live-1")
        self.assertEqual(setup["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(
            setup["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
            "Kore",
        )
        self.assertIn("inputAudioTranscription", setup)
        self.assertIn("outputAudioTranscription", setup)
        self.assertEqual(len(setup["tools"][0]["functionDeclarations"]), len(DESKTOP_TOOL_DECLARATIONS))

        text_msg = build_setup_message(model="gemini-4-live", response_modalities=["TEXT"])
        self.assertEqual(text_msg["setup"]["generationConfig"]["responseModalities"], ["TEXT"])
        self.assertNotIn("speechConfig", text_msg["setup"]["generationConfig"])

    def test_realtime_and_tool_response_builders(self) -> None:
        pcm = b"\x00\x01\x02\x03"
        a_msg = build_audio_chunk_message(pcm, sample_rate=16000)
        self.assertEqual(a_msg["realtimeInput"]["audio"]["mimeType"], "audio/pcm;rate=16000")
        self.assertEqual(base64.b64decode(a_msg["realtimeInput"]["audio"]["data"]), pcm)

        jpg = b"\xff\xd8\xff\xe0"
        v_msg = build_video_frame_message(jpg, "image/jpeg")
        self.assertEqual(v_msg["realtimeInput"]["video"]["mimeType"], "image/jpeg")
        self.assertEqual(base64.b64decode(v_msg["realtimeInput"]["video"]["data"]), jpg)

        t_msg = build_text_message("open camera")
        self.assertEqual(t_msg["realtimeInput"]["text"], "open camera")

        tr_msg = build_tool_response_message([{"name": "open_app", "id": "c1", "response": {"ok": True}}])
        self.assertEqual(tr_msg["toolResponse"]["functionResponses"][0]["id"], "c1")

    def test_resolve_api_key_priority(self) -> None:
        s = UserSettings(api_key="settings-key")
        self.assertEqual(resolve_api_key(s, explicit_key="cli-key"), "cli-key")


class TestGeminiLiveExecution(unittest.TestCase):
    def test_execute_tool_call_routes_to_orchestrator(self) -> None:
        orch = MagicMock()
        orch._execute_step.return_value = "Opened camera"
        gate = MagicMock()
        gate.check_step.return_value = MagicMock(decision="allow", reason="ok")
        orch.safety_gate = gate

        orch._execute_step.return_value = "Displayed text overlay"
        res = execute_tool_call("overlay_text", {"text": "hi"}, orch)
        self.assertEqual(res, {"ok": True, "result": "Displayed text overlay"})
        orch._execute_step.assert_called_once_with({"action": "overlay_text", "text": "hi"})

    def test_open_app_goes_through_verified_launcher(self) -> None:
        from unittest.mock import patch

        orch = MagicMock()
        orch.settings.mode = "drive"
        gate = MagicMock()
        gate.check_step.return_value = MagicMock(decision="allow", reason="ok")
        orch.safety_gate = gate
        fake = {"ok": True, "verified": True, "message": "Opened camera - window 'Camera' is on screen.", "launched": "camera"}
        with patch("ai.gemini_live.actions.verified_open_app", return_value=fake) as m:
            res = execute_tool_call("open_app", {"target": "camera"}, orch)
        m.assert_called_once_with("camera")
        self.assertTrue(res["ok"])
        self.assertTrue(res["verified"])
        self.assertIn("window 'Camera'", res["result"])

    def test_execute_tool_call_respects_safety_gate_deny(self) -> None:
        orch = MagicMock()
        gate = MagicMock()
        gate.check_step.return_value = MagicMock(decision="deny", reason="dangerous command")
        orch.safety_gate = gate

        res = execute_tool_call("run_shell", {"command": "rm -rf /"}, orch)
        self.assertFalse(res["ok"])
        self.assertIn("Safety Gate denied", res["error"])
        orch._execute_step.assert_not_called()

    def test_handle_server_message_tool_call_and_audio(self) -> None:
        statuses: list[str] = []
        transcripts: list[tuple[str, str]] = []
        s = UserSettings(api_key="test-key", confirmations=True)
        session = GeminiLiveSession(
            settings=s,
            api_key="test-key",
            enable_audio_io=False,
            on_status=statuses.append,
            on_transcript=lambda r, t: transcripts.append((r, t)),
        )
        session.orchestrator = MagicMock()
        session.orchestrator.safety_gate = MagicMock()
        session.orchestrator.safety_gate.check_step.return_value = MagicMock(decision="allow", reason="ok")
        session.orchestrator._execute_step.return_value = "Displayed text overlay"

        ws = _FakeWS()
        q: asyncio.Queue[bytes] = asyncio.Queue()

        async def _run() -> None:
            await session.handle_server_message(json.dumps({"setupComplete": {}}), ws, q)
            await session.handle_server_message(
                json.dumps({
                    "toolCall": {
                        "functionCalls": [
                            {"id": "call-1", "name": "overlay_text", "args": {"text": "Abdullah", "x": 500, "y": 150}}
                        ]
                    }
                }),
                ws,
                q,
            )
            pcm_b64 = base64.b64encode(b"\x10\x20\x30\x40").decode("ascii")
            await session.handle_server_message(
                json.dumps({
                    "serverContent": {
                        "inputTranscription": {"text": "put my name on my head"},
                        "outputTranscription": {"text": "Done."},
                        "modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": pcm_b64}}]},
                    }
                }),
                ws,
                q,
            )
            self.assertEqual(q.get_nowait(), b"\x10\x20\x30\x40")

        asyncio.run(_run())
        self.assertTrue(any("Connected" in m for m in statuses))
        self.assertEqual(len(ws.sent), 1)
        fr = ws.sent[0]["toolResponse"]["functionResponses"][0]
        self.assertEqual(fr["id"], "call-1")
        self.assertEqual(fr["name"], "overlay_text")
        self.assertEqual(fr["response"], {"ok": True, "result": "Displayed text overlay"})
        self.assertIn(("You", "put my name on my head"), transcripts)
        self.assertIn(("Gemini", "Done."), transcripts)


if __name__ == "__main__":
    unittest.main()
