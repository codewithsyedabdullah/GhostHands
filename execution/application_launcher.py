"""Launch Windows applications for GhostHands."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass


@dataclass
class LaunchResult:
    ok: bool
    message: str
    pid: int | None = None
    process: subprocess.Popen | None = None


def launch_application(name: str, args: list[str] | None = None, wait_seconds: float = 1.0) -> LaunchResult:
    """Launch a desktop application by executable name/path.

    Uses the local OS process launcher. This is used for real desktop automation.
    """
    args = args or []
    executable = name
    resolved = shutil.which(name)
    if resolved:
        executable = resolved
    try:
        proc = subprocess.Popen([executable, *args])  # noqa: S603
        time.sleep(wait_seconds)
        return LaunchResult(ok=True, message=f"Launched {name}", pid=proc.pid, process=proc)
    except FileNotFoundError as exc:
        # Windows "App Paths" apps (chrome, winword...) are not on PATH; ShellExecute finds them.
        if hasattr(os, "startfile"):
            try:
                os.startfile(name, arguments=" ".join(args))  # type: ignore[attr-defined]  # noqa: S606
                time.sleep(wait_seconds)
                return LaunchResult(ok=True, message=f"Launched {name}")
            except Exception as exc2:  # noqa: BLE001
                return LaunchResult(ok=False, message=f"Failed to launch {name}: {exc2}")
        return LaunchResult(ok=False, message=f"Failed to launch {name}: {exc}")
    except Exception as exc:  # noqa: BLE001
        return LaunchResult(ok=False, message=f"Failed to launch {name}: {exc}")
