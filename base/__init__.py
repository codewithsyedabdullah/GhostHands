"""Pure-Python GhostHands core support package (activity, costs, providers, live recovery)."""

from base.activity import ActivityEntry, ActivityLog, StepRecord
from base.answer import spoken_answer
from base.cost_guard import DECLARED_EFFECTS, assess_cost, classify_name, needs_hand
from base.live_recovery import recover_idle, retry_pre_connect
from base.providers_catalog import (
    DEFAULT_MODELS,
    LIVE_MODELS,
    PROVIDER_ENV_VARS,
    PROVIDER_NAMES,
    REPLY_VOICES,
    REVIEW_MODES,
    get_reply_voice,
    valid_model,
)
from base.websites import parse_website, web_command

__all__ = [
    "ActivityEntry",
    "ActivityLog",
    "DECLARED_EFFECTS",
    "DEFAULT_MODELS",
    "LIVE_MODELS",
    "PROVIDER_ENV_VARS",
    "PROVIDER_NAMES",
    "REPLY_VOICES",
    "REVIEW_MODES",
    "StepRecord",
    "assess_cost",
    "classify_name",
    "get_reply_voice",
    "needs_hand",
    "parse_website",
    "recover_idle",
    "retry_pre_connect",
    "spoken_answer",
    "valid_model",
    "web_command",
]
