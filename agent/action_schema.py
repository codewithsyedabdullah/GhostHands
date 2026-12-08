"""Action schema and validation for GhostHands.

All LLM-produced actions must be validated here before execution.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

ActionType = Literal[
    "launch_app",
    "focus_window",
    "click",
    "type_text",
    "hotkey",
    "scroll",
    "wait",
    "capture",
    "read_text",
    "open_url",
    "write_file",
    "press_key",
    "click_text",
    "extract_web",
]


class Action(BaseModel):
    id: str = Field(min_length=1)
    type: ActionType
    target: dict[str, Any] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)
    preconditions: list[str] = Field(default_factory=list)
    postconditions: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high"] = "low"
    requires_confirmation: bool = False
    timeout_s: int = Field(default=15, ge=1, le=120)
    max_retries: int = Field(default=1, ge=0, le=5)


class ActionPlan(BaseModel):
    goal: str
    actions: list[Action]


def validate_action(payload: dict[str, Any]) -> Action:
    return Action.model_validate(payload)


def validate_plan(payload: dict[str, Any]) -> ActionPlan:
    return ActionPlan.model_validate(payload)


def safe_validate_action(payload: dict[str, Any]) -> tuple[Action | None, str | None]:
    try:
        return validate_action(payload), None
    except ValidationError as exc:
        return None, str(exc)
