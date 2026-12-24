"""Unit tests for pure-Python GhostHands parity modules."""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock

from ai.gemini_live import build_client_content_turn, build_setup_message
from ai.local_commands import LocalCommands
from base.activity import ActivityEntry, ActivityLog, StepRecord
from base.answer import spoken_answer
from base.cost_guard import assess_cost, classify_name, needs_hand
from base.live_recovery import mark_ready, recover_idle
from base.mcp_server import handle_mcp_request
from base.openrouter_live import (
    build_router_setup,
    build_router_ws_url,
    parse_router_event,
)
from base.providers_catalog import (
    DEFAULT_MODELS,
    LIVE_MODELS,
    PROVIDER_NAMES,
    REVIEW_MODES,
    get_reply_voice,
    valid_model,
)
from base.websites import parse_website, web_command
from settings_store import UserSettings


class TestGhostHandsParity(unittest.TestCase):
    def test_activity_log_caps_at_50_and_formats_summary(self) -> None:
        log = ActivityLog()
        for i in range(60):
            log.record(
                ActivityEntry(
                    status=f"Run {i}",
                    provider="gemini",
                    elapsed_ms=1200,
                    first_dispatch_ms=260,
                    steps=[StepRecord(action="open_app", state="Verified", ms=120)],
                    tokens=450,
                    usd=0.000123,
                )
            )
        entries = log.entries()
        self.assertEqual(len(entries), 50)
        self.assertEqual(entries[0].status, "Run 59")
        summary = entries[0].format_summary()
        self.assertIn("1.2 s", summary)
        self.assertIn("1 verified", summary)
        self.assertIn("$0.000123", summary)
        log.clear()
        self.assertEqual(len(log.entries()), 0)

    def test_cost_guard_multilingual_and_terminal_shortcuts(self) -> None:
        self.assertEqual(classify_name("Pay now"), "pay")
        self.assertEqual(classify_name("Supprimer"), "delete")
        self.assertEqual(classify_name("删除"), "delete")
        self.assertIsNone(classify_name("Order history"))
        self.assertIsNone(classify_name("Move up"))

        self.assertEqual(assess_cost({"action": "click"}, item={"name": "Buy"}), "pay")
        self.assertEqual(assess_cost({"action": "click"}), "unknown")
        self.assertEqual(assess_cost({"action": "press", "text": "enter"}, app={"id": "cmd.exe"}), "run")
        self.assertEqual(assess_cost({"action": "press", "text": "ctrl+v"}, app={"id": "powershell.exe"}), "run")
        self.assertTrue(needs_hand({"action": "click"}, "pay", {"name": "Pay"}))
        self.assertFalse(needs_hand({"action": "press", "text": "tab"}, None, None))

    def test_spoken_answer_strict_allow_and_easy_refusal(self) -> None:
        self.assertTrue(spoken_answer("Allow"))
        self.assertTrue(spoken_answer("allow once!"))
        self.assertIsNone(spoken_answer("maybe allow it later"))
        self.assertFalse(spoken_answer("no"))
        self.assertFalse(spoken_answer("Stop"))
        self.assertFalse(spoken_answer("annuler"))

    def test_websites_validator_blocks_unsafe_origins(self) -> None:
        self.assertEqual(parse_website("https://example.com")["url"], "https://example.com/")
        self.assertIsNone(parse_website("http://example.com/path"))
        self.assertIsNone(parse_website("https://evil.exe"))
        self.assertIsNone(parse_website("https://router.local"))
        self.assertIsNone(parse_website("https://xn--80ak6aa92e.com"))
        self.assertEqual(web_command("visit https://github.com")["url"], "https://github.com/")

    def test_providers_catalog_and_voices(self) -> None:
        for pid in ("gemini", "api", "routerlive", "openrouter", "vercel", "deepseek", "ollama", "chatgpt", "custom"):
            self.assertIn(pid, PROVIDER_NAMES)
            self.assertIn(pid, DEFAULT_MODELS)
        self.assertIn("gemini-4-live", LIVE_MODELS["gemini"])
        self.assertEqual(get_reply_voice("gemini", "Kore"), "Kore")
        self.assertEqual(get_reply_voice("gemini", "NotAVoice"), "")
        self.assertTrue(valid_model("gemini", "gemini-4-live"))
        self.assertFalse(valid_model("minicpm", "other-model"))
        self.assertIn("automatic", REVIEW_MODES)

    def test_live_recovery_policy(self) -> None:
        reopened = []
        statuses = []
        state = {
            "streaming": True,
            "ready": True,
            "closed": False,
            "turn": False,
            "pending": False,
            "executing_turn": None,
            "speaking": False,
            "on_status": statuses.append,
        }
        self.assertTrue(recover_idle(state, 1006, lambda: reopened.append(1)))
        self.assertEqual(len(reopened), 1)
        self.assertIn("Reconnecting…", statuses)
        # Rate-limited to once per 60s
        self.assertFalse(recover_idle(state, 1006, lambda: reopened.append(1)))
        mark_ready(state)
        self.assertIn("Reconnected · New conversation", statuses)

    def test_gemini_wire_resumption_and_openrouter_live(self) -> None:
        msg = build_setup_message(model="gemini-4-live", resumption_handle="h-123")
        setup = msg["setup"]
        self.assertEqual(setup["sessionResumption"], {"handle": "h-123"})
        self.assertIn("contextWindowCompression", setup)
        self.assertEqual(setup["realtimeInputConfig"]["automaticActivityDetection"]["silenceDurationMs"], 650)

        turn = build_client_content_turn("what is this?", b"\xff\xd8")
        self.assertEqual(turn["clientContent"]["turns"][0]["parts"][1]["text"], "what is this?")

        url = build_router_ws_url("google/gemini-3.8-live")
        self.assertIn("openrouter.ai/api/alpha/realtime", url)
        rs = build_router_setup()
        self.assertEqual(rs["session"]["audio"]["input"]["format"]["rate"], 24000)
        parsed = parse_router_event({
            "type": "response.done",
            "response": {
                "status": "completed",
                "output": [{"type": "function_call", "call_id": "c1", "name": "open_app", "status": "completed", "arguments": '{"target":"camera"}'}],
            },
        })
        self.assertEqual(parsed["calls"][0]["name"], "open_app")

    def test_mcp_server_initialize_list_and_call(self) -> None:
        s = UserSettings(api_key="test")
        orch = MagicMock()
        orch.settings = s
        orch.safety_gate = MagicMock()
        orch.safety_gate.check_step.return_value = MagicMock(decision="allow", reason="ok")
        orch._execute_step.return_value = "Opened camera"

        init_r = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, orch)
        self.assertEqual(init_r["result"]["serverInfo"]["name"], "ghosthands")

        list_r = handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, orch)
        names = [t["name"] for t in list_r["result"]["tools"]]
        self.assertIn("open_app", names)
        self.assertIn("overlay_text", names)

        from unittest.mock import patch

        fake = {"ok": True, "verified": True, "message": "Opened camera", "launched": "camera"}
        with patch("ai.gemini_live.actions.verified_open_app", return_value=fake):
            call_r = handle_mcp_request(
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "open_app", "arguments": {"target": "camera"}}},
                orch,
            )
        body = json.loads(call_r["result"]["content"][0]["text"])
        self.assertTrue(body["ok"])
        self.assertEqual(body["result"], "Opened camera")

    def test_local_commands_ghosthands_parity(self) -> None:
        lc = LocalCommands()
        self.assertEqual(lc.match("hey ghosthands open camera")["target"], "camera")
        self.assertEqual(lc.match("visit https://github.com")["url"], "https://github.com/")
        self.assertEqual(lc.match("record 5 seconds"), {"action": "record", "seconds": 5})


    def test_live_only_model_never_hits_rest(self) -> None:
        from ai.orchestrator import AgentOrchestrator
        from base.providers_catalog import is_live_only_model

        self.assertTrue(is_live_only_model("gemini-4-live"))
        self.assertTrue(is_live_only_model("models/gemini-live-1"))
        self.assertTrue(is_live_only_model("gpt-realtime-2.1"))
        self.assertFalse(is_live_only_model("gemini-2.5-flash"))
        self.assertFalse(is_live_only_model("gpt-4o-mini"))

        orch = AgentOrchestrator(UserSettings(provider="gemini", model="gemini-4-live", api_key="k"))
        res = orch.run_task("summarize this screen for me", use_vision=False)
        self.assertEqual(res["mode"], "live_only")
        self.assertIn("Live", res["reply"])


if __name__ == "__main__":
    unittest.main()
