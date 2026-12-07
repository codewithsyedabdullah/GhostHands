"""Unit tests for the manual Stack / ActionStack."""

from algorithms.action_stack import ActionRecord, ActionStack, Stack


def test_stack_push_pop_order():
    s = Stack[int]()
    s.push(1)
    s.push(2)
    s.push(3)
    assert len(s) == 3
    assert s.pop() == 3
    assert s.pop() == 2
    assert s.pop() == 1


def test_stack_peek_does_not_remove():
    s = Stack[str]()
    s.push("top")
    assert s.peek() == "top"
    assert len(s) == 1


def test_stack_empty_raises():
    s = Stack[int]()
    try:
        s.pop()
        raise AssertionError("should have raised")
    except IndexError:
        pass
    try:
        s.peek()
        raise AssertionError("should have raised")
    except IndexError:
        pass


def test_stack_is_empty_and_clear():
    s = Stack[int]()
    assert s.is_empty() is True
    s.push(5)
    assert s.is_empty() is False
    s.clear()
    assert s.is_empty() is True


def test_action_record_and_action_stack():
    stack = ActionStack()
    assert stack.is_empty() is True
    stack.push(ActionRecord(action_id="a1", action_type="launch_app", status="success", message="ok"))
    stack.push(ActionRecord(action_id="a2", action_type="type_text", status="failed", message="err"))
    assert len(stack) == 2
    top = stack.peek()
    assert top.action_id == "a2"
    popped = stack.pop()
    assert popped.action_id == "a2"
    assert stack.is_empty() is False
    stack.pop()
    assert stack.is_empty() is True


def test_action_stack_to_list_top_to_bottom():
    stack = ActionStack()
    stack.push(ActionRecord(action_id="first", action_type="x", status="success", message="m"))
    stack.push(ActionRecord(action_id="second", action_type="x", status="success", message="m"))
    lst = stack.to_list()
    assert lst[0].action_id == "second"
    assert lst[1].action_id == "first"
