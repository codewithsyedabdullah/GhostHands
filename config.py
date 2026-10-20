"""Global configuration for GhostHands."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class AppConfig:
    app_name: str = "GhostHands"
    version: str = "0.9.1"
    default_provider: str = "openai"
    default_base_url: str = "https://api.openai.com/v1"
    default_model: str = "gpt-4o-mini"
    max_agent_steps: int = 20
    cloud_timeout_s: float = 45.0
    local_timeout_s: float = 90.0
    uia_timeout_s: float = 0.6
    browser_timeout_ms: int = 25000
    full_access: bool = True


CONFIG = AppConfig()
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".ghosthands.json")
