"""System tools (no-flash bounded shell execution and resilient clipboard helpers)."""

from __future__ import annotations

import platform
import subprocess

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_shell(command: str, timeout_s: float = 20.0) -> str:
    """Run a shell command with a hard timeout and zero console flash on Windows."""
    cmd = (command or "").strip()
    if not cmd:
        return "Empty command."
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=max(1.0, min(60.0, float(timeout_s))),
            creationflags=_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return f"Command timed out after {int(timeout_s)}s."
    except OSError as exc:
        return f"Couldn't run command: {exc.strerror or exc}"

    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0:
        first_line = (err or out or "command failed").splitlines()[0][:140]
        return f"Exit {proc.returncode}: {first_line}"
    return out or "Command completed."


def clipboard_get() -> str:
    try:
        import pyperclip  # type: ignore

        return str(pyperclip.paste() or "")
    except Exception:
        pass
    if platform.system().lower() == "windows":
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=_NO_WINDOW,
            )
            return proc.stdout.rstrip("\r\n")
        except Exception:
            pass
    return ""


def clipboard_set(text: str) -> str:
    try:
        import pyperclip  # type: ignore

        pyperclip.copy(text)
        return "Copied to clipboard."
    except Exception:
        pass
    if platform.system().lower() == "windows":
        try:
            subprocess.run(
                ["clip.exe"],
                input=text,
                text=True,
                timeout=3,
                creationflags=_NO_WINDOW,
                check=False,
            )
            return "Copied to clipboard."
        except Exception:
            pass
    return "Clipboard unavailable."
