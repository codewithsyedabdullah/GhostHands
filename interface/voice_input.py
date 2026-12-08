"""Voice input/output for GhostHands.

Speech-to-text engines (GHOSTHANDS_STT_ENGINE = auto | whisper | windows):

* whisper  - records from the microphone with automatic start/stop (silence
             detection) and sends the audio to an OpenAI-compatible
             /audio/transcriptions endpoint (Whisper). Far more accurate than
             Windows dictation. Needs LLM_API_KEY and `sounddevice`.
* windows  - built-in System.Speech dictation (free, offline, less accurate).
* auto     - whisper when a key + sounddevice are available, else windows.

Text-to-speech always uses Windows SAPI (free).
"""

from __future__ import annotations

import io
import math
import os
import re
import subprocess
import time
import wave
from array import array
from dataclasses import dataclass

SAMPLE_RATE = 16000
BLOCK_FRAMES = 1600  # 0.1 s
STT_PROMPT = (
    "Computer voice commands: open notepad, write hello, search google for, "
    "calculate, take a screenshot, open youtube, volume up, create a file named."
)


@dataclass
class VoiceResult:
    text: str
    confidence: float = 1.0
    ok: bool = True
    message: str = ""
    engine: str = ""


# ------------------------------------------------------------------ helpers
def rms_int16(block: bytes) -> float:
    """Root-mean-square loudness of little-endian int16 PCM."""
    samples = array("h")
    samples.frombytes(block[: len(block) - (len(block) % 2)])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def pcm_to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def clean_transcript(text: str) -> str:
    """Tidy speech-to-text output so the command parser sees clean text."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    t = re.sub(r"^(?:hey |ok |okay )?(?:ghost ?hands?|computer)[,:]?\s+", "", t, flags=re.I)
    return t


class SilenceDetector:
    """Decides when a spoken command starts and ends from block loudness."""

    def __init__(self, calibration_blocks: int = 4, end_silence_s: float = 1.2, min_threshold: float = 350.0) -> None:
        self.calibration_blocks = calibration_blocks
        self.end_blocks = int(end_silence_s * SAMPLE_RATE / BLOCK_FRAMES)
        self.min_threshold = min_threshold
        self._ambient: list[float] = []
        self.threshold = min_threshold
        self.started = False
        self._quiet = 0

    def feed(self, level: float) -> bool:
        """Feed one block's RMS. Returns True when the utterance is finished."""
        if len(self._ambient) < self.calibration_blocks:
            self._ambient.append(level)
            if len(self._ambient) == self.calibration_blocks:
                ambient = sum(self._ambient) / len(self._ambient)
                self.threshold = max(self.min_threshold, ambient * 3.0)
            return False
        if level >= self.threshold:
            self.started = True
            self._quiet = 0
            return False
        if self.started:
            self._quiet += 1
            return self._quiet >= self.end_blocks
        return False


def sounddevice_available() -> bool:
    try:
        import sounddevice  # noqa: F401  # type: ignore
    except Exception:
        return False
    return True


def record_utterance(timeout_seconds: float = 10.0, max_seconds: float = 20.0, on_level=None) -> bytes | None:
    """Record one spoken command. Returns PCM bytes, or None if nobody spoke."""
    import sounddevice as sd  # type: ignore

    detector = SilenceDetector()
    chunks: list[bytes] = []
    pre_roll: list[bytes] = []
    started_at = time.monotonic()
    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK_FRAMES) as stream:
        while True:
            data, _ = stream.read(BLOCK_FRAMES)
            block = bytes(data)
            level = rms_int16(block)
            if on_level:
                on_level(level, detector.threshold)
            done = detector.feed(level)
            if detector.started:
                chunks.extend(pre_roll)
                pre_roll.clear()
                chunks.append(block)
            else:
                pre_roll.append(block)
                pre_roll[:] = pre_roll[-3:]  # keep 0.3 s so first syllables are not clipped
            elapsed = time.monotonic() - started_at
            if done or elapsed > max_seconds:
                break
            if not detector.started and elapsed > timeout_seconds:
                return None
    return b"".join(chunks) if chunks else None


def _stt_settings() -> tuple[str, str, str]:
    key = os.getenv("LLM_API_KEY", "")
    base = (os.getenv("GHOSTHANDS_STT_BASE_URL") or os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    from agent.llm_provider import resolve_stt_model

    model = resolve_stt_model(base, os.getenv("GHOSTHANDS_STT_MODEL", "whisper-1"))
    return key, base, model


def transcribe_wav(wav_bytes: bytes) -> VoiceResult:
    """Send audio to an OpenAI-compatible Whisper endpoint."""
    key, base, model = _stt_settings()
    if not key:
        return VoiceResult("", 0.0, False, "No API key set (open Settings).", "whisper")
    try:
        import requests

        resp = requests.post(
            f"{base}/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": ("speech.wav", wav_bytes, "audio/wav")},
            data={"model": model, "prompt": STT_PROMPT, "language": os.getenv("GHOSTHANDS_STT_LANGUAGE", "en")},
            timeout=60,
        )
        resp.raise_for_status()
        text = clean_transcript(resp.json().get("text", ""))
    except Exception as exc:  # noqa: BLE001 - never include the key in messages
        from agent.llm_provider import http_error_detail

        return VoiceResult("", 0.0, False, f"Whisper transcription failed: {http_error_detail(exc)}", "whisper")
    if not text:
        return VoiceResult("", 0.0, False, "No speech detected.", "whisper")
    return VoiceResult(text, 1.0, True, "Recognized speech (Whisper).", "whisper")


