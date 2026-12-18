"""Persistent settings & user preferences store."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

from config import SETTINGS_FILE


@dataclass
class UserSettings:
    provider: str = "openai"
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    whisper_model: str = "whisper-large-v3-turbo"
    voice_sensitivity: str = "balanced"  # low | balanced | high
    require_wake_word: bool = False
    wake_word: str = "hey ghosthands"
    reply_voice: str = "Puck"
    live_vision: bool = True
    voice_language: str = "en"
    always_listen: bool = True
    continuous_listening: bool = True
    auto_execute_voice: bool = True
    auto_open_docs: bool = True
    mode: str = "drive"  # GhostHands modes: drive | dry_run | guide
    speak_replies: bool = False
    confirmations: bool = True  # GhostHands SafetyGate confirmations
    private_app: str = ""  # GhostHands Private Mode: restrict capture/UIA to one app
    preferences: str = ""
    cached_models: list[str] = field(default_factory=list)


class SettingsStore:
    def __init__(self, path: str | None = None) -> None:
        self.path = path or SETTINGS_FILE

    def load(self) -> UserSettings:
        if not os.path.exists(self.path):
            return UserSettings()
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            defaults = asdict(UserSettings())
            defaults.update({k: v for k, v in data.items() if k in defaults})
            return UserSettings(**defaults)
        except Exception:
            return UserSettings()

    def save(self, settings: UserSettings) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(asdict(settings), f, indent=2)


_DEFAULT_STORE = SettingsStore()


def load_settings() -> UserSettings:
    return _DEFAULT_STORE.load()


def save_settings(settings: UserSettings) -> None:
    _DEFAULT_STORE.save(settings)
