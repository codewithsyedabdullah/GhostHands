"""Short-term run memory for GhostHands (Teammate A)."""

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
    retrying: bool = False


@dataclass
class RunMemory:
    goal: str = ""
    plan: ActionPlan | None = None
    results: list[StepResult] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)
    observations: list[dict] = field(default_factory=list)
    screen_observations: list[dict] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)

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
            "trace_steps": len(self.trace),
        }
