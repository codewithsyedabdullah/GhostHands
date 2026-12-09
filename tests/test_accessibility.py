from __future__ import annotations

from perception.accessibility import UIElement, find_elements_by_name, flatten_ui_tree, walk_ui_tree


def _sample_tree() -> UIElement:
    return UIElement(
        name="root",
        automation_id="root",
        control_type="Window",
        class_name="Root",
        children=(
            UIElement("File", "file", "MenuItem", "Menu"),
            UIElement(
                "Edit",
                "edit",
                "MenuItem",
                "Menu",
                children=(UIElement("Paste", "paste", "MenuItem", "Menu"),),
            ),
        ),
    )


def test_flatten_ui_tree_dfs_order() -> None:
    root = _sample_tree()
    names = [e.name for e in flatten_ui_tree(root)]
    assert names == ["root", "File", "Edit", "Paste"]


def test_find_elements_by_name() -> None:
    root = _sample_tree()
    matches = find_elements_by_name(root, "paste")
    assert len(matches) == 1
    assert matches[0].automation_id == "paste"


def test_walk_ui_tree_match() -> None:
    root = _sample_tree()
    result = walk_ui_tree(root, match_fn=lambda n: n.name == "Edit")
    assert result["found"].name == "Edit"
    assert result["stopped_reason"] == "match"
