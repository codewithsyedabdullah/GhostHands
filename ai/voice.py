"""100% Python Voice Capture, Continuous VAD Listener, and Speech-to-Text."""

from __future__ import annotations

import io
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
from collections import deque
from collections.abc import Callable
from typing import Any

from ai.providers import normalize_base_url


def check_microphone() -> tuple[bool, str]:
    """Check if a working microphone backend is available."""
    try:
        import sounddevice as sd  # type: ignore

        devices = sd.query_devices()
        inputs = [d for d in devices if d.get("max_input_channels", 0) > 0]
        if inputs:
            return True, f"Ready ({inputs[0].get('name', 'Default Mic')})"
        return False, "No input microphone detected."
    except Exception:
        pass
    try:
        import speech_recognition as sr  # type: ignore

        mics = sr.Microphone.list_microphone_names()
        if mics:
            return True, f"Ready ({mics[0]})"
        return False, "No input microphone detected."
    except Exception as exc:
        return False, f"Install sounddevice or SpeechRecognition ({exc})"


def _pcm_to_wav_bytes(pcm_int16: bytes, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_int16)
    return buf.getvalue()


_DESKTOP_STT_PROMPT = (
    "Desktop voice commands: open Camera, Chrome, YouTube, Notepad, VS Code, Spotify, WhatsApp, put name on my head, overlay text on screen, clear overlay, "
    "Word, Excel, PowerPoint, Calculator, Settings, Downloads, scroll down, scroll up, "
    "full screen, click, search, new tab, close tab, play, pause."
)


