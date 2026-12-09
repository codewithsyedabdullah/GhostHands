"""Action executor - validates and dispatches actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.action_schema import Action
from execution import keyboard, mouse
from execution.application_launcher import launch_application
from execution.window_control import focus_window


@dataclass
class ActionResult:
    ok: bool
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)


class ActionExecutor:
    """Executes validated actions. No arbitrary code execution."""

    def execute(self, action: Action) -> ActionResult:
        try:
            if action.type == "launch_app":
                name = str(action.target.get("name") or action.params.get("name") or "notepad.exe")
                res = launch_application(name)
                return ActionResult(ok=res.ok, message=res.message, evidence={"pid": res.pid})

            if action.type == "focus_window":
                title = str(action.target.get("title") or "")
                ok = focus_window(title, timeout_s=float(action.timeout_s))
                return ActionResult(ok=ok, message=f"Focus window '{title}': {ok}")

            if action.type == "type_text":
                text = str(action.params.get("text") or "")
                keyboard.type_text(text, interval=float(action.params.get("interval", 0.02)))
                return ActionResult(ok=True, message=f"Typed {len(text)} chars")

            if action.type == "hotkey":
                keys = action.params.get("keys") or []
                keyboard.hotkey(*[str(k) for k in keys])
                return ActionResult(ok=True, message=f"Pressed hotkey {'+'.join(keys)}")

            if action.type == "wait":
                seconds = float(action.params.get("seconds", 1))
                keyboard.wait(seconds)
                return ActionResult(ok=True, message=f"Waited {seconds}s")

            if action.type == "click":
                x = action.target.get("x")
                y = action.target.get("y")
                mouse.click(int(x) if x is not None else None, int(y) if y is not None else None)
                return ActionResult(ok=True, message="Clicked")

            if action.type == "scroll":
                mouse.scroll(int(action.params.get("amount", 0)))
                return ActionResult(ok=True, message="Scrolled")

            if action.type == "capture":
                from perception.screen_capture import capture_screenshot

                path = capture_screenshot(str(action.params.get("name", "screenshot.png")))
                return ActionResult(ok=True, message=f"Captured screenshot: {path}", evidence={"path": str(path)})

            if action.type == "read_text":
                path = Path(str(action.params.get("path") or ""))
                if not path.exists():
                    return ActionResult(ok=False, message=f"File not found: {path}")
                content = path.read_text(encoding="utf-8", errors="ignore")
                return ActionResult(ok=True, message="Read file", evidence={"content": content, "path": str(path)})

            return ActionResult(ok=False, message=f"Unsupported action type: {action.type}")
        except Exception as exc:  # noqa: BLE001
            return ActionResult(ok=False, message=f"Action failed: {exc}")
