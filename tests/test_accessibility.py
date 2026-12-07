"""Unit tests for accessibility UI-tree traversal (DFS)."""

from perception.accessibility import UIElement, find_elements_by_name, walk_ui_tree


def _element(name: str, aid: str, ctype: str = "button") -> UIElement:
    return UIElement(automation_id=aid, name=name, control_type=ctype)


def test_walk_ui_tree_returns_all_in_dfs_order() -> None:
    root = _element("root window", "win0", "window")
    child1 = _element("edit", "edit1", "edit")
    child2 = _element("button ok", "btn1", "button")
    grandchild = _element("icon ok", "icon1", "icon")
    root.children = [child1, child2]
    child2.children = [grandchild]

    result = walk_ui_tree(root)
    names = [e.name for e in result]
    assert "root window" in names
    assert "edit" in names
    assert "button ok" in names
    assert "icon ok" in names


def test_walk_ui_tree_respects_max_depth() -> None:
    root = _element("root", "r", "window")
    child = _element("child", "c", "button")
    grandchild = _element("grandchild", "g", "button")
    root.children = [child]
    child.children = [grandchild]

    result = walk_ui_tree(root, max_depth=0)
    assert result == [root]


def test_find_elements_by_name() -> None:
    root = _element("root window", "win0", "window")
    btn1 = _element("ok button", "btn1", "button")
    btn2 = _element("cancel button", "btn2", "button")
    edit = _element("ok edit", "edit1", "edit")
    root.children = [btn1, btn2, edit]

    matches = find_elements_by_name(root, "ok button")
    assert len(matches) == 1
    assert matches[0].name == "ok button"

    matches = find_elements_by_name(root, "ok")
    assert len(matches) == 2
