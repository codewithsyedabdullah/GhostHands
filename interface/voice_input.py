"""Optional voice input placeholder.

Voice is opt-in. When enabled, speech-to-text should feed the same
validated planner pipeline as typed text.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class VoiceResult:
    text: str
    confidence: float = 0.0


def is_voice_available() -> bool:
    try:
        import speech_recognition  # noqa: F401

        return True
    except Exception:
        return False


def listen_once() -> VoiceResult:
    """Placeholder: real implementation will capture microphone audio and transcribe it.

    Raises RuntimeError when voice dependencies are not installed.
    """
    raise RuntimeError(
        "Voice input not configured. Install optional voice dependencies and enable it in .env."
    )
