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


def _parse_allowed_directories(raw: str) -> list[Path]:
    """Parse a ';'-separated list of directories; relative paths are project-relative."""
    dirs: list[Path] = []
    for part in raw.split(";"):
        part = part.strip()
        if not part:
            continue
        path = Path(part)
        if not path.is_absolute():
            path = BASE_DIR / path
        dirs.append(path.resolve())
    return dirs


# Apps the agent may launch. Anything else is refused unless GHOSTHANDS_ALLOW_ANY_APP=true.
ALLOWED_APPS = frozenset(
    {
        "notepad", "calc", "mspaint", "explorer", "chrome", "msedge", "firefox", "winword",
        "excel", "powerpnt", "taskmgr", "snippingtool", "wordpad", "write", "outlook",
        "cmd", "powershell", "wt", "code", "vscode", "telegram", "whatsapp", "spotify",
    }
)


def is_app_allowed(name: str) -> bool:
    # Default: allow all apps for full desktop control (can be restricted via env).
    if os.getenv("GHOSTHANDS_ALLOW_ANY_APP", "true").lower() == "true":
        return True
    base = str(name).strip().strip('"').replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base in ALLOWED_APPS


def allow_any_path() -> bool:
    # Default: allow all paths for full read/write control (can be restricted via env).
    return os.getenv("GHOSTHANDS_ALLOW_ANY_PATH", "true").lower() == "true"


@dataclass(slots=True)
class SafetyConfig:
    require_confirm_destructive: bool = (
        os.getenv("GHOSTHANDS_REQUIRE_CONFIRM_DESTRUCTIVE", "false").lower() == "true"
    )
    max_actions: int = int(os.getenv("GHOSTHANDS_MAX_ACTIONS", "500"))
    action_timeout_seconds: int = int(os.getenv("GHOSTHANDS_ACTION_TIMEOUT_SECONDS", "30"))
    allowed_directories: list[Path] = field(
        default_factory=lambda: _parse_allowed_directories(
            os.getenv("GHOSTHANDS_ALLOWED_DIRECTORIES", str(BASE_DIR))
        )
    )


@dataclass(slots=True)
class LLMConfig:
    provider: str = os.getenv("LLM_PROVIDER", "openai")
    model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    api_key: str = os.getenv("LLM_API_KEY", "")
    base_url: str = os.getenv("LLM_BASE_URL", "")
    timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "90"))


@dataclass(slots=True)
class VoiceConfig:
    enabled: bool = os.getenv("GHOSTHANDS_VOICE_ENABLED", "true").lower() == "true"
    engine: str = os.getenv("GHOSTHANDS_VOICE_ENGINE", "windows_sapi")
    speak_responses: bool = os.getenv("GHOSTHANDS_VOICE_SPEAK_RESPONSES", "true").lower() == "true"
    voice: str = os.getenv("GHOSTHANDS_VOICE", "")  # e.g. "Microsoft David Desktop" (leave empty = auto US)
    prefer_us_voice: bool = os.getenv("GHOSTHANDS_PREFER_US_VOICE", "true").lower() == "true"


@dataclass(slots=True)
class AppConfig:
    app_name: str = "GhostHands"
    version: str = "0.3.0"
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)


def ensure_runtime_dirs() -> None:
    for path in (RUNS_DIR, SCREENSHOTS_DIR, LOGS_DIR):
        path.mkdir(parents=True, exist_ok=True)


CONFIG = AppConfig()
