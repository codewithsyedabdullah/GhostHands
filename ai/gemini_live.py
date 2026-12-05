"""Pure-Python Gemini Live API client (BidiGenerateContent WebSocket).

Streams bidirectional 16 kHz PCM16 mic input, optional 1 FPS JPEG screen frames,
and 24 kHz PCM16 audio output with native desktop tool-calling routed directly
through GhostHands' AgentOrchestrator and SafetyGate.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import threading
import time
from collections.abc import Callable
from typing import Any

from ai.orchestrator import AgentOrchestrator
from ai.safety_gate import SafetyGate
from os_control import actions
from os_control.screen_capture import capture_screen_base64
from settings_store import UserSettings

DEFAULT_LIVE_MODEL = "gemini-live-1"
FALLBACK_LIVE_MODEL = "gemini-4-live"
SUPPORTED_VOICES = ("Puck", "Charon", "Kore", "Fenrir", "Aoede")
AUDIO_OUT_QUEUE_SIZE = 64
STABLE_CONNECTION_S = 8.0


class GeminiLiveError(RuntimeError):
    """Live connection/protocol error carrying an optional server code and recovery hint."""

    def __init__(self, message: str, code: Any = None, recoverable: bool = True) -> None:
        super().__init__(message)
        self.code = code
        self.recoverable = recoverable
INPUT_SAMPLE_RATE = 16000
OUTPUT_SAMPLE_RATE = 24000
WS_BASE_URL = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)

_CORE_INSTRUCTION = (
    "You are GhostHands, a fast, careful real-time Windows voice assistant that controls the user's PC. "
    "You act through tools, and every tool result tells you what REALLY happened. "
    "\n\nTRUTH RULES (most important): "
    "(1) Never say an action worked unless the tool result has ok=true AND verified=true, or the newest screenshot clearly shows it. "
    "(2) If ok=false or verified=false, say plainly what happened ('that didn't scroll', 'that click had no effect') and then try a DIFFERENT approach; do not repeat the same call blindly. "
    "(3) If verified is null, say you launched/pressed it but couldn't confirm, then look at the screen. "
    "(4) Report the tool's own 'message' faithfully; never embellish it into a success. "
    "\n\nOPENING APPS: call open_app with the name EXACTLY as the user said it, keeping every word ('Open Code' stays 'Open Code', 'VS Code' stays 'VS Code'). "
    "Never swap in a different app. Compare the result's 'launched' with what was asked: if substituted=true or exact_match=false, tell the user which app actually opened and ask if that's what they wanted. "
    "If the tool lists several matching apps, ask which one. Never call open_app/open_url twice for one request. "
    "\n\nCLICKING: for anything with a visible name (buttons, tabs, links, menu items, fields) call click_element(name). "
    "Use click(x, y) only for unlabeled areas, and ALWAYS pass target = what you intend to hit so the tool can snap to it and catch misclicks. "
    "Coordinates are 0..1000; read them from the cyan ruler on the screenshot or from observe. "
    "\n\nSCROLLING: call scroll(dy, x, y) with x,y over the content to scroll (e.g. the page body); positive dy = down. "
    "The tool brings the right window forward and checks that content moved. If it reports no movement, the page may be at its end or you aimed at a non-scrollable spot: say so, then retry over the content. "
    "\n\nTYPING: type goes to the focused field; click the field first if unsure; use press_enter=true for search/URL bars. "
    "When unsure what is on screen, call observe first. To play a video or song, call play_youtube once. "
    "Speak briefly, naturally, in one consistent neutral-English voice."
)

_VISION_ON = (
    " You receive a live screenshot about once per second with a cyan 0..1000 ruler on the top and left edges and a red ring at the current cursor position."
)
_VISION_OFF = (
    " Live screenshots are OFF in this session: you cannot see the screen. Use observe/list_ui_elements for text descriptions of what is on screen, "
    "and never claim to see anything you have not been told by a tool."
)


def build_system_instruction(enable_vision: bool = True) -> str:
    """System prompt that is honest about whether screenshots are actually being streamed."""
    return _CORE_INSTRUCTION + (_VISION_ON if enable_vision else _VISION_OFF)


DEFAULT_SYSTEM_INSTRUCTION = build_system_instruction(True)

DESKTOP_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "open_app",
        "description": (
            "Open a desktop application, folder or file on Windows and confirm its window appeared. "
            "Pass the name EXACTLY as the user said it, keeping all words (e.g. 'Open Code', 'VS Code', 'Notepad'). "
            "Never replace it with a different, similar app."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "target": {"type": "STRING", "description": "Application name exactly as spoken by the user."},
            },
            "required": ["target"],
        },
    },
    {
        "name": "open_url",
        "description": "Open a website URL in the user's default browser.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "url": {"type": "STRING", "description": "Full https:// URL to open."},
            },
            "required": ["url"],
        },
    },
    {
        "name": "overlay_text",
        "description": "Display a click-through text overlay anywhere on the user's screen (for example, a name label above their head).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "text": {"type": "STRING", "description": "Text to display on screen."},
                "x": {"type": "NUMBER", "description": "Horizontal position on a 0..1000 normalized grid (default 500)."},
                "y": {"type": "NUMBER", "description": "Vertical position on a 0..1000 normalized grid (default 180)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "clear_drawings",
        "description": "Clear all text overlays and annotations from the screen.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "type",
        "description": "Type text into the currently focused window, optionally pressing Enter right after.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "text": {"type": "STRING", "description": "Exact text to type."},
                "press_enter": {"type": "BOOLEAN", "description": "Set true to press Enter right after typing (e.g. search bars, URL bar, chats)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "press",
        "description": "Press a key or keyboard shortcut chord (e.g. 'enter', 'ctrl+c', 'alt+tab', 'f11').",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "text": {"type": "STRING", "description": "Key or shortcut chord."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "scroll",
        "description": (
            "Scroll the page/pane under (x, y) and confirm the content actually moved. Positive dy = down, negative = up. "
            "Pass x,y over the content you want scrolled; omit them to scroll the middle of the front window."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "dy": {"type": "INTEGER", "description": "Scroll amount (e.g. 400 down, -400 up; ~600 is one page)."},
                "x": {"type": "NUMBER", "description": "Horizontal point over the content to scroll (0..1000)."},
                "y": {"type": "NUMBER", "description": "Vertical point over the content to scroll (0..1000)."},
            },
            "required": ["dy"],
        },
    },
    {
        "name": "click",
        "description": (
            "Left-click at normalized coordinates (0..1000) and report whether the screen reacted. "
            "Always set target to the label of what you intend to hit: the tool then snaps to that control and catches misclicks."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "x": {"type": "NUMBER", "description": "Horizontal coordinate (0..1000)."},
                "y": {"type": "NUMBER", "description": "Vertical coordinate (0..1000)."},
                "target": {"type": "STRING", "description": "Visible label/name of the thing you mean to click (strongly recommended)."},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "play_youtube",
        "description": "Open YouTube in ONE tab and play a song or video matching the query.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Video, song, or artist search query."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "click_element",
        "description": "Click a named Windows button, tab, link, field or menu item (e.g. 'System', 'Search', 'Save') at its exact Accessibility center, and confirm the screen reacted. Preferred over click(x, y) whenever the thing has a visible name.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Exact or partial visible label of the button, tab, or link to click."},
                "clicks": {"type": "INTEGER", "description": "1 for single click (default), 2 for double click."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "list_ui_elements",
        "description": "Inspect the active Windows window and return exact normalized (0..1000) coordinates of visible buttons, tabs, links, and controls.",
    },
    {
        "name": "observe",
        "description": (
            "Get ground truth about the desktop right now: front window, open windows, clickable controls with 0..1000 coordinates, "
            "cursor position, and a fresh screenshot. Call this whenever you are unsure what is on screen, before clicking unfamiliar UI, "
            "or after an action reported no effect."
        ),
    },
    {
        "name": "wait",
        "description": "Pause briefly (max 10 s) to let a page or app finish loading before the next step.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"seconds": {"type": "NUMBER", "description": "Seconds to wait (0.5 - 10)."}},
            "required": ["seconds"],
        },
    },
    {
        "name": "double_click",
        "description": "Double left-click on screen at normalized coordinates (0..1000).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "x": {"type": "NUMBER", "description": "Horizontal coordinate (0..1000)."},
                "y": {"type": "NUMBER", "description": "Vertical coordinate (0..1000)."},
                "target": {"type": "STRING", "description": "Optional target label."},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "right_click",
        "description": "Right-click on screen at normalized coordinates (0..1000).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "x": {"type": "NUMBER", "description": "Horizontal coordinate (0..1000)."},
                "y": {"type": "NUMBER", "description": "Vertical coordinate (0..1000)."},
                "target": {"type": "STRING", "description": "Optional target label."},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "focus_window",
        "description": "Bring an open application window to the foreground by partial title and confirm it is in front.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Window title substring (e.g. 'Settings', 'Chrome')."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "run_shell",
        "description": "Run a local shell command (gated by GhostHands SafetyGate).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "command": {"type": "STRING", "description": "Shell command to execute."},
            },
            "required": ["command"],
        },
    },
]


def resolve_api_key(settings: UserSettings | None = None, explicit_key: str = "") -> str:
    """Resolve Gemini API key from explicit arg, environment, or GhostHands settings."""
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    if settings is not None:
        s_key = (getattr(settings, "api_key", "") or "").strip()
        if s_key:
            return s_key
    return ""


def normalize_model_name(model: str | None) -> str:
    """Return a valid `models/...` resource name for BidiGenerateContent."""
    raw = (model or DEFAULT_LIVE_MODEL).strip()
    if not raw:
        raw = DEFAULT_LIVE_MODEL
    return raw if raw.startswith("models/") else f"models/{raw}"


def build_ws_url(api_key: str) -> str:
    """Build the authenticated v1beta BidiGenerateContent WebSocket URL."""
    key = (api_key or "").strip()
    if not key:
        raise ValueError(
            "Gemini API key is required. Set GEMINI_API_KEY or save your key in GhostHands Settings."
        )
    return f"{WS_BASE_URL}?key={key}"


def build_setup_message(
    model: str = DEFAULT_LIVE_MODEL,
    voice: str = "Puck",
    system_instruction: str = DEFAULT_SYSTEM_INSTRUCTION,
    response_modalities: list[str] | None = None,
    enable_transcription: bool = True,
    tools: list[dict[str, Any]] | None = None,
    resumption_handle: str | None = None,
    silence_duration_ms: int = 650,
) -> dict[str, Any]:
    """Build the initial `setup` JSON frame required by BidiGenerateContent."""
    modalities = list(response_modalities or ["AUDIO"])
    gen_cfg: dict[str, Any] = {"responseModalities": modalities}
    if "AUDIO" in modalities:
        chosen_voice = voice if voice in SUPPORTED_VOICES else "Puck"
        gen_cfg["speechConfig"] = {
            "voiceConfig": {
                "prebuiltVoiceConfig": {"voiceName": chosen_voice},
            }
        }

    setup: dict[str, Any] = {
        "model": normalize_model_name(model),
        "generationConfig": gen_cfg,
    }
    if system_instruction:
        setup["systemInstruction"] = {"parts": [{"text": system_instruction}]}
    if enable_transcription:
        setup["inputAudioTranscription"] = {}
        setup["outputAudioTranscription"] = {}
    setup["realtimeInputConfig"] = {
        "automaticActivityDetection": {"silenceDurationMs": int(silence_duration_ms)}
    }
    setup["contextWindowCompression"] = {"slidingWindow": {}}
    if resumption_handle:
        setup["sessionResumption"] = {"handle": resumption_handle}
    tool_list = DESKTOP_TOOL_DECLARATIONS if tools is None else tools
    if tool_list:
        setup["tools"] = [{"functionDeclarations": tool_list}]
    return {"setup": setup}


def build_audio_chunk_message(
    pcm16_bytes: bytes, sample_rate: int = INPUT_SAMPLE_RATE
) -> dict[str, Any]:
    """Build a `realtimeInput` message carrying raw 16-bit little-endian PCM audio."""
    return {
        "realtimeInput": {
            "audio": {
                "data": base64.b64encode(pcm16_bytes).decode("ascii"),
                "mimeType": f"audio/pcm;rate={int(sample_rate)}",
            }
        }
    }


def build_video_frame_message(
    image_bytes: bytes, mime_type: str = "image/jpeg"
) -> dict[str, Any]:
    """Build a `realtimeInput` message carrying a single JPEG/PNG screen frame."""
    return {
        "realtimeInput": {
            "video": {
                "data": base64.b64encode(image_bytes).decode("ascii"),
                "mimeType": mime_type,
            }
        }
    }


def build_text_message(text: str) -> dict[str, Any]:
    """Build a `realtimeInput` message carrying user text."""
    return {"realtimeInput": {"text": str(text)}}


def build_client_content_turn(text: str, jpeg_bytes: bytes | None = None) -> dict[str, Any]:
    """Build an ordered `clientContent` turn pairing text + optional screen JPEG (GhostHands wire)."""
    parts: list[dict[str, Any]] = []
    if jpeg_bytes:
        parts.append({
            "inlineData": {
                "mimeType": "image/jpeg",
                "data": base64.b64encode(jpeg_bytes).decode("ascii"),
            }
        })
    parts.append({"text": str(text)})
    return {
        "clientContent": {
            "turns": [{"role": "user", "parts": parts}],
            "turnComplete": True,
        }
    }


def build_tool_response_message(
    function_responses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a `toolResponse` message returning local tool execution results."""
    return {"toolResponse": {"functionResponses": function_responses}}


