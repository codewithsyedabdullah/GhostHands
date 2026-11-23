"""Central configuration for GhostHands.

Loads environment variables and defines safe defaults.
No secrets are hardcoded.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
RUNS_DIR = BASE_DIR / "runs"
SCREENSHOTS_DIR = RUNS_DIR / "screenshots"
LOGS_DIR = RUNS_DIR / "logs"


@dataclass(slots=True)
class SafetyConfig:
    require_confirm_destructive: bool = (
        os.getenv("GHOSTHANDS_REQUIRE_CONFIRM_DESTRUCTIVE", "true").lower() == "true"
    )
    max_actions: int = int(os.getenv("GHOSTHANDS_MAX_ACTIONS", "200"))
    action_timeout_seconds: int = int(os.getenv("GHOSTHANDS_ACTION_TIMEOUT_SECONDS", "15"))
    allowed_directories: list[Path] = field(
        default_factory=lambda: [
            Path(p.strip())
            for p in os.getenv(
                "GHOSTHANDS_ALLOWED_DIRECTORIES", str(RUNS_DIR)
            ).split(";")
            if p.strip()
        ]
    )


@dataclass(slots=True)
class LLMConfig:
    provider: str = os.getenv("LLM_PROVIDER", "openai")
    model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    api_key: str = os.getenv("LLM_API_KEY", "")
    base_url: str = os.getenv("LLM_BASE_URL", "")
    timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "60"))


@dataclass(slots=True)
class VoiceConfig:
    enabled: bool = os.getenv("GHOSTHANDS_VOICE_ENABLED", "true").lower() == "true"
    engine: str = os.getenv("GHOSTHANDS_VOICE_ENGINE", "windows_sapi")
    speak_responses: bool = os.getenv("GHOSTHANDS_VOICE_SPEAK_RESPONSES", "true").lower() == "true"


@dataclass(slots=True)
class AppConfig:
    app_name: str = "GhostHands"
    version: str = "0.1.0"
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)


def ensure_runtime_dirs() -> None:
    for path in (RUNS_DIR, SCREENSHOTS_DIR, LOGS_DIR):
        path.mkdir(parents=True, exist_ok=True)


CONFIG = AppConfig()
