"""Action executor - validates and dispatches actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.action_schema import Action
from config import CONFIG, allow_any_path, is_app_allowed
from execution import keyboard, mouse
from execution.application_launcher import launch_application
from execution.window_control import focus_window
from verification.verifier import verify_path_allowed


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
                if not is_app_allowed(name):
                    return ActionResult(
                        ok=False,
                        message=f"Blocked: '{name}' is not on the allowed-apps list (set GHOSTHANDS_ALLOW_ANY_APP=true).",
                    )
                raw_args = action.params.get("args") or action.target.get("args") or []
                res = launch_application(name, [str(a) for a in raw_args])
                return ActionResult(ok=res.ok, message=res.message, evidence={"pid": res.pid})

            if action.type == "focus_window":
                title = str(action.target.get("title") or action.params.get("title") or "")
                ok = focus_window(title, timeout_s=float(action.timeout_s))
                return ActionResult(ok=ok, message=f"Focus window '{title}': {ok}")

            if action.type == "type_text":
                text = str(action.params.get("text") or action.target.get("text") or "")
                keyboard.type_text(text, interval=float(action.params.get("interval", 0.02)))
                return ActionResult(ok=True, message=f"Typed {len(text)} chars")

            if action.type == "hotkey":
                keys = action.params.get("keys") or action.target.get("keys") or []
                repeat = max(1, min(int(action.params.get("repeat", 1)), 50))
                for _ in range(repeat):
                    keyboard.hotkey(*[str(k) for k in keys])
                return ActionResult(ok=True, message=f"Pressed hotkey {'+'.join(str(k) for k in keys)}")

            if action.type == "press_key":
                key = str(action.params.get("key") or action.target.get("key") or "enter")
                repeat = max(1, min(int(action.params.get("repeat", 1)), 50))
                for _ in range(repeat):
                    keyboard.hotkey(key)
                return ActionResult(ok=True, message=f"Pressed key {key}")

            if action.type == "wait":
                seconds = float(action.params.get("seconds", 1))
                keyboard.wait(max(0.0, min(seconds, 120.0)))
                return ActionResult(ok=True, message=f"Waited {seconds}s")

            if action.type == "click":
                x = action.target.get("x", action.params.get("x"))
                y = action.target.get("y", action.params.get("y"))
                clicks = int(action.params.get("clicks", 1))
                button = str(action.params.get("button", "left"))
                mouse.click(
                    int(x) if x is not None else None,
                    int(y) if y is not None else None,
                    clicks=max(1, min(clicks, 3)),
                    button=button,
                )
                return ActionResult(ok=True, message="Clicked")

            if action.type == "scroll":
                amount = int(action.params.get("amount", action.params.get("clicks", -500)))
                mouse.scroll(amount)
                return ActionResult(ok=True, message=f"Scrolled {amount}")

            if action.type == "capture":
                from perception.screen_capture import capture_screenshot

                path = capture_screenshot(str(action.params.get("name", "screenshot.png")))
                return ActionResult(ok=True, message=f"Captured screenshot: {path}", evidence={"path": str(path)})

            if action.type == "read_text":
                path = Path(str(action.params.get("path") or action.target.get("path") or ""))
                if not allow_any_path():
                    allowed = verify_path_allowed(path, CONFIG.safety.allowed_directories)
                    if not allowed.ok:
                        return ActionResult(ok=False, message=f"Blocked by safety policy: {allowed.message}")
                if not path.exists():
                    return ActionResult(ok=False, message=f"File not found: {path}")
                content = path.read_text(encoding="utf-8", errors="ignore")
                return ActionResult(ok=True, message="Read file", evidence={"content": content, "path": str(path)})

            if action.type == "open_url":
                url = str(action.target.get("url") or action.params.get("url") or "")
                if not url.lower().startswith(("http://", "https://")):
                    return ActionResult(ok=False, message=f"Blocked unsupported URL: {url[:80]}")
                import webbrowser

                opened = webbrowser.open(url, new=2)
                return ActionResult(ok=bool(opened), message=f"Opened {url}")

            if action.type == "write_file":
                path = Path(str(action.params.get("path") or action.target.get("path") or ""))
                if not allow_any_path():
                    allowed = verify_path_allowed(path, CONFIG.safety.allowed_directories)
                    if not allowed.ok:
                        return ActionResult(ok=False, message=f"Blocked by safety policy: {allowed.message}")
                content = str(action.params.get("content") or "")
                if len(content) > 2_000_000:
                    return ActionResult(ok=False, message="File content too large (2 MB limit)")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
                return ActionResult(ok=True, message=f"Wrote {path.name}", evidence={"path": str(path)})

            if action.type == "click_text":
                text = str(action.params.get("text") or action.target.get("text") or "")
                if not text:
                    return ActionResult(ok=False, message="click_text requires a 'text' param")
                from agent.web_actions import click_text_on_screen

                res = click_text_on_screen(text)
                return ActionResult(ok=bool(res.get("ok")), message=res.get("message", ""), evidence=res)

            if action.type == "extract_web":
                url = str(action.params.get("url") or action.target.get("url") or "")
                if not url:
                    return ActionResult(ok=False, message="extract_web requires a 'url' param")
                from agent.web_actions import fetch_page, save_text

                page = fetch_page(url)
                content = f"URL: {page.url}\nTitle: {page.title}\n\n{page.text[:4000]}"
                out_path = Path("runs") / "extracted_web.txt"
                save_text(out_path, content)
                links = "\n".join(f"- {link['text']} -> {link['url']}" for link in (page.links or [])[:10])
                evidence = {"title": page.title, "text": content, "links": links, "url": page.url}
                return ActionResult(
                    ok=True,
                    message=f"Extracted {page.url} ({len(page.text)} chars, {len(page.links)} links)",
                    evidence=evidence,
                )

            return ActionResult(ok=False, message=f"Unsupported action type: {action.type}")
        except Exception as exc:  # noqa: BLE001
            return ActionResult(ok=False, message=f"Action failed: {exc}")
