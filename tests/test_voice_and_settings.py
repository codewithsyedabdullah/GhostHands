"""Voice helpers (no microphone needed) and the settings store."""

import io
import math
import wave
from array import array

from interface import settings_store
from interface.voice_input import SilenceDetector, clean_transcript, pcm_to_wav, rms_int16


def _tone(amplitude, blocks=1):
    samples = array("h", [int(amplitude * math.sin(i / 5)) for i in range(1600 * blocks)])
    return samples.tobytes()


def test_rms_silence_vs_speech():
    assert rms_int16(_tone(0)) == 0
    assert rms_int16(_tone(8000)) > 4000


def test_pcm_to_wav_roundtrip():
    pcm = _tone(1000, blocks=2)
    with wave.open(io.BytesIO(pcm_to_wav(pcm)), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        assert w.readframes(w.getnframes()) == pcm


def test_silence_detector_waits_for_speech_then_stops():
    d = SilenceDetector(calibration_blocks=2, end_silence_s=0.3)
    levels = [50, 50] + [40] * 5 + [4000] * 6 + [40] * 3
    finished = [d.feed(level) for level in levels]
    assert not any(finished[:13])  # never ends before / during speech
    assert finished[-1] is True and d.started


def test_silence_detector_never_starts_on_noise_only():
    d = SilenceDetector(calibration_blocks=2, end_silence_s=0.3)
    assert not any(d.feed(60) for _ in range(50)) and not d.started


def test_clean_transcript():
    assert clean_transcript("  open   notepad ") == "open notepad"
    assert clean_transcript("Hey GhostHands, open notepad") == "open notepad"


def test_save_env_updates_in_place_and_keeps_comments(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# my settings\nLLM_PROVIDER=mock\nOTHER=1\n")
    settings_store.save_env({"LLM_PROVIDER": "openai", "LLM_API_KEY": "sk-abc"}, env, apply_to_process=False)
    text = env.read_text()
    assert "# my settings" in text and "OTHER=1" in text
    assert settings_store.read_env(env) == {"LLM_PROVIDER": "openai", "OTHER": "1", "LLM_API_KEY": "sk-abc"}


def test_mask_key_never_shows_full_key():
    assert settings_store.mask_key("sk-1234567890abcdef") == "sk-...cdef"
    assert settings_store.mask_key("") == "(not set)"


def test_speak_selects_us_voice_when_available(monkeypatch):
    from interface import voice_input

    calls = []

    def fake_run(cmdlist, **kwargs):
        calls.append(cmdlist[-1])
        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        return R()

    monkeypatch.setattr("subprocess.run", fake_run)
    monkeypatch.setenv("GHOSTHANDS_PREFER_US_VOICE", "true")
    voice_input.speak("hello test")
    script = calls[-1]
    assert "en-US" in script
    assert "hello test" in script


def test_speak_uses_configured_voice_name(monkeypatch):
    from interface import voice_input

    calls = []

    def fake_run(cmdlist, **kwargs):
        calls.append(cmdlist[-1])
        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        return R()

    monkeypatch.setattr("subprocess.run", fake_run)
    monkeypatch.setenv("GHOSTHANDS_VOICE", "Microsoft David Desktop")
    voice_input.speak("hi there")
    script = calls[-1]
    assert "Microsoft David Desktop" in script
    assert "hi there" in script


def test_check_connection_reports_bad_key(monkeypatch):
    class R:
        status_code = 401

    monkeypatch.setattr("requests.get", lambda *a, **k: R())
    ok, msg = settings_store.check_connection("", "sk-bad")
    assert ok is False and "rejected" in msg
    assert settings_store.check_connection("", "")[0] is False


def test_check_connection_flags_unknown_model(monkeypatch):
    class R:
        status_code = 200

        def json(self):
            return {"data": [{"id": "llama-3.3-70b-versatile"}, {"id": "whisper-large-v3"}]}

    monkeypatch.setattr("requests.get", lambda *a, **k: R())
    ok, msg = settings_store.check_connection("https://example.com/v1", "k", "nonexistent-model")
    assert ok is False and "llama-3.3-70b-versatile" in msg
    ok, msg = settings_store.check_connection("https://example.com/v1", "k", "llama-3.3-70b-versatile")
    assert ok is True
