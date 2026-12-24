"""Entry point for GhostHands — pure-Python voice & vision desktop automation agent."""

from __future__ import annotations

import argparse
import os

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
import statistics
import sys
import time

from ai.orchestrator import AgentOrchestrator
from ai.providers import fetch_models
from ai.voice import check_microphone
from os_control.screen_capture import capture_screen_base64, list_ui_elements
from settings_store import load_settings


def _run_doctor() -> int:
    s = load_settings()
    mic_ok, mic_msg = check_microphone()
    scr_ok = capture_screen_base64() is not None
    uia = list_ui_elements(timeout_s=0.6, limit=5)
    print(f"[Doctor] Microphone: {'OK' if mic_ok else 'WARN'} - {mic_msg}")
    print(f"[Doctor] Screen Capture: {'OK' if scr_ok else 'WARN'}")
    print(f"[Doctor] UI Automation: {'OK' if uia else 'WARN'} ({len(uia)} elements)")
    print(f"[Doctor] Provider: {s.provider} ({s.base_url}) | Model: {s.model} | Key: {'set' if s.api_key else 'empty'}")
    try:
        models = fetch_models(s.base_url, api_key=s.api_key, use_cache=False)
        print(f"[Doctor] Model Catalog: OK ({len(models)} models reachable)")
    except Exception as exc:
        print(f"[Doctor] Model Catalog: WARN ({exc})")
    return 0


def _run_bench() -> int:
    samples = []
    for _ in range(5):
        t0 = time.perf_counter()
        capture_screen_base64()
        samples.append((time.perf_counter() - t0) * 1000.0)
    med = statistics.median(samples)
    p95 = max(samples)
    print(f"[Bench] Screen Capture (5 runs): median={med:.1f}ms, p95={p95:.1f}ms")
    return 0



def _run_voice_test() -> int:
    import time as _t

    from ai.voice import VoiceRecorder, compute_rms, transcribe_wav

    s = load_settings()
    mic_ok, mic_msg = check_microphone()
    print(f"[VoiceTest] Mic: {'OK' if mic_ok else 'FAIL'} - {mic_msg}")
    if not mic_ok:
        return 1
    rec = VoiceRecorder()
    print("[VoiceTest] Recording 3 seconds — speak now (e.g. 'open camera')...")
    rec.start(on_error=lambda e: print(f"[VoiceTest] Record error: {e}"))
    _t.sleep(3.0)
    wav = rec.stop_and_get_wav()
    rms = compute_rms(wav[44:])
    print(f"[VoiceTest] Captured {len(wav)} bytes | RMS={rms:.1f}")
    txt = transcribe_wav(
        wav,
        base_url=s.base_url,
        api_key=s.api_key,
        language=getattr(s, "voice_language", "en"),
        whisper_model=getattr(s, "whisper_model", "whisper-1"),
    )
    print(f"[VoiceTest] TRANSCRIPT: {txt!r}")
    return 0



def _run_gemini_live(model: str = "gemini-live-1", voice: str = "Aoede", enable_vision: bool = False) -> int:
    from ai.gemini_live import GeminiLiveSession, resolve_api_key

    s = load_settings()
    key = resolve_api_key(s)
    if not key:
        print("[GeminiLive] Missing API key. Set GEMINI_API_KEY or save your Gemini API key in Settings.")
        return 1
    session = GeminiLiveSession(
        settings=s,
        api_key=key,
        model=model,
        voice=voice,
        enable_vision=enable_vision,
        on_status=lambda m: print(f"[GeminiLive] {m}"),
        on_transcript=lambda role, text: print(f"[{role}] {text}"),
    )
    try:
        session.run_blocking()
    except KeyboardInterrupt:
        session.stop()
        print("\n[GeminiLive] Stopped.")
    return 0


def main() -> int:
    from os_control.input_controller import _ensure_dpi_aware

    _ensure_dpi_aware()
    parser = argparse.ArgumentParser(description="GhostHands — voice & vision desktop automation agent")
    parser.add_argument("--cli", type=str, default="", help="Run a single command/task in CLI mode")
    parser.add_argument("--vision", action="store_true", help="Attach a screenshot in CLI mode")
    parser.add_argument("--doctor", action="store_true", help="Check mic, screen, UIA, and model catalog")
    parser.add_argument("--models", action="store_true", help="List available models for current provider")
    parser.add_argument("--bench", action="store_true", help="Benchmark screen capture latency")
    parser.add_argument("--voice-test", action="store_true", help="Record 3s from mic and diagnose transcription")
    parser.add_argument("--live", action="store_true", help="Start real-time Gemini Live voice + tool session")
    parser.add_argument("--live-model", type=str, default="gemini-live-1", help="Gemini Live model (default: gemini-live-1, fallback: gemini-4-live)")
    parser.add_argument("--live-voice", type=str, default="Aoede", help="Gemini Live preset voice (Puck, Charon, Kore, Fenrir, Aoede)")
    parser.add_argument("--live-vision", action="store_true", help="Stream 1 FPS screen frames to Gemini Live")
    parser.add_argument("--orb", action="store_true", help="Launch GhostHands in compact orb mode")
    parser.add_argument("--light", action="store_true", help="Launch GhostHands UI in warm cream Light theme")
    parser.add_argument("--mcp", action="store_true", help="Run local stdio JSON-RPC 2.0 MCP server")
    args = parser.parse_args()

    if args.doctor:
        return _run_doctor()
    if args.bench:
        return _run_bench()
    if args.voice_test:
        return _run_voice_test()
    if args.mcp:
        from base.mcp_server import serve_stdio
        return serve_stdio(load_settings())
    if args.live:
        return _run_gemini_live(model=args.live_model, voice=args.live_voice, enable_vision=args.live_vision)
    if args.models:
        s = load_settings()
        for m in fetch_models(s.base_url, api_key=s.api_key, use_cache=False):
            print(m)
        return 0

    if args.cli:
        settings = load_settings()
        orch = AgentOrchestrator(settings)
        res = orch.run_task(args.cli, use_vision=args.vision, on_status=print)
        print(res.get("reply", "Done."))
        return 0

    try:
        from ui.ghosthands_bar_ui import launch_ghosthands_bar_ui
    except ImportError as exc:
        print(f"[GhostHands] PySide6 is required for the UI: {exc}")
        return 1

    launch_ghosthands_bar_ui(
        theme_mode="light" if args.light else "dark",
        orb_mode=bool(args.orb),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