# --------------------------------------------------------- Windows fallback
def is_voice_available() -> bool:
    """True if some speech-to-text engine can be used."""
    if os.getenv("LLM_API_KEY") and sounddevice_available():
        return True
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Speech; 'ok'"],
            capture_output=True, text=True, timeout=10, check=False,
        )
        return cp.returncode == 0 and "ok" in cp.stdout.lower()
    except Exception:
        return False


def _powershell_quote(text: str) -> str:
    """Escape a string for safe interpolation into a single-quoted PowerShell string."""
    return text.replace("'", "''")


def speak(text: str) -> None:
    """Speak text using Windows built-in SAPI TTS with a free American voice.

    Enumerates installed voices and prefers a premium American English voice
    (e.g. Microsoft David Desktop / Microsoft Zira Desktop) so GhostHands
    sounds natural with no API key and no network. Falls back to the default
    voice if no US voice is found.
    """
    safe = _powershell_quote(text)
    voice_name = os.getenv("GHOSTHANDS_VOICE", "").strip()
    prefer_us = os.getenv("GHOSTHANDS_PREFER_US_VOICE", "true").lower() == "true"
    cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        + (
            f"$s.SelectVoice('{_powershell_quote(voice_name)}'); "
            if voice_name
            else (
                "if ('$true' -eq '$prefer') { "
                "$voices = $s.GetInstalledVoices(); "
                "$us = $voices | Where-Object { $_.VoiceInfo.Culture.Name -eq 'en-US' }; "
                "if ($us.Count -gt 0) { $s.SelectVoice($us[0].VoiceInfo.Name) }; "
                "} "
            )
        )
        + f"$s.Speak('{safe}');"
    )
    if prefer_us:
        cmd = cmd.replace("$prefer", "$true")
    else:
        cmd = cmd.replace("$prefer", "$false")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=30, check=False)
    except Exception:  # noqa: BLE001 - speech is best-effort, never crash the UI
        return


def _listen_windows(timeout_seconds: int) -> VoiceResult:
    ps = f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$engine.SetInputToDefaultAudioDevice()
$engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds({int(timeout_seconds)})
$engine.BabbleTimeout = [TimeSpan]::FromSeconds(4)
$engine.EndSilenceTimeout = [TimeSpan]::FromSeconds(1.0)
$engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromSeconds(1.5)
$engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$result = $engine.Recognize([TimeSpan]::FromSeconds({int(timeout_seconds) + 8}))
if ($result -ne $null) {{ $result.Text }} else {{ '' }}
"""
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, encoding="utf-8", timeout=timeout_seconds + 20, check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return VoiceResult("", 0.0, False, f"Windows speech failed: {exc}", "windows")
    text = clean_transcript(cp.stdout or "")
    if cp.returncode != 0 and not text:
        return VoiceResult("", 0.0, False, (cp.stderr or "").strip() or "Windows speech unavailable.", "windows")
    if not text:
        return VoiceResult("", 0.0, False, "No speech detected.", "windows")
    return VoiceResult(text, 0.7, True, "Recognized speech (Windows).", "windows")


def pick_engine() -> str:
    wanted = os.getenv("GHOSTHANDS_STT_ENGINE", "auto").lower()
    if wanted in ("whisper", "windows"):
        return wanted
    return "whisper" if os.getenv("LLM_API_KEY") and sounddevice_available() else "windows"


def listen_once(timeout_seconds: int = 10, on_level=None) -> VoiceResult:
    """Listen for one command and return the transcript."""
    engine = pick_engine()
    if engine == "whisper":
        if not sounddevice_available():
            return VoiceResult("", 0.0, False, "Install the microphone package: pip install sounddevice", "whisper")
        try:
            pcm = record_utterance(timeout_seconds=timeout_seconds, on_level=on_level)
        except Exception as exc:  # noqa: BLE001
            return VoiceResult("", 0.0, False, f"Microphone error: {exc}", "whisper")
        if not pcm:
            return VoiceResult("", 0.0, False, "No speech detected. Check your microphone.", "whisper")
        return transcribe_wav(pcm_to_wav(pcm))
    return _listen_windows(timeout_seconds)
