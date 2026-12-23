"""Voice input/output for GhostHands (Windows, free, no API key).

Uses built-in Windows Speech APIs via PowerShell/.NET:
- STT: System.Speech.Recognition (dictation grammar)
- TTS: System.Speech.Synthesis

This keeps voice free and local to Windows.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass
class VoiceResult:
    text: str
    confidence: float = 1.0
    ok: bool = True
    message: str = ""


def is_voice_available() -> bool:
    """Voice is available on Windows systems with PowerShell and .NET speech assemblies."""
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Speech; 'ok'"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return cp.returncode == 0 and "ok" in cp.stdout.lower()
    except Exception:
        return False


def speak(text: str) -> None:
    """Speak text using Windows built-in SAPI TTS."""
    safe = text.replace("'", "''")
    cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe}');"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def listen_once(timeout_seconds: int = 8) -> VoiceResult:
    """Listen once using Windows built-in speech recognition.

    Returns recognized text. Requires Windows speech components and microphone access.
    """
    ps = f"""
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$engine.SetInputToDefaultAudioDevice()
$grammar = New-Object System.Speech.Recognition.DictationGrammar
$engine.LoadGrammar($grammar)
$result = $engine.Recognize([TimeSpan]::FromSeconds({int(timeout_seconds)}))
if ($result -ne $null) {{ $result.Text }} else {{ '' }}
"""
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=timeout_seconds + 10,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return VoiceResult(text="", confidence=0.0, ok=False, message=f"Voice recognition failed: {exc}")

    text = (cp.stdout or "").strip()
    if cp.returncode != 0 and not text:
        err = (cp.stderr or "").strip()
        return VoiceResult(text="", confidence=0.0, ok=False, message=err or "Voice recognition unavailable.")
    if not text:
        return VoiceResult(text="", confidence=0.0, ok=False, message="No speech detected.")
    return VoiceResult(text=text, confidence=1.0, ok=True, message="Recognized speech.")
