"""GhostHands Tkinter desktop application.

Beautiful, eye-catching, user-friendly interface built with Tkinter.
Designed to be simple, modern, and functional.

Pipeline: Observe -> Understand -> Plan -> Execute -> Verify -> Recover
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox

from agent.intent_router import parse_instruction
from agent.orchestrator import GhostHandsOrchestrator
from config import CONFIG
from interface.voice_input import is_voice_available, listen_once, speak


class GhostHandsApp(tk.Tk):
    """Main GhostHands application window."""

    def __init__(self) -> None:
        super().__init__()
        self.title("GhostHands")
        self.geometry("1280x820")
        self.minsize(1080, 720)
        self.configure(bg="#0f172a")
        self._listening = False
        self._running = False
        self._orchestrator: GhostHandsOrchestrator | None = None
        self._build_ui()

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.colors = {
            "bg": "#0f172a",
            "panel": "#1e293b",
            "panel2": "#334155",
            "border": "#475569",
            "text": "#f8fafc",
            "muted": "#94a3b8",
            "accent": "#8b5cf6",
            "accent_glow": "#a78bfa",
            "accent2": "#22d3ee",
            "success": "#4ade80",
            "danger": "#f87171",
            "warn": "#fbbf24",
            "dim": "#64748b",
        }
        c = self.colors

        # Root container with subtle padding
        root = tk.Frame(self, bg=c["bg"])
        root.pack(fill="both", expand=True, padx=24, pady=20)

        # Header bar (brand + subtitle)
        header = tk.Frame(root, bg=c["bg"])
        header.pack(fill="x", pady=(0, 16))

        brand = tk.Frame(header, bg=c["bg"])
        brand.pack(anchor="w")
        tk.Label(
            brand,
            text="GHOSTHANDS",
            bg=c["bg"],
            fg=c["text"],
            font=("Segoe UI", 30, "bold"),
        ).pack(anchor="w")
        tk.Label(
            brand,
            text="AI-powered desktop automation  |  Observe → Plan → Execute → Verify → Recover",
            bg=c["bg"],
            fg=c["muted"],
            font=("Segoe UI", 12),
        ).pack(anchor="w", pady=(4, 0))

        # Accent underline
        line = tk.Frame(root, bg=c["accent"], height=3)
        line.pack(fill="x", pady=(0, 24))

        # Main body: left (controls) | right (status)
        body = tk.Frame(root, bg=c["bg"])
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        body.grid_rowconfigure(0, weight=1)

        left = self._panel(body, c)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        right = self._panel(body, c)
        right.grid(row=0, column=1, sticky="nsew")

        # --- Left panel: Command Center ---
        self._section(left, c, "Command Center", "Describe what you want done. GhostHands will plan and validate every action before it runs.")

        input_wrap = tk.Frame(left, bg=c["panel"], padx=16, pady=8)
        input_wrap.pack(fill="x")
        self.task_input = tk.Text(
            input_wrap,
            height=6,
            wrap="word",
            bg=c["panel2"],
            fg=c["text"],
            insertbackground=c["accent"],
            relief="flat",
            font=("Segoe UI", 11),
            padx=12,
            pady=12,
            highlightthickness=1,
            highlightbackground=c["border"],
            highlightcolor=c["accent"],
        )
        self.task_input.pack(fill="x")
        self.task_input.insert(
            "1.0",
            "Open Notepad, type 'Hello from GhostHands', save the file, and verify it.",
        )

        # Hint under input
        tk.Label(
            left,
            text="Tip: you can also click 'Speak Command' and talk — GhostHands listens and acts.",
            bg=c["panel"],
            fg=c["muted"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
        ).pack(anchor="w", padx=16, pady=(6, 0))

        # Controls row
        controls = tk.Frame(left, bg=c["panel"], padx=16, pady=10)
        controls.pack(fill="x")
        self._btn(controls, "Run Demo", self._on_run, c["accent"], "#ffffff").pack(side="left")
        self._btn(controls, "Speak Command", self._on_voice, c["accent2"], "#0b1220").pack(side="left", padx=8)
        self._btn(controls, "Pause / Resume", self._on_pause, c["panel2"], c["text"]).pack(side="left")
        self._btn(controls, "Stop", self._on_stop, c["danger"], "#ffffff").pack(side="left", padx=8)

        # --- Left panel: Activity Log ---
        self._section(left, c, "Activity Log", "Real-time execution history, verification results, and safety messages.", pad_top=20)
        log_wrap = tk.Frame(left, bg=c["panel"], padx=16, pady=(0, 16))
        log_wrap.pack(fill="both", expand=True)
        self.log = tk.Text(
            log_wrap,
            wrap="word",
            bg="#0b1220",
            fg="#e2e8f0",
            insertbackground=c["text"],
            relief="flat",
            font=("Consolas", 10),
            padx=12,
            pady=12,
            highlightthickness=1,
            highlightbackground=c["border"],
        )
        self.log.pack(fill="both", expand=True)

        # --- Right panel: System Status ---
        self._section(right, c, "System Status", "Live agent state and safety guardrails.")
        status_box = tk.Frame(right, bg=c["panel"], padx=16, pady=8)
        status_box.pack(fill="x")
        tk.Label(status_box, text="Current state", bg=c["panel"], fg=c["muted"], font=("Segoe UI", 10)).pack(anchor="w")
        self.status_var = tk.StringVar(value="IDLE")
        self.status_badge = tk.Label(
            status_box,
            textvariable=self.status_var,
            bg="#1e1b4b",
            fg=c["accent2"],
            font=("Segoe UI", 16, "bold"),
            padx=16,
            pady=10,
            relief="flat",
        )
        self.status_badge.pack(anchor="w", pady=(8, 14), fill="x")

        # Key metrics
        info = tk.Frame(right, bg=c["panel2"], padx=14, pady=14)
        info.pack(fill="x", padx=16, pady=(12, 0))
        for label, value in [
            ("Voice", "Enabled (free Windows SAPI)"),
            ("Mode", "Safe validated actions"),
            ("Pipeline", "Observe → Plan → Execute → Verify"),
            ("Platform", "Windows desktop automation"),
        ]:
            row = tk.Frame(info, bg=c["panel2"])
            row.pack(fill="x", pady=4)
            tk.Label(row, text=label, bg=c["panel2"], fg=c["muted"], font=("Segoe UI", 10), width=10, anchor="w").pack(side="left")
            tk.Label(row, text=value, bg=c["panel2"], fg=c["text"], font=("Segoe UI", 10, "bold"), anchor="w").pack(side="left")

        # --- Right panel: Safety Guardrails ---
        self._section(right, c, "Safety Guardrails", "You stay in control at every step.", pad_top=16)
        safety = tk.Frame(right, bg=c["panel"], padx=16, pady=(0, 10))
        safety.pack(fill="x")
        for item in [
            "Emergency Stop and Pause / Resume controls",
            "Action schema validation before every execution",
            "No arbitrary code execution from AI output",
            "Confirmation for destructive / critical actions",
            "Voice commands use the same safe pipeline",
        ]:
            tk.Label(
                safety,
                text=f"•  {item}",
                bg=c["panel"],
                fg=c["text"],
                font=("Segoe UI", 10),
                anchor="w",
                justify="left",
            ).pack(anchor="w", pady=3)

        # --- Right panel: Voice ---
        self._section(right, c, "Voice Control", "Speak your task — GhostHands listens, understands, and acts.", pad_top=16)
        voice_box = tk.Frame(right, bg=c["panel"], padx=16, pady=(0, 16))
        voice_box.pack(fill="x")
        self._btn(voice_box, "Speak Status", self._on_speak_status, c["panel2"], c["text"]).pack(side="left")
        self.voice_note = tk.Label(
            voice_box,
            text="Microphone ready" if is_voice_available() else "Windows speech not detected",
            bg=c["panel"],
            fg=c["muted"],
            font=("Segoe UI", 10),
        )
        self.voice_note.pack(side="left", padx=12)

        # Welcome log
        self._log("Ready. GhostHands interface loaded.", "success")
        self._log("Voice is enabled (free Windows speech recognition + TTS).", "muted")
        self._log("Click 'Run Demo' for the Notepad end-to-end automation demo.", "muted")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _panel(self, parent: tk.Frame, c: dict) -> tk.Frame:
        panel = tk.Frame(parent, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        return panel

    def _section(self, parent: tk.Frame, c: dict, title: str, subtitle: str, pad_top: int = 0) -> None:
        wrap = tk.Frame(parent, bg=c["panel"], padx=16, pady=(pad_top, 6))
        wrap.pack(fill="x")
        tk.Label(wrap, text=title, bg=c["panel"], fg=c["text"], font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(wrap, text=subtitle, bg=c["panel"], fg=c["muted"], font=("Segoe UI", 9.5)).pack(anchor="w", pady=(2, 0))

    def _btn(self, parent: tk.Frame, text: str, command, bg: str, fg: str) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=bg,
            activeforeground=fg,
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=10,
            cursor="hand2",
            highlightthickness=0,
            bd=0,
        )

    def _log(self, message: str, level: str = "muted") -> None:
        c = self.colors
        tag = level
        self.log.insert("end", f"{message}\n", tag)
        # Configure tags for colors
        self.log.tag_configure("success", foreground=c["success"])
        self.log.tag_configure("muted", foreground=c["muted"])
        self.log.tag_configure("error", foreground=c["danger"])
        self.log.tag_configure("warn", foreground=c["warn"])
        self.log.see("end")

    def _set_status(self, value: str) -> None:
        self.status_var.set(value)
        c = self.colors
        color = c["accent2"]
        if value in ("RUNNING", "LISTENING"):
            color = c["accent"]
        elif value in ("COMPLETED",):
            color = c["success"]
        elif value in ("FAILED", "STOPPED", "STOPPING"):
            color = c["danger"]
        elif value == "PAUSED":
            color = c["warn"]
        self.status_badge.configure(fg=color)

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def _on_run(self) -> None:
        if self._running:
            return
        task = self.task_input.get("1.0", "end").strip()
        intent = parse_instruction(task)
        self._log(f"Run requested: {task}", "muted")
        if not intent.supported:
            self._set_status("IDLE")
            self._log(f"Not supported yet: {intent.reason}", "warn")
            if CONFIG.voice.speak_responses:
                threading.Thread(target=speak, args=("That command is not supported yet.",), daemon=True).start()
            return

        self._running = True
        self._set_status("RUNNING")
        self._log(f"Intent: {intent.name} ({intent.reason})", "success")
        if CONFIG.voice.speak_responses:
            threading.Thread(target=speak, args=("Starting the Notepad demo now.",), daemon=True).start()

        def worker() -> None:
            try:
                self._orchestrator = GhostHandsOrchestrator()
                result = self._orchestrator.run_notepad_demo(
                    text="Hello from GhostHands",
                    on_step=lambda msg: self.after(0, lambda m=msg: self._log(m, "muted")),
                )
                self.after(0, lambda: self._handle_run_result(result))
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                self.after(0, lambda m=msg: self._handle_run_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_run_result(self, result) -> None:
        self._running = False
        if result.ok:
            self._set_status("COMPLETED")
            self._log(f"Success: {result.message}", "success")
            if result.output_path:
                self._log(f"Output file: {result.output_path}", "success")
            if self._orchestrator:
                for e in self._orchestrator.history.entries():
                    self._log(f"[history] {e.action_type}: {e.status} - {e.message}", "muted")
            if CONFIG.voice.speak_responses:
                threading.Thread(target=speak, args=("Task completed successfully.",), daemon=True).start()
        else:
            self._set_status("FAILED")
            self._log(f"Failed: {result.message}", "error")
            if self._orchestrator:
                for e in self._orchestrator.history.entries():
                    self._log(f"[history] {e.action_type}: {e.status} - {e.message}", "muted")
            if CONFIG.voice.speak_responses:
                threading.Thread(target=speak, args=("Task failed. Check the activity log.",), daemon=True).start()

    def _handle_run_error(self, message: str) -> None:
        self._running = False
        self._set_status("FAILED")
        self._log(f"Error: {message}", "error")

    def _on_pause(self) -> None:
        if not self._orchestrator:
            self._log("No running task to pause.", "warn")
            return
        if self.status_var.get() == "PAUSED":
            self._orchestrator.resume()
            self._set_status("RUNNING")
            self._log("Resumed.", "success")
        else:
            self._orchestrator.pause()
            self._set_status("PAUSED")
            self._log("Paused.", "warn")

    def _on_stop(self) -> None:
        if self._orchestrator:
            self._orchestrator.request_stop()
        self._set_status("STOPPING")
        self._log("Stop requested.", "warn")

    def _on_speak_status(self) -> None:
        text = f"GhostHands status is {self.status_var.get()}"
        self._log(f"Speaking: {text}", "muted")
        threading.Thread(target=speak, args=(text,), daemon=True).start()

    def _on_voice(self) -> None:
        if self._listening:
            return
        if not CONFIG.voice.enabled:
            messagebox.showinfo("Voice disabled", "Enable voice in .env (GHOSTHANDS_VOICE_ENABLED=true).")
            return
        self._listening = True
        self._set_status("LISTENING")
        self._log("Listening for voice command...", "muted")
        self.voice_note.config(text="Listening...")

        def worker() -> None:
            result = listen_once(timeout_seconds=8)
            self.after(0, lambda: self._handle_voice_result(result))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_voice_result(self, result) -> None:
        self._listening = False
        self.voice_note.config(text="Microphone ready" if is_voice_available() else "Windows speech not detected")
        if result.ok and result.text:
            self.task_input.delete("1.0", "end")
            self.task_input.insert("1.0", result.text)
            self._set_status("IDLE")
            self._log(f"Voice command recognized: {result.text}", "success")
            threading.Thread(target=speak, args=("Command captured. Starting now.",), daemon=True).start()
            self.after(300, self._on_run)
        else:
            self._set_status("IDLE")
            self._log(f"Voice input: {result.message}", "warn")


def run_app() -> None:
    app = GhostHandsApp()
    app.mainloop()