def _transcribe_openai_compatible(
    wav_bytes: bytes,
    base_url: str,
    api_key: str,
    model: str = "whisper-1",
    language: str = "en",
) -> str:
    root = normalize_base_url(base_url)
    boundary = f"----GhostHandsBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="model"\r\n\r\n',
        model.encode("utf-8") + b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="prompt"\r\n\r\n',
        _DESKTOP_STT_PROMPT.encode("utf-8") + b"\r\n",
    ]
    if language and language.strip().lower() != "auto":
        parts.extend([
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="language"\r\n\r\n',
            language.strip().split("-")[0].encode("utf-8") + b"\r\n",
        ])
    parts.extend([
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="file"; filename="voice.wav"\r\n',
        b"Content-Type: audio/wav\r\n\r\n",
        wav_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    body = b"".join(parts)
    req = urllib.request.Request(f"{root}/audio/transcriptions", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    req.add_header("User-Agent", "GhostHands/7.0")
    if api_key.strip():
        req.add_header("Authorization", f"Bearer {api_key.strip()}")

    with urllib.request.urlopen(req, timeout=25.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(data.get("text") or "").strip()


_WHISPER_CACHE: dict[str, Any] = {}



def _wav_bytes_to_float32(wav_bytes: bytes):
    """Decode mono/stereo int16 WAV bytes directly into a normalized 1D float32 numpy array (no PyAV)."""
    import numpy as np  # type: ignore

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sampwidth != 2:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth}")
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if samples.size > 0:
        # Remove DC offset and boost quiet laptop mics to clean 0.90 peak for accurate Whisper decoding
        samples = samples - float(np.mean(samples))
        peak = float(np.max(np.abs(samples)))
        if 1e-4 < peak < 0.85:
            samples = np.clip(samples * (0.90 / peak), -1.0, 1.0)
    return samples


_VALID_LOCAL_WHISPER = {"tiny", "tiny.en", "base", "base.en", "small", "small.en", "medium", "medium.en"}


def _get_whisper_model(cls, model_name: str = "base", allow_download: bool = False):
    chosen = model_name if model_name in _VALID_LOCAL_WHISPER else "base"
    if chosen in _WHISPER_CACHE:
        return _WHISPER_CACHE[chosen]
    last_err: Exception | None = None
    modes = (True, False) if allow_download else (True,)
    for candidate in (chosen, "tiny", "base"):
        for ctype in ("int8", "default"):
            for offline in modes:
                try:
                    kwargs = {"device": "cpu", "compute_type": ctype}
                    if offline:
                        kwargs["local_files_only"] = True
                    _WHISPER_CACHE[chosen] = cls(candidate, **kwargs)
                    return _WHISPER_CACHE[chosen]
                except Exception as exc:
                    last_err = exc
    raise last_err or RuntimeError("Whisper model not cached locally")


def transcribe_wav(
    wav_bytes: bytes,
    base_url: str = "",
    api_key: str = "",
    language: str = "en",
    whisper_model: str = "whisper-1",
) -> str:
    """Transcribe WAV audio with clear per-backend diagnostics (never silently swallows errors)."""
    errors: list[str] = []
    lang = None if not language or language.strip().lower() == "auto" else language.strip().split("-")[0]

    # Backend 1: OpenAI-compatible /audio/transcriptions (only when base_url & api_key are configured)
    if base_url.strip() and api_key.strip():
        try:
            text = _transcribe_openai_compatible(
                wav_bytes,
                base_url,
                api_key,
                model=whisper_model or "whisper-1",
                language=language or "en",
            )
            if text:
                print(f"[Voice] API STT OK: {text!r}")
                return text
        except urllib.error.HTTPError as exc:
            errors.append(f"API HTTP {exc.code}")
        except Exception as exc:
            errors.append(f"API: {exc}")

    # Backend 2: Local faster-whisper (PyAV-free normalized float32 numpy array)
    try:
        from faster_whisper import WhisperModel  # type: ignore

        audio_f32 = _wav_bytes_to_float32(wav_bytes)
        if audio_f32.size > 0:
            model = _get_whisper_model(WhisperModel, model_name=whisper_model or "base")
            segments, _ = model.transcribe(
                audio_f32,
                language=lang,
                beam_size=5,
                temperature=0.0,
                condition_on_previous_text=False,
                initial_prompt=_DESKTOP_STT_PROMPT,
                vad_filter=False,
            )
            text = " ".join(seg.text.strip() for seg in segments).strip()
            if text:
                print(f"[Voice] Whisper OK: {text!r}")
                return text
            errors.append("Whisper returned empty text")
    except Exception as exc:
        errors.append(f"Whisper: {exc}")

    # Backend 3: SpeechRecognition (Google Web Speech API — works free with zero API key!)
    try:
        import speech_recognition as sr  # type: ignore

        sr_lang = "en-US" if not lang else (f"{lang}-US" if lang == "en" else lang)
        recognizer = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(wav_bytes)) as src:
            audio = recognizer.record(src)
        text = recognizer.recognize_google(audio, language=sr_lang).strip()
        if text:
            print(f"[Voice] Google STT OK: {text!r}")
            return text
        errors.append("Google STT returned empty text")
    except Exception as exc:
        errors.append(f"Google STT: {exc}")

    detail = " | ".join(errors) if errors else "no speech backend available"
    print(f"[Voice] FAILED: {detail}")
    raise RuntimeError(f"Voice transcription failed ({detail})")


_HALLUCINATION_PHRASES = frozenset({
    "thanks for watching", "thank you for watching",
    "bye bye", "goodbye", "subscribe", "like and subscribe",
    "no", "no no no", "uh", "uh huh", "um", "hmm", "mhm", "huh", "you", "thank you",
    "okay", "ok", "yes", "yeah", "hi", "hello", "bye", "sorry", "wait", "what",
    "okay let's go", "ok let's go", "okay lets go", "let's go",
    "your voice sounds", "your voice sound",
})


def clean_transcript(text: str) -> str:
    """Reject common Whisper/STT noise hallucinations before executing commands."""
    import re
    from collections import Counter

    clean = " ".join((text or "").split()).strip()
    if not clean:
        return ""
    words = re.findall(r"[a-z0-9']+", clean.lower())
    if not words:
        return ""
    flat = " ".join(words)
    if flat in _HALLUCINATION_PHRASES:
        return ""
    if len(words) >= 5:
        top_word, top_count = Counter(words).most_common(1)[0]
        if top_count >= 4 and top_count / len(words) > 0.32:
            return ""
    return clean


def strip_wake_word(text: str, wake_word: str = "hey ghosthands") -> str | None:
    """Return the command after a wake word, tolerating common STT mishearings."""
    import re

    phrase = " ".join((wake_word or "hey ghosthands").lower().split())
    core = phrase
    for lead in ("hey ", "okay ", "ok ", "hi ", "yo "):
        if core.startswith(lead):
            core = core[len(lead):]
            break
    core_words = [w for w in re.findall(r"[a-z0-9]+", core) if w]
    if core == "ghosthands":
        core_pattern = r"ghost\s*hands?"
    elif core_words:
        core_pattern = r"\s*".join(re.escape(w) for w in core_words)
    else:
        core_pattern = re.escape(core or "ghosthands")

    lead_pattern = r"(?:(?:hey|okay|ok|hi|yo)\s+)?"
    pattern = r"\b" + lead_pattern + core_pattern + r"\b"
    clean = " ".join((text or "").split()).strip()
    match = re.search(pattern, clean.lower())
    if match:
        return clean[match.end():].strip(" ,.:;!?-") or ""
    return None


def compute_rms(pcm_bytes: bytes) -> float:
    """Compute RMS energy of int16 mono PCM bytes (pure Python/numpy)."""
    if not pcm_bytes:
        return 0.0
    try:
        import numpy as np  # type: ignore

        arr = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        if arr.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(arr * arr)))
    except Exception:
        import array

        samples = array.array("h")
        samples.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
        if not samples:
            return 0.0
        return (sum(s * s for s in samples) / len(samples)) ** 0.5