def _pcm16_rms(pcm: bytes) -> float:
    """Fast RMS energy calculation for 16-bit little-endian mono PCM."""
    if not pcm:
        return 0.0
    import array
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5


def _capture_jpeg_frame() -> bytes | None:
    """Capture crisp annotated JPEG bytes (0..1000 border ruler + cursor dot) for Live vision."""
    try:
        from os_control.screen_capture import capture_screen_jpeg_bytes

        frame = capture_screen_jpeg_bytes(max_width=1440, quality=82, draw_ruler=True, draw_cursor=True)
        if frame:
            return frame
    except Exception:
        pass
    b64 = capture_screen_base64(max_width=1280)
    if not b64:
        return None
    if "," in b64:
        b64 = b64.split(",", 1)[1]
    return base64.b64decode(b64)


def execute_tool_call(
    name: str,
    args: dict[str, Any] | None,
    orchestrator: AgentOrchestrator,
    safety_gate: SafetyGate | None = None,
    confirmations: bool = True,
    on_confirm: Callable[[str], bool] | None = None,
) -> dict[str, Any]:
    """Execute one Gemini Live function call through SafetyGate + AgentOrchestrator."""
    step: dict[str, Any] = {"action": str(name or "").strip()}
    if isinstance(args, dict):
        step.update(args)

    gate = safety_gate or orchestrator.safety_gate
    verdict = gate.check_step(step, confirmations=confirmations)
    if verdict.decision == "deny":
        return {"ok": False, "error": f"Safety Gate denied: {verdict.reason}"}
    if verdict.decision == "confirm":
        allowed = on_confirm(verdict.reason) if on_confirm else False
        if not allowed:
            return {"ok": False, "error": f"Safety Gate confirmation required: {verdict.reason}"}

    act = step["action"]
    if act in _VERIFIED_ACTIONS:
        return _run_verified_action(act, step, orchestrator)

    if act == "list_ui_elements":
        try:
            from os_control.screen_capture import list_ui_elements

            els = list_ui_elements(timeout_s=1.5, limit=50)
            slim = [{"name": e["name"], "role": e["role"], "x": e["nx"], "y": e["ny"]} for e in els]
            return {"ok": True, "verified": True, "elements": slim, "result": f"{len(slim)} controls (x,y are 0..1000)."}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    try:
        result = orchestrator._execute_step(step)
        return {"ok": True, "result": str(result)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


_VERIFIED_ACTIONS = {
    "click", "click_element", "double_click", "right_click", "scroll",
    "type", "press", "focus_window", "open_app", "observe", "wait",
}
_MUTATING_INPUT = {"click", "click_element", "double_click", "right_click", "scroll", "type", "press"}
_DEDUP_ACTIONS = {"open_app", "open_url", "play_youtube"}  # repeating these spams tabs/windows; scroll/click may legitimately repeat


def _num(val: Any) -> float | None:
    try:
        return None if val is None or val == "" else float(val)
    except (TypeError, ValueError):
        return None


def _run_verified_action(act: str, step: dict[str, Any], orchestrator: AgentOrchestrator) -> dict[str, Any]:
    """Run an action through os_control.actions and return the TRUTH (ok/verified/message) to Gemini."""
    mode = str(getattr(getattr(orchestrator, "settings", None), "mode", "drive") or "drive").lower()
    if mode in {"dry_run", "guide"} and act in _MUTATING_INPUT | {"open_app", "focus_window"}:
        return {"ok": True, "verified": None, "result": f"[{mode}] Skipped '{act}' (no real input in this mode)."}

    hide = act in _MUTATING_INPUT
    if hide:
        ack = threading.Event()
        orchestrator.bus.emit("overlay_visibility", visible=False, ack=ack)
        ack.wait(timeout=0.25)
        time.sleep(0.03)
    try:
        if act in {"click", "double_click", "right_click"}:
            res = actions.verified_click(
                nx=_num(step.get("x")), ny=_num(step.get("y")),
                target=str(step.get("target") or step.get("label") or "") or None,
                button="right" if act == "right_click" else "left",
                clicks=2 if act == "double_click" else 1,
            )
        elif act == "click_element":
            name = str(step.get("name") or step.get("target") or "").strip()
            res = actions.verified_click(
                target=name, clicks=max(1, int(_num(step.get("clicks")) or 1)),
            )
        elif act == "scroll":
            res = actions.verified_scroll(
                int(_num(step.get("dy")) or 400), nx=_num(step.get("x")), ny=_num(step.get("y")),
                direction=str(step.get("direction") or "") or None,
            )
        elif act == "type":
            res = actions.verified_type(str(step.get("text") or ""), press_enter=bool(step.get("press_enter", False)))
        elif act == "press":
            res = actions.verified_press(str(step.get("text") or ""))
        elif act == "focus_window":
            res = actions.verified_focus(str(step.get("query") or step.get("text") or ""))
        elif act == "open_app":
            res = actions.verified_open_app(str(step.get("target") or step.get("text") or step.get("app") or ""))
        elif act == "wait":
            secs = max(0.2, min(10.0, _num(step.get("seconds")) or 1.0))
            time.sleep(secs)
            res = {"ok": True, "verified": None, "message": f"Waited {secs:g}s."}
        else:  # observe
            res = actions.observe_screen()
    except Exception as exc:
        return {"ok": False, "verified": False, "error": str(exc), "result": f"{act} failed: {exc}"}
    finally:
        if hide:
            orchestrator.bus.emit("overlay_visibility", visible=True)
    out = dict(res)
    out["result"] = str(out.get("message") or ("OK" if out.get("ok") else out.get("error") or "Failed"))
    return out


class GeminiLiveSession:
    """Real-time bidirectional voice + optional screen-vision session with Gemini Live."""

    def __init__(
        self,
        settings: UserSettings,
        api_key: str = "",
        model: str = DEFAULT_LIVE_MODEL,
        voice: str = "Puck",
        enable_vision: bool = False,
        enable_audio_io: bool = True,
        on_status: Callable[[str], None] | None = None,
        on_transcript: Callable[[str, str], None] | None = None,
        on_confirm: Callable[[str], bool] | None = None,
        on_state: Callable[[str, str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.settings = settings
        self.api_key = resolve_api_key(settings, api_key)
        self.model = model or DEFAULT_LIVE_MODEL
        self.voice = voice
        self.enable_vision = enable_vision
        self.enable_audio_io = enable_audio_io
        self.on_status = on_status
        self.on_transcript = on_transcript
        self.on_confirm = on_confirm
        self.on_state = on_state
        self.on_error = on_error
        self.orchestrator = AgentOrchestrator(settings)
        self.stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.resumption_handle: str | None = None
        self.last_usage: dict[str, Any] | None = None
        self.renew_requested: bool = False
        self.cancelled_call_ids: list[str] = []
        self.connected = False
        self.last_error = ""
        self.reconnect_count = 0
        self._minimal_setup = False
        self._connected_since = 0.0
        self._text_queue: asyncio.Queue[str] | None = None
        self._pending_texts: list[str] = []
        self._pending_lock = threading.Lock()

    def _status(self, msg: str) -> None:
        if self.on_status:
            self.on_status(msg)
        else:
            print(f"[GeminiLive] {msg}")

    def _emit_state(self, state: str, message: str = "") -> None:
        """Notify observers of connection state changes ('connecting', 'live', 'reconnecting', 'error', 'off')."""
        if self.on_state:
            try:
                self.on_state(state, message)
            except Exception:
                pass
        if state == "error" and self.on_error:
            try:
                self.on_error(message)
            except Exception:
                pass

    def send_text(self, text: str) -> bool:
        """Queue typed text into the active Live session (no competing REST call)."""
        clean = (text or "").strip()
        if not clean:
            return False
        with self._pending_lock:
            if len(self._pending_texts) >= 32:
                self._pending_texts.pop(0)
            self._pending_texts.append(clean)
        q = self._text_queue
        loop = getattr(self, "_loop", None)
        if q is not None and loop is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(q.put_nowait, clean)
                with self._pending_lock:
                    if clean in self._pending_texts:
                        self._pending_texts.remove(clean)
            except RuntimeError:
                pass
        return True

    def _transcript(self, role: str, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        if self.on_transcript:
            self.on_transcript(role, clean)
        else:
            print(f"[{role}] {clean}")

    async def _ws_send_safe(self, ws: Any, text: str) -> None:
        lock = getattr(self, "_ws_lock", None)
        try:
            if lock is not None:
                async with lock:
                    await ws.send(text)
            else:
                await ws.send(text)
        except GeminiLiveError:
            raise
        except Exception as exc:
            raise GeminiLiveError(f"Live send failed: {exc}", recoverable=True) from exc

    def stop(self) -> None:
        """Signal the active Live session to stop cleanly."""
        self.stop_event.set()
        self._emit_state("off", "Stopped.")

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start_background(self) -> threading.Thread:
        """Start the Gemini Live session on a daemon thread (safe for Qt UI)."""
        self.stop_event.clear()
        self.connected = False
        self.last_error = ""
        self.resumption_handle = None
        self._thread = threading.Thread(target=self.run_blocking, daemon=True, name="GeminiLive")
        self._thread.start()
        return self._thread

    def run_blocking(self) -> None:
        """Run the async WebSocket loop with persistent, self-healing reconnection."""
        from ai.voice import set_live_audio_active

        set_live_audio_active(True)
        try:
            self._run_blocking_loop()
        finally:
            set_live_audio_active(False)

    @staticmethod
    def _classify_error(exc: Exception) -> tuple[Any, str, bool, bool]:
        """Return (code, short message, recoverable, is_1011) for a connection failure."""
        err_txt = str(exc)
        code = getattr(exc, "code", None)
        if code is None:
            code = getattr(getattr(exc, "rcvd", None), "code", None)
        low = err_txt.lower()
        fatal_tokens = (
            "api_key_invalid", "api key not valid", "permission_denied",
            "permission denied", "invalid argument", "not found", "401", "403", "404",
        )
        if any(tok in low for tok in fatal_tokens) or code in (400, 401, 403, 404):
            friendly = err_txt.replace("API_KEY_INVALID", "Invalid Gemini API key")
            return code, friendly[:200], False, False
        is_1011 = (code == 1011) or ("1011" in err_txt)
        is_recoverable = (
            isinstance(exc, GeminiLiveError)
            and getattr(exc, "recoverable", True)
        ) or is_1011 or code in (1006, 1012, 1013, 429) or any(
            tok in low for tok in ("1006", "1012", "1013", "connectionreset", "timed out", "broken pipe", "eof")
        )
        return code, err_txt[:200], bool(is_recoverable), is_1011

    def _run_blocking_loop(self) -> None:
        """Supervise the Live WebSocket forever until the user stops or auth fails."""
        backoff = 1.0
        consecutive_failures = 0
        consecutive_1011 = 0
        first_attempt = True
        while not self.stop_event.is_set():
            self._emit_state(
                "connecting" if first_attempt else "reconnecting",
                f"Connecting to {normalize_model_name(self.model)}…",
            )
            try:
                asyncio.run(self.run())
                reason = "Live session closed — reconnecting…"
            except Exception as exc:
                code, err_txt, recoverable, is_1011 = self._classify_error(exc)
                self.last_error = err_txt
                # Some Live models reject optional setup fields (compression/resumption).
                # Retry once with a minimal, widely compatible setup instead of dying.
                setup_rejected = any(
                    tok in err_txt.lower()
                    for tok in ("invalid argument", "unknown field", "not supported", "400")
                )
                if not recoverable and setup_rejected and not self._minimal_setup:
                    self._minimal_setup = True
                    self.resumption_handle = None
                    recoverable = True
                    self._status("Optional Live feature unsupported — retrying with compatible setup…")
                if not recoverable or self.stop_event.is_set():
                    self._status(f"Error: {err_txt}")
                    self._emit_state("error", err_txt)
                    return
                consecutive_failures += 1
                if is_1011:
                    # A stale resumption handle is the most common cause of repeated 1011s.
                    self.resumption_handle = None
                    consecutive_1011 += 1
                    if consecutive_1011 >= 2:
                        alt = FALLBACK_LIVE_MODEL if self.model != FALLBACK_LIVE_MODEL else DEFAULT_LIVE_MODEL
                        self._status(f"Server 1011 — switching to {alt} & reconnecting…")
                        self.model = alt
                        consecutive_1011 = 0
                    else:
                        self._status(f"Server 1011 — fresh session in {backoff:.1f}s…")
                elif code == 429:
                    backoff = max(backoff, 8.0)
                    self._status("Rate limited — backing off before reconnect…")
                else:
                    self._status(f"Disconnected ({code or 'net'}) — reconnecting in {backoff:.1f}s…")
                reason = err_txt
            else:
                consecutive_failures = 0
                consecutive_1011 = 0

            # A connection that stayed healthy for several seconds earns a clean slate.
            if self._connected_since and (time.monotonic() - self._connected_since) >= STABLE_CONNECTION_S:
                backoff = 1.0
                consecutive_failures = 0
                consecutive_1011 = 0

            first_attempt = False
            self.reconnect_count += 1
            if self.stop_event.is_set():
                break
            self._status(reason)
            if self.stop_event.wait(backoff):
                break
            backoff = min(backoff * 1.6, 10.0)
            if consecutive_failures >= 6:
                backoff = 10.0
        self._emit_state("off", "Stopped.")

    async def handle_server_message(
        self,
        raw_message: str | bytes,
        ws: Any,
        audio_out_queue: asyncio.Queue[bytes] | None = None,
    ) -> None:
        """Process one JSON message from the Gemini Live server."""
        if isinstance(raw_message, bytes):
            raw_message = raw_message.decode("utf-8", errors="ignore")
        try:
            payload = json.loads(raw_message)
        except Exception as exc:
            self._status(f"Ignored malformed Live frame: {str(exc)[:80]}")
            return
        if not isinstance(payload, dict):
            return
        if payload.get("error"):
            err = payload["error"]
            code = err.get("code") if isinstance(err, dict) else None
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise GeminiLiveError(f"Live server error {code or ''}: {msg}".strip(), code=code)

        if "usageMetadata" in payload:
            self.last_usage = payload.get("usageMetadata")
        if "sessionResumptionUpdate" in payload:
            upd = payload.get("sessionResumptionUpdate") or {}
            if upd.get("newHandle"):
                self.resumption_handle = str(upd["newHandle"])
        if payload.get("goAway"):
            self.renew_requested = True
            self._status("Session renewal requested by server.")
        if "toolCallCancellation" in payload:
            ids = (payload.get("toolCallCancellation") or {}).get("ids") or []
            self.cancelled_call_ids.extend(str(i) for i in ids)
        if "setupComplete" in payload:
            self.connected = True
            self._connected_since = time.monotonic()
            label = f"Connected ({normalize_model_name(self.model)}) — speak anytime."
            self._status(label)
            self._emit_state("live", label)
            return

        if "toolCall" in payload:
            calls = (payload.get("toolCall") or {}).get("functionCalls") or []
            responses: list[dict[str, Any]] = []
            seen_batch: set[str] = set()
            did_visual_action = False
            confirmations = bool(getattr(self.settings, "confirmations", True))
            _visual_actions = {"click", "click_element", "double_click", "right_click", "move", "scroll", "type", "press", "open_app", "open_url", "play_youtube", "focus_window", "observe", "wait"}
            for call in calls:
                fn_name = str(call.get("name") or "")
                fn_id = call.get("id")
                if fn_id is not None and str(fn_id) in self.cancelled_call_ids:
                    continue
                fn_args = call.get("args") if isinstance(call.get("args"), dict) else {}
                sig = f"{fn_name}:{json.dumps(fn_args, sort_keys=True)}"
                if fn_name in _DEDUP_ACTIONS and sig in seen_batch:
                    res = {"ok": True, "verified": None, "skipped": True,
                           "result": "Skipped: the identical launch already ran this turn (no second copy opened)."}
                else:
                    seen_batch.add(sig)
                    self._status(f"Tool: {fn_name}({json.dumps(fn_args)})")
                    res = await asyncio.to_thread(
                        execute_tool_call,
                        fn_name,
                        fn_args,
                        self.orchestrator,
                        self.orchestrator.safety_gate,
                        confirmations,
                        self.on_confirm,
                    )
                    if fn_name in _visual_actions:
                        did_visual_action = True
                entry: dict[str, Any] = {"name": fn_name, "response": res}
                if fn_id is not None:
                    entry["id"] = fn_id
                responses.append(entry)
            # Send tool responses immediately — the server expects them before new
            # realtime input, otherwise it can terminate the session with 1011.
            if responses:
                await self._ws_send_safe(ws, json.dumps(build_tool_response_message(responses)))
            if did_visual_action and self.enable_vision:
                await asyncio.sleep(0.28)
                vision_lock = getattr(self, "_vision_lock", None)
                try:
                    if vision_lock is not None and vision_lock.locked():
                        pass
                    else:
                        jpeg = await asyncio.to_thread(_capture_jpeg_frame)
                        if jpeg:
                            await self._ws_send_safe(ws, json.dumps(build_video_frame_message(jpeg, "image/jpeg")))
                except GeminiLiveError:
                    raise
                except Exception:
                    pass
            return

        sc = payload.get("serverContent") or {}
        if not sc:
            return

        in_tx = (sc.get("inputTranscription") or {}).get("text")
        if in_tx:
            self._transcript("You", in_tx)
        out_tx = (sc.get("outputTranscription") or {}).get("text")
        if out_tx:
            self._transcript("Gemini", out_tx)

        model_turn = sc.get("modelTurn") or {}
        for part in model_turn.get("parts") or []:
            if "text" in part and part["text"]:
                self._transcript("Gemini", str(part["text"]))
            inline = part.get("inlineData") or {}
            mime = str(inline.get("mimeType") or "")
            data_b64 = inline.get("data")
            if data_b64 and mime.startswith("audio/pcm") and audio_out_queue is not None:
                pcm = base64.b64decode(data_b64)
                if audio_out_queue.full():
                    try:
                        audio_out_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                await audio_out_queue.put(pcm)

        if sc.get("interrupted") and audio_out_queue is not None:
            while not audio_out_queue.empty():
                try:
                    audio_out_queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

    async def run(self) -> None:
        """Connect to Gemini Live BidiGenerateContent and stream audio/vision/tools."""
        import websockets

        url = build_ws_url(self.api_key)
        loop = asyncio.get_running_loop()
        self._loop = loop
        self.connected = False
        self._connected_since = 0.0
        audio_in_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)
        audio_out_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=AUDIO_OUT_QUEUE_SIZE)
        text_queue: asyncio.Queue[str] = asyncio.Queue()
        self._text_queue = text_queue

        sd = None
        in_stream = None
        out_stream = None
        if self.enable_audio_io:
            try:
                import sounddevice as _sd

                sd = _sd
            except ImportError:
                self._status("sounddevice not installed — running text/tool mode only.")

        self._status(f"Connecting to Gemini Live ({normalize_model_name(self.model)})…")
        async with websockets.connect(
            url,
            max_size=None,
            open_timeout=15,
            close_timeout=2,
            ping_interval=20,
            ping_timeout=20,
        ) as ws:
            setup_msg = build_setup_message(
                model=self.model,
                voice=self.voice,
                system_instruction=build_system_instruction(self.enable_vision),
                response_modalities=["AUDIO"] if sd is not None else ["TEXT"],
                resumption_handle=None if self._minimal_setup else self.resumption_handle,
            )
            if self._minimal_setup:
                setup_msg["setup"].pop("contextWindowCompression", None)
            await ws.send(json.dumps(setup_msg))

            if sd is not None:
                def _on_mic(indata, frames, time_info, status):  # noqa: ARG001
                    if self.stop_event.is_set() or status:
                        return
                    def _enqueue() -> None:
                        if audio_in_queue.full():
                            try:
                                audio_in_queue.get_nowait()
                            except asyncio.QueueEmpty:
                                pass
                        try:
                            audio_in_queue.put_nowait(bytes(indata))
                        except asyncio.QueueFull:
                            pass
                    try:
                        loop.call_soon_threadsafe(_enqueue)
                    except RuntimeError:
                        pass

                in_stream = sd.RawInputStream(
                    samplerate=INPUT_SAMPLE_RATE,
                    channels=1,
                    dtype="int16",
                    blocksize=1600,  # 100 ms chunks
                    callback=_on_mic,
                )
                out_stream = sd.RawOutputStream(
                    samplerate=OUTPUT_SAMPLE_RATE,
                    channels=1,
                    dtype="int16",
                )
                in_stream.start()
                out_stream.start()

            self._ws_lock = asyncio.Lock()
            self._vision_lock = asyncio.Lock()
            setup_ready = asyncio.Event()
            speaking_until = 0.0

            async def _send_audio() -> None:
                await setup_ready.wait()
                # Flush any stale pre-setup frames
                while not audio_in_queue.empty():
                    try:
                        audio_in_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                while not self.stop_event.is_set():
                    try:
                        chunk = await asyncio.wait_for(audio_in_queue.get(), timeout=0.25)
                    except TimeoutError:
                        continue
                    # Half-duplex echo gate: suppress speaker bleed so Gemini doesn't interrupt itself
                    if time.monotonic() < speaking_until:
                        if _pcm16_rms(chunk) < 2200.0:
                            continue
                    await self._ws_send_safe(ws, json.dumps(build_audio_chunk_message(chunk)))

            async def _play_audio() -> None:
                nonlocal speaking_until
                while not self.stop_event.is_set():
                    try:
                        pcm = await asyncio.wait_for(audio_out_queue.get(), timeout=0.25)
                    except TimeoutError:
                        continue
                    if out_stream is not None:
                        dur_s = len(pcm) / float(2 * OUTPUT_SAMPLE_RATE)
                        speaking_until = max(speaking_until, time.monotonic() + dur_s + 0.35)
                        await asyncio.to_thread(out_stream.write, pcm)

            async def _send_text() -> None:
                await setup_ready.wait()
                with self._pending_lock:
                    queued = list(self._pending_texts)
                    self._pending_texts.clear()
                for msg_text in queued:
                    await self._ws_send_safe(ws, json.dumps(build_client_content_turn(msg_text)))
                while not self.stop_event.is_set():
                    try:
                        msg_text = await asyncio.wait_for(text_queue.get(), timeout=0.25)
                    except TimeoutError:
                        continue
                    await self._ws_send_safe(ws, json.dumps(build_client_content_turn(msg_text)))

            async def _send_vision() -> None:
                await setup_ready.wait()
                while not self.stop_event.is_set():
                    async with self._vision_lock:
                        jpeg = await asyncio.to_thread(_capture_jpeg_frame)
                        if jpeg and not self.stop_event.is_set():
                            await self._ws_send_safe(ws, json.dumps(build_video_frame_message(jpeg, "image/jpeg")))
                    await asyncio.sleep(1.0)

            async def _receive() -> None:
                async for msg in ws:
                    if self.stop_event.is_set():
                        break
                    if not setup_ready.is_set():
                        try:
                            raw = msg.decode("utf-8", errors="ignore") if isinstance(msg, bytes) else msg
                            if "setupComplete" in raw:
                                setup_ready.set()
                        except Exception:
                            pass
                    try:
                        await self.handle_server_message(msg, ws, audio_out_queue)
                    except GeminiLiveError:
                        raise
                    except Exception as exc:
                        self._status(f"Ignored Live message error: {str(exc)[:80]}")

            tasks = [asyncio.create_task(_receive()), asyncio.create_task(_send_text())]
            if sd is not None:
                tasks.append(asyncio.create_task(_send_audio()))
                tasks.append(asyncio.create_task(_play_audio()))
            if self.enable_vision:
                tasks.append(asyncio.create_task(_send_vision()))

            try:
                while not self.stop_event.is_set():
                    done, _ = await asyncio.wait(tasks, timeout=0.25, return_when=asyncio.FIRST_COMPLETED)
                    if done:
                        for t in done:
                            exc = t.exception()
                            if exc:
                                raise exc
                        break
            finally:
                for t in tasks:
                    t.cancel()
                if in_stream is not None:
                    try:
                        in_stream.stop()
                        in_stream.close()
                    except Exception:
                        pass
                if out_stream is not None:
                    try:
                        out_stream.stop()
                        out_stream.close()
                    except Exception:
                        pass
                self.connected = False
                self._connected_since = 0.0
                self._text_queue = None
                self._loop = None
                if self.stop_event.is_set():
                    self._status("Disconnected.")
