"""Tkinter application bootstrap for GhostHands."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox

from config import CONFIG
from interface.voice_input import is_voice_available, listen_once, speak


class GhostHandsApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{CONFIG.app_name}")
        self.geometry("1220x760")
        self.minsize(1020, 680)
        self.configure(bg="#0b1220")
        self._listening = False
        self._running = False
        self._orchestrator = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.colors = {
            "bg": "#0b1220",
            "panel": "#121b2f",
            "panel2": "#17233b",
            "border": "#26324d",
            "text": "#e6edf7",
            "muted": "#9fb0cc",
            "accent": "#7c5cff",
            "accent2": "#2dd4bf",
            "danger": "#ef4444",
            "warn": "#f59e0b",
        }
        c = self.colors

        header = tk.Frame(self, bg=c["bg"], padx=24, pady=18)
        header.pack(fill="x")
        tk.Label(
            header, text="GhostHands", bg=c["bg"], fg=c["text"], font=("Segoe UI", 28, "bold")
        ).pack(anchor="w")
        tk.Label(
            header,
            text="AI desktop agent for real Windows automation, with built-in voice control",
            bg=c["bg"],
            fg=c["muted"],
            font=("Segoe UI", 11),
        ).pack(anchor="w", pady=(4, 0))

        shell = tk.Frame(self, bg=c["bg"], padx=20, pady=8)
        shell.pack(fill="both", expand=True)
        shell.grid_columnconfigure(0, weight=3)
        shell.grid_columnconfigure(1, weight=2)
        shell.grid_rowconfigure(0, weight=1)

        left = tk.Frame(shell, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        right = tk.Frame(shell, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        right.grid(row=0, column=1, sticky="nsew")

        self._section(left, "Command Center", "Type a task or use voice. GhostHands will validate actions before execution.")
        input_wrap = tk.Frame(left, bg=c["panel"], padx=18, pady=6)
        input_wrap.pack(fill="x")
        self.task_input = tk.Text(
            input_wrap,
            height=6,
            wrap="word",
            bg=c["panel2"],
            fg=c["text"],
            insertbackground=c["text"],
            relief="flat",
            font=("Segoe UI", 11),
            padx=12,
            pady=12,
        )
        self.task_input.pack(fill="x")
        self.task_input.insert(
            "1.0",
            "Open Notepad, type 'Hello from GhostHands', save the file, and verify it.",
        )

        controls = tk.Frame(left, bg=c["panel"], padx=18, pady=8)
        controls.pack(fill="x")
        self._btn(controls, "Run Demo", self._on_run, c["accent"]).pack(side="left")
        self._btn(controls, "Speak Command", self._on_voice, c["accent2"], fg="#06231f").pack(side="left", padx=8)
        self._btn(controls, "Pause/Resume", self._on_pause, "#334155").pack(side="left")
        self._btn(controls, "Stop", self._on_stop, c["danger"]).pack(side="left", padx=8)

        self._section(left, "Activity Log", "Real-time execution history and system messages.")
        log_wrap = tk.Frame(left, bg=c["panel"], padx=18, pady=(0, 18))
        log_wrap.pack(fill="both", expand=True)
        self.log = tk.Text(
            log_wrap,
            wrap="word",
            bg="#0d1628",
            fg="#d7e3f7",
            insertbackground=c["text"],
            relief="flat",
            font=("Consolas", 10),
            padx=12,
            pady=12,
        )
        self.log.pack(fill="both", expand=True)

        self._section(right, "System Status", "Live agent state and safety controls.")
        status_box = tk.Frame(right, bg=c["panel"], padx=18, pady=6)
        status_box.pack(fill="x")
        tk.Label(status_box, text="Current state", bg=c["panel"], fg=c["muted"], font=("Segoe UI", 10)).pack(anchor="w")
        self.status_var = tk.StringVar(value="IDLE")
        self.status_badge = tk.Label(
            status_box,
            textvariable=self.status_var,
            bg="#1f2a44",
            fg=c["accent2"],
            font=("Segoe UI", 14, "bold"),
            padx=14,
            pady=10,
        )
        self.status_badge.pack(anchor="w", pady=(8, 14), fill="x")

        info = tk.Frame(right, bg=c["panel2"], padx=14, pady=14)
        info.pack(fill="x", padx=18)
        for label, value in [
            ("Voice", "Enabled (Windows built-in, free)"),
            ("Mode", "Safe validated actions only"),
            ("Pipeline", "Observe -> Plan -> Execute -> Verify"),
            ("Platform", "Windows desktop automation"),
        ]:
            row = tk.Frame(info, bg=c["panel2"])
            row.pack(fill="x", pady=4)
            tk.Label(row, text=label, bg=c["panel2"], fg=c["muted"], font=("Segoe UI", 10), width=10, anchor="w").pack(side="left")
            tk.Label(row, text=value, bg=c["panel2"], fg=c["text"], font=("Segoe UI", 10, "bold"), anchor="w").pack(side="left")

        self._section(right, "Safety Guardrails", "The agent stays under your control.")
        safety = tk.Frame(right, bg=c["panel"], padx=18, pady=(0, 10))
        safety.pack(fill="x")
        for item in [
            "Emergency Stop and Pause controls",
            "Action schema validation before execution",
            "No arbitrary code execution from model output",
            "Confirmation for destructive/critical actions",
            "Voice commands use the same safe pipeline",
        ]:
            tk.Label(safety, text=f"• {item}", bg=c["panel"], fg=c["text"], font=("Segoe UI", 10), anchor="w", justify="left").pack(anchor="w", pady=3)

        self._section(right, "Voice", "Use free Windows speech recognition and speech response.")
        voice_box = tk.Frame(right, bg=c["panel"], padx=18, pady=(0, 18))
        voice_box.pack(fill="x")
        self._btn(voice_box, "Speak Status", self._on_speak_status, "#334155").pack(side="left")
        self.voice_note = tk.Label(
            voice_box,
            text="Microphone ready" if is_voice_available() else "Windows speech not detected",
            bg=c["panel"],
            fg=c["muted"],
            font=("Segoe UI", 10),
        )
        self.voice_note.pack(side="left", padx=12)

        self._log("Ready. GhostHands UI loaded.")
        self._log("Voice is enabled (free Windows speech recognition + TTS).")
        self._log("Tip: click 'Run Demo' for the Notepad end-to-end automation demo.")

    def _section(self, parent: tk.Frame, title: str, subtitle: str) -> None:
        c = self.colors
        wrap = tk.Frame(parent, bg=c["panel"], padx=18, pady=(18, 6))
        wrap.pack(fill="x")
        tk.Label(wrap, text=title, bg=c["panel"], fg=c["text"], font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(wrap, text=subtitle, bg=c["panel"], fg=c["muted"], font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))

    def _btn(self, parent: tk.Frame, text: str, command, bg: str, fg: str = "white") -> tk.Button:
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
            padx=14,
            pady=10,
            cursor="hand2",
        )

    def _log(self, message: str) -> None:
        self.log.insert("end", f"{message}\n")
        self.log.see("end")

    def _set_status(self, value: str) -> None:
        self.status_var.set(value)

    def _on_run(self) -> None:
        if self._running:
            return
        task = self.task_input.get("1.0", "end").strip()
        from agent.intent_router import parse_instruction

        intent = parse_instruction(task)
        self._log(f"Run requested: {task}")
        if not intent.supported:
            self._set_status("IDLE")
            self._log(f"Not supported yet: {intent.reason}")
            if CONFIG.voice.speak_responses:
                threading.Thread(target=speak, args=("That command is not supported yet.",), daemon=True).start()
            return

        self._running = True
        self._set_status("RUNNING")
        self._log(f"Intent: {intent.name} ({intent.reason})")
        if CONFIG.voice.speak_responses:
            threading.Thread(target=speak, args=("Starting the Notepad demo now.",), daemon=True).start()

        def worker() -> None:
            try:
                from agent.orchestrator import GhostHandsOrchestrator

                self._orchestrator = GhostHandsOrchestrator()
                result = self._orchestrator.run_notepad_demo(
                    text="Hello from GhostHands",
                    on_step=lambda msg: self.after(0, lambda m=msg: self._log(m)),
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
            self._log(f"Success: {result.message}")
            if result.output_path:
                self._log(f"Output file: {result.output_path}")
            if self._orchestrator:
                for e in self._orchestrator.history.entries():
                    self._log(f"[history] {e.action_type}: {e.status} - {e.message}")
            if CONFIG.voice.speak_responses:
                threading.Thread(target=speak, args=("Task completed successfully.",), daemon=True).start()
        else:
            self._set_status("FAILED")
            self._log(f"Failed: {result.message}")
            if self._orchestrator:
                for e in self._orchestrator.history.entries():
                    self._log(f"[history] {e.action_type}: {e.status} - {e.message}")
            if CONFIG.voice.speak_responses:
                threading.Thread(target=speak, args=("Task failed. Check the activity log.",), daemon=True).start()

    def _handle_run_error(self, message: str) -> None:
        self._running = False
        self._set_status("FAILED")
        self._log(f"Error: {message}")

    def _on_pause(self) -> None:
        if not self._orchestrator:
            self._log("No running task to pause.")
            return
        if self.status_var.get() == "PAUSED":
            self._orchestrator.resume()
            self._set_status("RUNNING")
            self._log("Resumed.")
        else:
            self._orchestrator.pause()
            self._set_status("PAUSED")
            self._log("Paused.")

    def _on_stop(self) -> None:
        if self._orchestrator:
            self._orchestrator.request_stop()
        self._set_status("STOPPING")
        self._log("Stop requested.")

    def _on_speak_status(self) -> None:
        text = f"GhostHands status is {self.status_var.get()}"
        self._log(f"Speaking: {text}")
        threading.Thread(target=speak, args=(text,), daemon=True).start()

    def _on_voice(self) -> None:
        if self._listening:
            return
        if not CONFIG.voice.enabled:
            messagebox.showinfo("Voice disabled", "Enable voice in .env (GHOSTHANDS_VOICE_ENABLED=true).")
            return
        self._listening = True
        self._set_status("LISTENING")
        self._log("Listening for voice command...")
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
            self._log(f"Voice command recognized: {result.text}")
            threading.Thread(target=speak, args=("Command captured. Starting now.",), daemon=True).start()
            # Auto-run after voice capture so users can speak and it executes.
            self.after(300, self._on_run)
        else:
            self._set_status("IDLE")
            self._log(f"Voice input: {result.message}")


def run_app() -> None:
    app = GhostHandsApp()
    app.mainloop()
