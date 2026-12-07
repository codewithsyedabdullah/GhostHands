"""Unit tests for the TaskPlanner (Graph + Priority Queue + State Machine)."""

from agent.action_schema import Action
from agent.planner import PlannedTask, TaskPlanner, plan_from_instruction


def _action(task_id: str, action_type: str = "click") -> Action:
    return Action(id=task_id, type=action_type, target={}, params={})


def test_planner_start_and_finish() -> None:
    planner = TaskPlanner()
    assert planner.planning_state() == "IDLE"
    assert planner.start_planning() is True
    assert planner.planning_state() == "PLANNING"
    assert planner.finish_planning() is True
    assert planner.planning_state() == "IDLE"


def test_planner_illegal_planning_transition() -> None:
    planner = TaskPlanner()
    assert planner.finish_planning() is False


def test_planner_add_and_order() -> None:
    planner = TaskPlanner()
    planner.start_planning()
    planner.add_task(PlannedTask(id="c", description="third", action=_action("c"), dependencies=["a", "b"], priority=2.0))
    planner.add_task(PlannedTask(id="a", description="first", action=_action("a"), dependencies=[], priority=0.0))
    planner.add_task(PlannedTask(id="b", description="second", action=_action("b"), dependencies=["a"], priority=1.0))
    order = planner.execution_order()
    assert order.index("a") < order.index("b")
    assert order.index("b") < order.index("c")
    planner.finish_planning()


def test_planner_rejects_cycle() -> None:
    planner = TaskPlanner()
    planner.start_planning()
    planner.add_task(PlannedTask(id="a", description="a", action=_action("a"), dependencies=["b"], priority=0.0))
    planner.add_task(PlannedTask(id="b", description="b", action=_action("b"), dependencies=["a"], priority=0.0))
    try:
        planner.execution_order()
        raise AssertionError("should have raised for cycle")
    except ValueError:
        pass
    planner.finish_planning()


def test_planner_ready_queue_priority() -> None:
    planner = TaskPlanner()
    planner.start_planning()
    planner.add_task(PlannedTask(id="low", description="low", action=_action("low"), dependencies=[], priority=5.0))
    planner.add_task(PlannedTask(id="high", description="high", action=_action("high"), dependencies=[], priority=1.0))
    planner.add_task(PlannedTask(id="mid", description="mid", action=_action("mid"), dependencies=[], priority=3.0))
    first = planner.next_ready_task()
    assert first is not None and first.id == "high"
    planner.mark_completed("high")
    second = planner.next_ready_task()
    assert second is not None and second.id == "mid"
    planner.finish_planning()


def test_plan_from_instruction_notepad() -> None:
    plan = plan_from_instruction("Open Notepad and type Hello from GhostHands then save")
    assert plan is not None
    assert plan.goal == "Open Notepad and type Hello from GhostHands then save"
    assert len(plan.actions) >= 1
    assert plan.actions[0].type == "launch_app"


def test_plan_from_instruction_unsupported() -> None:
    assert plan_from_instruction("fly to the moon") is None
