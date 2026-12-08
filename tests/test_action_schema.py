"""Basic tests for action schema validation."""

from agent.action_schema import safe_validate_action, validate_plan


def test_valid_action_passes():
    action, err = safe_validate_action(
        {
            "id": "a1",
            "type": "launch_app",
            "target": {"name": "notepad"},
            "params": {},
        }
    )
    assert err is None
    assert action is not None
    assert action.type == "launch_app"


def test_invalid_action_fails():
    action, err = safe_validate_action({"id": "", "type": "unknown"})
    assert action is None
    assert err is not None


def test_valid_plan_passes():
    plan = validate_plan(
        {
            "goal": "Open notepad",
            "actions": [
                {"id": "a1", "type": "launch_app", "target": {"name": "notepad"}, "params": {}}
            ],
        }
    )
    assert plan.goal == "Open notepad"
    assert len(plan.actions) == 1
