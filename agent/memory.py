"""Short-term run memory for GhostHands.

Holds the current run context (goal, plan, results, history) in memory only.
Nothing is persisted to disk unless explicitly requested. Safe for concurrent
single-agent use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent.action_schema import Action, ActionPlan


@dataclass
class StepResult:
    task_id: str
    action: Action
    ok: bool
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunMemory:
    """Short-term context for a single agent run."""

    goal: str = ""
    plan: ActionPlan | None = None
    results: list[StepResult] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)

    def add_result(self, task_id: str, action: Action, ok: bool, message: str, **evidence: Any) -> None:
        self.results.append(
            StepResult(
                task_id=task_id,
                action=action,
                ok=ok,
                message=message,
                evidence=dict(evidence),
            )
        )

    def last_result(self) -> StepResult | None:
        return self.results[-1] if self.results else None

    def summary(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "plan_actions": len(self.plan.actions) if self.plan else 0,
            "results_count": len(self.results),
            "successes": sum(1 for r in self.results if r.ok),
            "failures": sum(1 for r in self.results if not r.ok),
        }