class ContinuousVoiceListener:
    """Always-on VAD listener that auto-fires when the user finishes speaking."""

    def __init__(
        self,
        sample_rate: int = 16000,
        speech_threshold: float = 420.0,
        silence_duration_s: float = 1.1,
        min_speech_s: float = 0.45,
    ) -> None:
        self.sample_rate = sample_rate
        self.speech_threshold = speech_threshold
        self.silence_duration_s = silence_duration_s
        self.min_speech_s = min_speech_s
        self.noise_floor = 45.0
        self._running = False
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(
        self,
        on_utterance: Callable[[bytes], None],
        on_speech_start: Callable[[], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> None:
        if self._running:
            return
        self._running = True
        chunk_samples = int(self.sample_rate * 0.1)  # 100ms chunks
        silence_chunks_needed = max(3, int(self.silence_duration_s / 0.1))
        min_speech_chunks = max(2, int(self.min_speech_s / 0.1))

        def _worker() -> None:
            try:
                import numpy as np  # type: ignore
                import sounddevice as sd  # type: ignore

                speaking = False
                silent_chunks = 0
                speech_chunks = 0
                cooldown_until = 0.0
                frames: list[bytes] = []
                rms_values: list[float] = []
                preroll: deque[bytes] = deque(maxlen=3)  # 300ms pre-roll prevents clipping first syllable

                with sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                    blocksize=chunk_samples,
                ) as stream:
                    while self._running:
                        data, _ = stream.read(chunk_samples)
                        pcm = np.asarray(data, dtype="int16").tobytes()
                        # Ignore mic input while GhostHands TTS is speaking (+ cooldown tail)
                        if is_speaking():
                            speaking = False
                            speech_chunks = 0
                            silent_chunks = 0
                            frames = []
                            rms_values = []
                            preroll.clear()
                            if on_level:
                                try:
                                    on_level(0.05)
                                except Exception:
                                    pass
                            continue
                        rms = compute_rms(pcm)
                        if on_level:
                            try:
                                on_level(min(1.0, max(0.05, rms / 2400.0)))
                            except Exception:
                                pass

                        # Adapt to the room's ambient noise so a TV/fan doesn't trigger commands.
                        if not speaking and rms < self.speech_threshold * 0.8:
                            self.noise_floor = min(400.0, self.noise_floor * 0.98 + rms * 0.02)
                        threshold = max(self.speech_threshold, self.noise_floor * 3.2)
                        now = time.monotonic()

                        if rms >= threshold and now >= cooldown_until:
                            speech_chunks += 1
                            if not speaking and speech_chunks >= 2:
                                speaking = True
                                frames = list(preroll)
                                rms_values = []
                                if on_speech_start:
                                    on_speech_start()
                            if speaking:
                                silent_chunks = 0
                                frames.append(pcm)
                                rms_values.append(rms)
                        elif speaking:
                            speech_chunks = 0
                            frames.append(pcm)
                            silent_chunks += 1
                            if silent_chunks >= silence_chunks_needed:
                                speaking = False
                                avg_rms = sum(rms_values) / max(1, len(rms_values))
                                # Drop quiet room noise / distant TV before spending STT calls.
                                if (
                                    len(frames) >= min_speech_chunks + 1
                                    and avg_rms >= max(140.0, self.noise_floor * 1.8)
                                ):
                                    raw_pcm = b"".join(frames)
                                    wav_bytes = _pcm_to_wav_bytes(raw_pcm, self.sample_rate)
                                    print(f"[Voice] Heard speech ({len(frames)*100}ms, RMS={avg_rms:.0f}) — decoding...")
                                    cooldown_until = now + 0.35
                                    threading.Thread(
                                        target=on_utterance, args=(wav_bytes,), daemon=True
                                    ).start()
                                frames = []
                                rms_values = []
                                silent_chunks = 0
                        else:
                            speech_chunks = 0
                            preroll.append(pcm)
            except Exception as exc:
                self._running = False
                if on_error:
                    on_error(f"Microphone error: {exc}")

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None


class VoiceRecorder:
    """Single-utterance push-to-talk recorder (also kept for compatibility)."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._recording = False
        self._frames: list[bytes] = []
        self._thread: threading.Thread | None = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self, on_error: Callable[[str], None] | None = None) -> None:
        if self._recording:
            return
        self._frames = []
        self._recording = True

        def _worker() -> None:
            try:
                import numpy as np  # type: ignore
                import sounddevice as sd  # type: ignore

                with sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                ) as stream:
                    while self._recording:
                        data, _ = stream.read(1024)
                        self._frames.append(np.asarray(data, dtype="int16").tobytes())
            except Exception as exc:
                self._recording = False
                if on_error:
                    on_error(f"Microphone error: {exc}")

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()

    def stop_and_get_wav(self) -> bytes:
        self._recording = False
        if self._thread:
            self._thread.join(timeout=1.5)
        pcm = b"".join(self._frames)
        if not pcm:
            raise RuntimeError("No audio recorded from microphone.")
        return _pcm_to_wav_bytes(pcm, sample_rate=self.sample_rate)


_SPEAK_LOCK = threading.Lock()
_SPEAKING_EVENT = threading.Event()
_SPEAKING_UNTIL = 0.0
_SPEAK_GEN = 0
_LIVE_AUDIO_ACTIVE = False


def set_live_audio_active(active: bool) -> None:
    """When Gemini Live owns audio output, suppress offline SAPI TTS completely."""
    global _LIVE_AUDIO_ACTIVE
    _LIVE_AUDIO_ACTIVE = bool(active)
    if _LIVE_AUDIO_ACTIVE:
        stop_speaking()


def _pick_sapi_us_voice(speaker) -> None:
    """Prefer an en-US voice so Windows doesn't randomly switch to a locale accent."""
    try:
        voices = speaker.GetVoices()
        preferred = ("aria", "jenny", "zira", "mark", "david", "guy")
        best = None
        for i in range(voices.Count):
            v = voices.Item(i)
            desc = (v.GetDescription() or "").lower()
            if any(p in desc for p in preferred):
                best = v
                break
            if best is None and ("english (united states)" in desc or "en-us" in desc):
                best = v
        if best is not None:
            speaker.Voice = best
    except Exception:
        pass


def is_speaking(cooldown_s: float = 0.0) -> bool:
    """Return True while TTS is actively speaking or within its post-speech echo cooldown."""
    if _SPEAKING_EVENT.is_set():
        return True
    return time.monotonic() < (_SPEAKING_UNTIL + max(0.0, cooldown_s))


def stop_speaking() -> None:
    """Bump speaking generation so queued/stale TTS utterances skip cleanly."""
    global _SPEAK_GEN, _SPEAKING_UNTIL
    _SPEAK_GEN += 1
    _SPEAKING_EVENT.clear()
    _SPEAKING_UNTIL = time.monotonic() + 0.15


def speak_reply(text: str) -> None:
    """Speak a reply aloud serially offline via Windows SAPI or pyttsx3 with echo gating."""
    global _SPEAK_GEN
    if _LIVE_AUDIO_ACTIVE:
        return
    cleaned = (text or "").strip()[:260]
    if not cleaned:
        return
    with _SPEAK_LOCK:
        _SPEAK_GEN += 1
        my_gen = _SPEAK_GEN

    def _worker() -> None:
        global _SPEAKING_UNTIL
        with _SPEAK_LOCK:
            if my_gen != _SPEAK_GEN:
                return
            _SPEAKING_EVENT.set()
            try:
                try:
                    import win32com.client  # type: ignore

                    speaker = win32com.client.Dispatch("SAPI.SpVoice")
                    _pick_sapi_us_voice(speaker)
                    speaker.Speak(cleaned)
                    return
                except Exception:
                    pass
                try:
                    import pyttsx3  # type: ignore

                    eng = pyttsx3.init()
                    eng.say(cleaned)
                    eng.runAndWait()
                except Exception:
                    pass
            finally:
                _SPEAKING_EVENT.clear()
                _SPEAKING_UNTIL = time.monotonic() + 0.55

    threading.Thread(target=_worker, daemon=True).start()
