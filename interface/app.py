"""Tkinter application bootstrap for GhostHands."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from config import CONFIG


class GhostHandsApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{CONFIG.app_name} - Desktop Agent")
        self.geometry("1100x700")
        self.minsize(900, 600)
        self._build_ui()

    def _build_ui(self) -> None:
        header = ttk.Frame(self, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text="GhostHands", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(
            header,
            text="AI-powered desktop automation agent (Phase 1 foundation scaffold)",
        ).pack(anchor="w")

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="Task instruction").pack(anchor="w")
        self.task_input = tk.Text(left, height=5, wrap="word")
        self.task_input.pack(fill="x", pady=(4, 8))
        self.task_input.insert(
            "1.0",
            "Open Notepad, type 'Hello from GhostHands', save the file, and verify it.",
        )

        controls = ttk.Frame(left)
        controls.pack(fill="x", pady=(0, 8))
        self.run_btn = ttk.Button(controls, text="Run", command=self._on_run)
        self.run_btn.pack(side="left")
        self.pause_btn = ttk.Button(controls, text="Pause", command=self._on_pause)
        self.pause_btn.pack(side="left", padx=6)
        self.stop_btn = ttk.Button(controls, text="Stop", command=self._on_stop)
        self.stop_btn.pack(side="left")
        self.voice_btn = ttk.Button(controls, text="Voice (optional)", command=self._on_voice)
        self.voice_btn.pack(side="left", padx=6)

        ttk.Label(left, text="Activity log").pack(anchor="w")
        self.log = tk.Text(left, height=20, wrap="word")
        self.log.pack(fill="both", expand=True, pady=(4, 0))
        self._log("Ready. Phase 0 scaffold loaded.")
        self._log("Voice input is planned as optional (push-to-talk) and disabled by default.")

        right = ttk.Frame(body, width=320)
        right.pack(side="right", fill="y", padx=(12, 0))
        ttk.Label(right, text="Status").pack(anchor="w")
        self.status_var = tk.StringVar(value="IDLE")
        ttk.Label(right, textvariable=self.status_var, font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(4, 12)
        )

        ttk.Label(right, text="Safety").pack(anchor="w")
        ttk.Label(
            right,
            text=(
                "- Stop/Pause controls\n"
                "- Action validation required\n"
                "- No arbitrary code execution\n"
                "- Confirm destructive actions\n"
                "- Voice uses same validated pipeline"
            ),
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

    def _log(self, message: str) -> None:
        self.log.insert("end", f"{message}\n")
        self.log.see("end")

    def _on_run(self) -> None:
        self.status_var.set("PLANNING (demo not wired yet)")
        self._log("Run requested. Phase 1 automation demo will be wired next.")

    def _on_pause(self) -> None:
        self.status_var.set("PAUSED")
        self._log("Pause requested (scaffold).")

    def _on_stop(self) -> None:
        self.status_var.set("STOPPED")
        self._log("Stop requested (scaffold).")

    def _on_voice(self) -> None:
        self._log(
            "Voice input placeholder: will capture speech-to-text and pass text to planner. "
            "Requires opt-in + dependencies."
        )


def run_app() -> None:
    app = GhostHandsApp()
    app.mainloop()
