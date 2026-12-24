"""Main AI Orchestrator with GhostHands live screen vision, SafetyGate, KillSwitch, Guide/Draw, and 6-Clock Telemetry."""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from typing import Any

from ai.app_notes import AppNotes
from ai.drawing_ai import draw_in_paint
from ai.duplex import DuplexStatus, EventBus
from ai.grounding import current_cursor_norm, has_deixis, nearest_element_to_cursor
from ai.hinglish import normalize_hinglish_command
from ai.llm_client import LLMClient
from ai.local_commands import LocalCommands
from ai.planner import build_messages, parse_and_order_plan
from ai.safety_gate import SafetyGate, redact_sensitive
from ai.voice import speak_reply
from config import CONFIG
from dsa.priority_queue import MinPriorityQueue
from dsa.ring_buffer import RingBuffer
from os_control.browser import browser_open
from os_control.input_controller import (
    KillSwitch,
    clear_drawings,
    click,
    draw_answer_overlay,
    draw_arrow_overlay,
    draw_box_overlay,
    draw_circle_overlay,
    draw_ink_overlay,
    draw_step_overlay,
    draw_text_overlay,
    move,
    press_chord,
    preview_point,
    type_text,
    wait,
)
from os_control.launcher import open_app, open_url
from os_control.screen_capture import capture_screen_base64, frame_diff_ratio, list_ui_elements
from os_control.window_manager import focus_window, get_foreground_window_info
from settings_store import UserSettings
from tools.filesystem import list_dir, read_file, search_files, write_file
from tools.office import create_docx, create_pptx, create_xlsx, write_csv
from tools.system import clipboard_get, clipboard_set, run_shell
from tools.web_media import play_youtube

_TERMINAL_ACTIONS = {"note", "done", "ask_user"}
_ONE_SHOT_ACTIONS = {"open_app", "open_url", "browser_open", "play_youtube", "set_fullscreen", "create_docx", "create_xlsx", "create_pptx", "write_csv", "paint_draw"}
_GUIDE_VERBS = {"point", "draw_circle", "draw_box", "draw_arrow", "draw_answer", "draw_step", "draw_ink", "clear_drawings", "note", "done", "ask_user", "wait"}
_VIDEO_TITLE_HINTS = ("youtube", "vlc", "netflix", "prime video", "twitch", "media player")


_SCREEN_HINTS = (
    "click", "press on", "tap", "button", "menu", "icon", "link", "screen",
    "what is", "what's", "read", "see", "look", "circle", "box", "arrow",
    "highlight", "point", "draw", "scroll", "select", "choose", "this", "that", "here",
)


_REFUSAL_RE = re.compile(
    r"\b(don't|do not|cannot|can't|unable to|no)\s+(?:have\s+)?(?:direct\s+)?(?:access|control|interact|open|execute|perform)\b|"
    r"\bas an ai\b|\bi am an ai\b|\blanguage model\b",
    re.I,
)


def _is_os_refusal(reply_text: str, steps: list[dict[str, Any]]) -> bool:
    only_note = not steps or all(str(s.get("action") or "").lower() in _TERMINAL_ACTIONS for s in steps)
    return only_note and bool(_REFUSAL_RE.search(reply_text or ""))


def _needs_screen_observation(prompt: str) -> bool:
    """Return True only when the task needs live screen pixels or UIA controls on turn 0."""
    low = (prompt or "").lower()
    if has_deixis(low):
        return True
    return any(h in low for h in _SCREEN_HINTS)


