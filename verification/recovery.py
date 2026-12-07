"""Recovery policy for GhostHands.

Decides how to respond to a failed action: retry / re-observe / replan / ask
the user / abort. Keeps the user in control; unsafe or destructive failures
escalate to the user rather than acting blindly.

Real DSA use:
    action_stack (LIFO) holds the executed action history; recovery pops the
    most recent record to attempt an inverse or to inform a replan.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from algorithms.action_stack import ActionRecord

RecoveryDecision = Literal["retry", "reobserve", "replan", "ask_user", "abort"]


@dataclass
class RecoveryPolicy:
    max_retries: int = 3
    retry_backoff_seconds: float = 1.0

    def decide(
        self,
        action_type: str,
        attempt: int,
        risk_level: str = "low",
        requires_confirmation: bool = False,
        destructive: bool = False,
    ) -> RecoveryDecision:
        """Choose the next recovery step.

        Rules:
        - Destructive or confirmation-required actions that fail -> ask_user
          (never blindly retry a delete/send/submit).
        - Exhausted retries -> ask_user (don't loop forever).
        - Otherwise -> retry (bounded), then reobserve/replan.
        """
        if destructive or requires_confirmation:
            return "ask_user"
        if attempt >= self.max_retries:
            return "ask_user"
        return "retry"

    def inverse_action_for(self, record: ActionRecord) -> str | None:
        """Return a suggested inverse action type for a reversible action, or None."""
        inverses = {
            "type_text": None,           # text typed cannot be un-typed safely
            "launch_app": "close_app",
            "hotkey": None,
            "click": None,
            "scroll": None,
            "wait": None,
            "capture": None,
            "read_text": None,
        }
        return inverses.get(record.action_type)
