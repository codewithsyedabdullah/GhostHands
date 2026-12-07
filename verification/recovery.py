"""Recovery policy for GhostHands (Teammate 2: Verification & Recovery).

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
class RetryRecord:
    """Tracks retry attempts for a single action."""

    action_id: str
    action_type: str
    attempts: int = 0
    last_error: str | None = None
    first_failed_at: float | None = None


@dataclass
class RecoveryPolicy:
    max_retries: int = 3
    retry_backoff_seconds: float = 1.0

    def __post_init__(self) -> None:
        self._retry_records: dict[str, RetryRecord] = {}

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

    def backoff_seconds(self, attempt: int) -> float:
        """Return the backoff delay before retry number `attempt`."""
        return self.retry_backoff_seconds * attempt

    def record_failure(self, action_id: str, action_type: str, error: str) -> RetryRecord:
        """Log a failed attempt and return the updated retry record."""
        record = self._retry_records.get(action_id)
        if record is None:
            import time

            record = RetryRecord(
                action_id=action_id,
                action_type=action_type,
                attempts=1,
                last_error=error,
                first_failed_at=time.time(),
            )
        else:
            record.attempts += 1
            record.last_error = error
        self._retry_records[action_id] = record
        return record

    def get_retry_record(self, action_id: str) -> RetryRecord | None:
        """Return the retry record for an action, if any."""
        return self._retry_records.get(action_id)

    def clear_retry_record(self, action_id: str) -> None:
        """Clear the retry record after a successful execution."""
        self._retry_records.pop(action_id, None)

    def inverse_action_for(self, record: ActionRecord) -> str | None:
        """Return a suggested inverse action type for a reversible action, or None."""
        inverses = {
            "type_text": None,  # text typed cannot be un-typed safely
            "launch_app": "close_app",
            "hotkey": None,
            "click": None,
            "scroll": None,
            "wait": None,
            "capture": None,
            "read_text": None,
        }
        return inverses.get(record.action_type)