class AgentOrchestrator:
    """Executes user requests with GhostHands observation, SafetyGate, KillSwitch, and verification."""

    def __init__(self, settings: UserSettings) -> None:
        self.settings = settings
        self.local_commands = LocalCommands()
        self.safety_gate = SafetyGate()
        self.app_notes = AppNotes()
        self.bus = EventBus()
        self.history: RingBuffer[dict[str, Any]] = RingBuffer(capacity=16)

    def update_settings(self, settings: UserSettings) -> None:
        self.settings = settings

    def _set_fullscreen(self, want: bool) -> str:
        """Toggle fullscreen ONLY when current foreground state differs, then verify."""
        before = get_foreground_window_info()
        title_low = (before.get("title") or "").lower()
        cur = bool(before.get("is_fullscreen"))
        if cur == want:
            return "Already in full screen (verified)." if want else "Already out of full screen (verified)."

        key = "f" if any(h in title_low for h in _VIDEO_TITLE_HINTS) else "f11"
        press_chord(key)
        time.sleep(0.22)
        after = get_foreground_window_info()
        if bool(after.get("is_fullscreen")) == want:
            return "Entered full screen (verified)." if want else "Exited full screen (verified)."
        return (
            f"Pressed '{key}', but foreground window '{after.get('title') or 'active window'}' "
            f"is still {'fullscreen' if after.get('is_fullscreen') else 'not fullscreen'}."
        )

    def run_task(
        self,
        prompt: str,
        use_vision: bool = True,
        on_status: Callable[[str], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
        on_confirm: Callable[[str], bool] | None = None,
    ) -> dict[str, Any]:
        t_start = time.monotonic()
        timings = {"observe_ms": 0, "think_ms": 0, "safety_ms": 0, "exec_ms": 0, "verify_ms": 0, "total_ms": 0}
        def status(msg: str, state: str = DuplexStatus.ACTING.value) -> None:
            self.bus.emit("status", status=state, label=msg)
            if on_status:
                on_status(msg)
        confirmations = bool(getattr(self.settings, "confirmations", True))
        killswitch = KillSwitch()

        def _stopped() -> bool:
            return bool((should_stop and should_stop()) or killswitch.poll())

        # 1. Instant zero-LLM path (GhostHands Hinglish normalizer + LocalCommands + DSA Trie/RingBuffer)
        fast_prompt = normalize_hinglish_command(prompt)
        local_step = self.local_commands.match(fast_prompt) or self.local_commands.match(prompt)
        if local_step is not None:
            t_s = time.monotonic()
            verdict = self.safety_gate.check_step(local_step, confirmations=confirmations)
            timings["safety_ms"] += int((time.monotonic() - t_s) * 1000)
            if verdict.decision == "deny":
                msg = f"Safety Gate (denied): {verdict.reason}"
                timings["total_ms"] = int((time.monotonic() - t_start) * 1000)
                return {"mode": "safety", "steps": [local_step], "reply": msg, "timings": timings}
            if verdict.decision == "confirm":
                allowed = on_confirm(verdict.reason) if on_confirm else False
                if not allowed:
                    msg = f"Safety Gate (confirmation required): {verdict.reason}"
                    timings["total_ms"] = int((time.monotonic() - t_start) * 1000)
                    return {"mode": "safety", "steps": [local_step], "reply": msg, "timings": timings}
            status("Instant command…")
            t_e = time.monotonic()
            try:
                msg = self._execute_step(local_step)
                self.local_commands.completed(local_step)
            except Exception as exc:
                msg = f"Failed: {exc}"
            timings["exec_ms"] += int((time.monotonic() - t_e) * 1000)
            timings["total_ms"] = int((time.monotonic() - t_start) * 1000)
            if getattr(self.settings, "speak_replies", False) and msg:
                speak_reply(msg)
            return {"mode": "local", "steps": [local_step], "reply": msg, "timings": timings}

        from base.providers_catalog import is_live_only_model

        if is_live_only_model(self.settings.model):
            timings["total_ms"] = int((time.monotonic() - t_start) * 1000)
            msg = (
                f"{self.settings.model} is a Gemini Live WebSocket model and cannot run on the REST endpoint. "
                "Click the 'Live' button on the bar to use it, or switch to a text/vision REST model in Settings."
            )
            return {"mode": "live_only", "steps": [], "reply": msg, "timings": timings}

        client = LLMClient(
            base_url=self.settings.base_url,
            api_key=self.settings.api_key,
            model=self.settings.model,
        )

        executed_logs: list[str] = []
        all_steps: list[dict[str, Any]] = []
        final_reply = "Done."
        last_sig = ""
        prev_screen_b64: str | None = None
        element_map: dict[int, dict[str, Any]] = {}
        max_turns = min(5, CONFIG.max_agent_steps) if use_vision else 1
        seen_open_actions: set[str] = set()
        url_open_count = 0
        wants_fullscreen = "full screen" in prompt.lower() or "fullscreen" in prompt.lower()
        mode = str(getattr(self.settings, "mode", "drive") or "drive").lower()

        # 2. Observe -> Plan -> SafetyGate -> Execute -> Pixel-Diff Verify loop
        for turn in range(max_turns):
            if _stopped():
                executed_logs.append("Stopped by user (Esc twice or Stop).")
                final_reply = "Stopped."
                break

            t_obs = time.monotonic()
            fg_info = get_foreground_window_info()
            notes = self.app_notes.for_window_title(fg_info.get("title", ""))
            screen_b64 = None
            ui_hint = ""
            diff_ratio = 1.0
            if use_vision and (turn > 0 or _needs_screen_observation(prompt)):
                status("Seeing screen…" if turn == 0 else "Verifying screen…", DuplexStatus.THINKING.value)
                p_app = getattr(self.settings, 'private_app', '')
                ack = threading.Event()
                self.bus.emit("overlay_visibility", visible=False, ack=ack)
                ack.wait(timeout=0.25)
                time.sleep(0.03)
                try:
                    screen_b64 = capture_screen_base64(private_app=p_app)
                finally:
                    self.bus.emit("overlay_visibility", visible=True)
                if prev_screen_b64 and screen_b64:
                    diff_ratio = frame_diff_ratio(prev_screen_b64, screen_b64)
                controls = list_ui_elements(timeout_s=CONFIG.uia_timeout_s, limit=30, private_app=p_app)
                element_map = {int(c["id"]): c for c in controls if "id" in c}
                if controls:
                    ui_hint = "\n".join(
                        f"#{c['id']} [{c['role']}] \"{c['name']}\" @{c['nx']},{c['ny']}"
                        for c in controls[:30]
                    )
            timings["observe_ms"] += int((time.monotonic() - t_obs) * 1000)

            status("Thinking…", DuplexStatus.THINKING.value)
            deixis_hint = ""
            if turn == 0 and has_deixis(prompt):
                cx, cy = current_cursor_norm()
                near = nearest_element_to_cursor(list(element_map.values()), (cx, cy))
                deixis_hint = f"\nPointer deixis: cursor @{cx},{cy}"
                if near:
                    deixis_hint += f" (nearest element: #{near['id']} [{near['role']}] \"{near['name']}\")"
            if turn == 0:
                turn_prompt = prompt + deixis_hint
            else:
                extra_check = ""
                if wants_fullscreen and not fg_info.get("is_fullscreen"):
                    extra_check += (
                        " CRITICAL: Foreground window reports fullscreen=False. "
                        "Do NOT mark done until fullscreen=True."
                    )
                if diff_ratio < 0.008:
                    extra_check += (
                        f" NOTE: Screen barely changed after last action (diff={diff_ratio:.3f}). "
                        "Verify carefully before marking done."
                    )
                turn_prompt = (
                    f"Original request: {prompt}\n"
                    f"Actions just executed: {executed_logs[-3:]}\n"
                    f"{extra_check}\n"
                    "Look at the updated screen. Verify whether the request is completely done. "
                    "If done, return steps=[{\"action\": \"done\", \"text\": \"Verified complete.\"}]. "
                    "If anything is still missing or wrong on screen, return the next corrective steps."
                )

            t_th = time.monotonic()
            messages = build_messages(
                user_prompt=turn_prompt,
                preferences=self.settings.preferences,
                screen_b64=screen_b64,
                ui_hint=ui_hint,
                history=self.history.to_list()[-4:],
                foreground_info=fg_info,
                app_notes=notes,
                mode=mode,
            )
            raw_reply = client.chat(messages, should_stop=_stopped)
            plan = parse_and_order_plan(raw_reply)
            if turn == 0 and _is_os_refusal(str(plan.get("reply") or raw_reply), plan["steps"]):
                retry_msgs = messages + [
                    {"role": "assistant", "content": raw_reply},
                    {
                        "role": "user",
                        "content": (
                            "CORRECTION: The GhostHands Python client HAS full local Windows access and executes your JSON steps. "
                            "Do NOT say you lack access. Output ONLY valid JSON with concrete `steps` "
                            "(open_app, open_url, play_youtube, click, type, press, create_docx, run_shell) to fulfill: "
                            + prompt
                        ),
                    },
                ]
                raw_reply = client.chat(retry_msgs, should_stop=_stopped)
                plan = parse_and_order_plan(raw_reply)
            timings["think_ms"] += int((time.monotonic() - t_th) * 1000)

            steps = plan["steps"]
            all_steps.extend(steps)
            if plan.get("reply"):
                final_reply = str(plan["reply"])

            sig = json.dumps(steps, sort_keys=True, default=str)
            if turn > 0 and sig == last_sig:
                break
            last_sig = sig

            pq = MinPriorityQueue()
            for idx, step in enumerate(steps):
                pq.push(int(step.get("priority") or idx), step)

            hit_terminal = False
            while len(pq) > 0:
                if _stopped():
                    executed_logs.append("Stopped by user (Esc twice or Stop).")
                    hit_terminal = True
                    break
                _, step = pq.pop()
                act = str(step.get("action") or "note").lower()

                if mode == "guide" and act not in _GUIDE_VERBS:
                    res = f"[guide] Skipped mutating action '{act}' (Guide mode only draws/points)."
                    executed_logs.append(res)
                    continue

                t_sf = time.monotonic()
                verdict = self.safety_gate.check_step(
                    step,
                    element_map=element_map,
                    confirmations=confirmations and mode == "drive",
                )
                timings["safety_ms"] += int((time.monotonic() - t_sf) * 1000)
                if verdict.decision == "deny":
                    res = f"Safety Gate (denied): {verdict.reason}"
                    executed_logs.append(res)
                    final_reply = res
                    hit_terminal = True
                    break
                if verdict.decision == "confirm":
                    allowed = on_confirm(verdict.reason) if on_confirm else False
                    if not allowed:
                        res = f"Safety Gate (confirmation required): {verdict.reason}"
                        executed_logs.append(res)
                        final_reply = res
                        hit_terminal = True
                        break

                # Duplicate-action & anti-10-tab guard for low-power models
                if act in {"open_url", "browser_open", "play_youtube", "open_app"}:
                    key_val = str(step.get("url") or step.get("query") or step.get("target") or step.get("text") or "").strip().lower()
                    dedup_key = f"{act}:{key_val}"
                    if dedup_key in seen_open_actions:
                        executed_logs.append(f"Skipped duplicate {act} ({key_val})")
                        continue
                    if act in {"open_url", "browser_open", "play_youtube"} and url_open_count >= 1:
                        executed_logs.append(f"Skipped extra tab {act} ({key_val})")
                        hit_terminal = True
                        break
                    seen_open_actions.add(dedup_key)
                    if act in {"open_url", "browser_open", "play_youtube"}:
                        url_open_count += 1

                status(f"Running {act}…")
                t_ex = time.monotonic()
                if mode in {"dry_run", "guide"} and act in {"click", "double_click", "right_click", "move"}:
                    eid = step.get("element_id")
                    px, py = step.get("x"), step.get("y")
                    if eid is not None and element_map and int(eid) in element_map:
                        px, py = element_map[int(eid)]["nx"], element_map[int(eid)]["ny"]
                    preview_point(px, py, label=f"[{mode.upper()}] {step.get('target') or act}", target=step.get("target"))
                    res = f"[{mode}] Pointed at {step.get('target') or (px, py)} without clicking."
                    hit_terminal = True
                else:
                    res = self._execute_step(step, llm_client=client, element_map=element_map)
                    if act in {"open_app", "open_url", "browser_open", "play_youtube"} and len(pq) > 0:
                        time.sleep(0.65)
                timings["exec_ms"] += int((time.monotonic() - t_ex) * 1000)
                executed_logs.append(redact_sensitive(res))
                if act in _TERMINAL_ACTIONS:
                    hit_terminal = True

            prev_screen_b64 = screen_b64
            is_multi_prompt = bool(re.search(r"\b(and|then)\b|[,;]", prompt.lower()))
            ran_only_one_shot = bool(steps) and all(
                str(s.get('action') or '').lower() in (_ONE_SHOT_ACTIONS | _TERMINAL_ACTIONS) for s in steps
            ) and (not is_multi_prompt or len(steps) >= 2 or any(str(s.get('action') or '').lower() in _TERMINAL_ACTIONS for s in steps))
            if hit_terminal or ran_only_one_shot or not steps or not use_vision:
                if (not plan.get("reply") or str(plan.get("reply")).strip().lower() in {"done", "done."}) and executed_logs:
                    final_reply = executed_logs[-1]
                break

            t_ver = time.monotonic()
            time.sleep(0.22)
            timings["verify_ms"] += int((time.monotonic() - t_ver) * 1000)

        timings["total_ms"] = int((time.monotonic() - t_start) * 1000)
        if getattr(self.settings, "speak_replies", False) and final_reply:
            speak_reply(final_reply)
        if not _is_os_refusal(final_reply, all_steps) and not final_reply.lower().startswith(("failed:", "error", "timed out")):
            self.history.append({"role": "user", "content": prompt})
            self.history.append({"role": "assistant", "content": final_reply})
        self.bus.emit("reply", text=final_reply, timings=timings)
        self.bus.emit("status", status=DuplexStatus.IDLE.value, label="Ready")
        return {
            "mode": mode if mode != "drive" else "ai",
            "steps": all_steps,
            "logs": executed_logs,
            "reply": final_reply,
            "timings": timings,
        }

    def _execute_step(
        self,
        step: dict[str, Any],
        llm_client: LLMClient | None = None,
        element_map: dict[int, dict[str, Any]] | None = None,
    ) -> str:
        act = str(step.get("action") or "note").lower()

        if act == "point":
            eid = step.get("element_id")
            px, py = step.get("x"), step.get("y")
            if eid is not None and element_map and int(eid) in element_map:
                px, py = element_map[int(eid)]["nx"], element_map[int(eid)]["ny"]
            preview_point(px, py, label=str(step.get("label") or step.get("target") or "Point"), target=step.get("target"))
            return "Pointed"
        if act == "draw_circle":
            draw_circle_overlay(
                float(step.get("x") or 500),
                float(step.get("y") or 500),
                r=int(step.get("r") or 36),
                label=str(step.get("label") or ""),
            )
            return "Drew circle"
        if act == "draw_box":
            draw_box_overlay(
                float(step.get("x1") or 400),
                float(step.get("y1") or 400),
                float(step.get("x2") or 600),
                float(step.get("y2") or 500),
                label=str(step.get("label") or ""),
            )
            return "Drew box"
        if act == "draw_arrow":
            draw_arrow_overlay(
                float(step.get("x1") or 350),
                float(step.get("y1") or 350),
                float(step.get("x2") or 500),
                float(step.get("y2") or 500),
                label=str(step.get("label") or ""),
            )
            return "Drew arrow"
        if act == "draw_answer":
            draw_answer_overlay(
                str(step.get("text") or ""),
                x=float(step.get("x") or 60),
                y=float(step.get("y") or 60),
            )
            return "Showed answer card"
        if act == "draw_step":
            draw_step_overlay(
                float(step.get("x") or 500),
                float(step.get("y") or 500),
                step_num=int(step.get("step") or 1),
                label=str(step.get("label") or ""),
            )
            return "Drew step badge"
        if act == "draw_ink":
            draw_ink_overlay(
                step.get("points") or [],
                color=str(step.get("color") or "#FBBF24"),
                width=int(step.get("width") or 5),
            )
            return "Drew ink stroke"
        if act in {"overlay_text", "draw_text"}:
            draw_text_overlay(
                str(step.get("text") or step.get("label") or ""),
                x=float(step.get("x") or 500),
                y=float(step.get("y") or 180),
            )
            return "Displayed text overlay"
        if act == "clear_drawings":
            clear_drawings()
            return "Cleared drawings"
        if act == "set_fullscreen":
            want = bool(step.get("want", True))
            return self._set_fullscreen(want)
        if act == "play_youtube":
            return play_youtube(str(step.get("query") or step.get("text") or "a song"))
        if act == "open_app":
            target = str(step.get("target") or step.get("text") or step.get("app") or "")
            launched = open_app(target)
            from os_control.app_resolver import compact as _compact
            from os_control.launcher import _normalize_app_query, open_app_info

            info = open_app_info()
            if info.get("requested") == target.strip().strip('"').strip("'") and info.get("name"):
                got = str(info["name"])
                if _compact(_normalize_app_query(target)) != _compact(got) and int(info.get("score") or 0) < 95:
                    return f"Opened {launched} - NOTE: closest match for '{target}' was '{got}', not an exact match."
                if info.get("verb_stripped"):
                    return f"Opened {launched} - NOTE: no app named '{target}' was found; opened '{got}' instead."
            return f"Opened {launched}"
        if act == "open_url":
            return f"Opened URL {open_url(str(step.get('url') or step.get('text') or ''))}"
        if act == "browser_open":
            info = browser_open(str(step.get('url') or step.get('text') or ''))
            return f"Browser navigated to {info['url']} ({info['title']})"
        if act == "create_docx":
            out = create_docx(
                path=str(step.get("path") or "~/Downloads/document.docx"),
                title=str(step.get("title") or ""),
                sections=step.get("sections"),
                content=str(step.get("content") or ""),
                tables=step.get("tables"),
            )
            if self.settings.auto_open_docs:
                open_app(out)
            return f"Saved Word document: {out}"
        if act == "create_xlsx":
            out = create_xlsx(
                path=str(step.get("path") or "~/Downloads/spreadsheet.xlsx"),
                sheets=step.get("sheets"),
                rows=step.get("rows"),
                title=str(step.get("title") or "Sheet1"),
            )
            return f"Saved Excel workbook: {out}"
        if act == "create_pptx":
            out = create_pptx(
                path=str(step.get("path") or "~/Downloads/presentation.pptx"),
                title=str(step.get("title") or ""),
                slides=step.get("slides"),
            )
            return f"Saved PowerPoint deck: {out}"
        if act == "write_csv":
            out = write_csv(
                path=str(step.get("path") or "~/Downloads/data.csv"),
                rows=step.get("rows") or [],
                headers=step.get("headers"),
            )
            return f"Saved CSV: {out}"
        if act == "paint_draw":
            return draw_in_paint(
                prompt=str(step.get("prompt") or "drawing"),
                primitives=step.get("primitives"),
                llm_client=llm_client,
                save_path=step.get("path"),
            )
        _INPUT_ACTIONS = {"click", "double_click", "right_click", "move", "type", "press", "scroll"}
        if act in _INPUT_ACTIONS:
            ack = threading.Event()
            self.bus.emit("overlay_visibility", visible=False, ack=ack)
            ack.wait(timeout=0.25)
            time.sleep(0.03)
            try:
                return self._execute_input_step(act, step, element_map=element_map)
            finally:
                self.bus.emit("overlay_visibility", visible=True)

        return self._execute_non_input_step(act, step, llm_client=llm_client, element_map=element_map)

    def _execute_input_step(
        self,
        act: str,
        step: dict[str, Any],
        element_map: dict[int, dict[str, Any]] | None = None,
    ) -> str:
        exec_mode = str(getattr(self.settings, "mode", "drive") or "drive").lower()
        if act in {"click", "double_click", "right_click"}:
            eid = step.get("element_id")
            cx, cy = step.get("x"), step.get("y")
            if eid is not None and element_map and int(eid) in element_map:
                el = element_map[int(eid)]
                cx, cy = el["nx"], el["ny"]
            label = step.get("target") or step.get("label") or act
            if exec_mode in {"dry_run", "guide"}:
                preview_point(cx, cy, label=str(label))
                return f"Previewed {label} ({exec_mode})"
            resolved_target = None if (eid is not None and cx is not None and cy is not None) else (step.get("target") or step.get("label"))
            pos_str = f" at ({cx}, {cy})" if (cx is not None and cy is not None) else ""
            if act == "click":
                click(cx, cy, button="left", clicks=1, target=resolved_target, label=str(label))
                return f"Clicked {label}{pos_str}"
            if act == "double_click":
                click(cx, cy, button="left", clicks=2, target=resolved_target, label=str(label))
                return f"Double-clicked {label}{pos_str}"
            click(cx, cy, button="right", clicks=1, target=resolved_target, label=str(label))
            return f"Right-clicked {label}{pos_str}"
        if act == "move":
            move(float(step.get("x") or 500), float(step.get("y") or 500))
            return "Moved cursor"
        if act == "type":
            typed = str(step.get("text") or "")
            type_text(typed)
            preview = typed if len(typed) <= 40 else typed[:37] + "…"
            return f"Typed {preview!r}"
        if act == "press":
            press_chord(str(step.get("text") or ""))
            return f"Pressed {step.get('text')}"
        if act == "scroll":
            from os_control.actions import verified_scroll

            def _n(v: Any) -> float | None:
                try:
                    return None if v is None or v == "" else float(v)
                except (TypeError, ValueError):
                    return None

            res = verified_scroll(
                int(_n(step.get("dy")) or 400), nx=_n(step.get("x")), ny=_n(step.get("y")),
                direction=str(step.get("direction") or "") or None,
            )
            return str(res.get("message") or "Scrolled")
        return f"Executed {act}"

    def _execute_non_input_step(
        self,
        act: str,
        step: dict[str, Any],
        llm_client: LLMClient | None = None,
        element_map: dict[int, dict[str, Any]] | None = None,
    ) -> str:
        if act == "screenshot":
            b64 = capture_screen_base64()
            return "Captured screenshot" if b64 else "Screenshot unavailable in headless mode"
        if act == "focus_window":
            title = focus_window(str(step.get("query") or step.get("text") or ""))
            return f"Focused {title}" if title else "Window not found"
        if act == "wait":
            wait(float(step.get("seconds") or 1.0))
            return "Waited"
        if act == "read_file":
            return read_file(str(step.get("path") or ""))
        if act == "write_file":
            out = write_file(str(step.get("path") or ""), str(step.get("content") or ""))
            return f"Saved file: {out}"
        if act == "list_dir":
            items = list_dir(str(step.get("path") or "~"))
            return "\n".join(items) if items else "(empty directory)"
        if act == "search_files":
            hits = search_files(str(step.get("root") or "~"), str(step.get("pattern") or ""))
            return "\n".join(hits) if hits else "No matching files found."
        if act == "run_shell":
            return run_shell(str(step.get("command") or step.get("text") or ""))
        if act == "clipboard_get":
            return clipboard_get()
        if act == "clipboard_set":
            return clipboard_set(str(step.get("text") or ""))
        if act == "label":
            draw_text_overlay(str(step.get("text") or step.get("label") or ""), x=float(step.get("x") or 500), y=float(step.get("y") or 180))
            return "Displayed label overlay"
        if act in {"note", "done", "ask_user"}:
            return str(step.get("text") or step.get("message") or "Done.")

        return f"Executed {act}"
