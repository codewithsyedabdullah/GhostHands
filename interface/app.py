"""GhostHands modern desktop UI (customtkinter).

A chat-style assistant: you talk or type, GhostHands answers with live plan
cards, progress, screenshots and results. Rounded cards, dark theme, sidebar
with quick actions and history, and an in-app Settings dialog for the API key.
"""

from __future__ import annotations

import os
import threading
from tkinter import messagebox

import customtkinter as ctk

from config import CONFIG
from interface import settings_store
from interface.voice_input import listen_once, pick_engine, speak
from perception.screen_capture import capture_screenshot

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

C = {
    "bg": "#0A0E1A", "side": "#0F1424", "card": "#151C30", "card2": "#1C2540", "line": "#263052",
    "text": "#E8EDF8", "muted": "#8E9BBA", "accent": "#7C5CFF", "accent_hover": "#6A49F0",
    "teal": "#22D3BE", "teal_hover": "#19B5A3", "red": "#EF4444", "red_hover": "#D93636",
    "amber": "#F59E0B", "green": "#22C55E", "user": "#5B43D6",
}

STATUS = {
    "IDLE": ("Ready", "#1F6F66"), "RUNNING": ("Working", "#5B43D6"), "LISTENING": ("Listening", "#B45309"),
    "PAUSED": ("Paused", "#B45309"), "COMPLETED": ("Done", "#15803D"), "FAILED": ("Failed", "#B91C1C"),
    "STOPPED": ("Stopped", "#B91C1C"), "STOPPING": ("Stopping", "#B91C1C"),
}

QUICK = [
    ("Write a note", "Open Notepad and write 'Hello from GhostHands'"),
    ("Search the web", "Search Google for latest AI news"),
    ("Calculator", "Calculate 125 * 8"),
    ("Screenshot", "Take a screenshot"),
    ("Open YouTube", "Open YouTube"),
    ("Create a file", "Create a file named todo with text buy milk"),
    ("Combo", "Open Calculator and then take a screenshot"),
    ("Volume up", "Volume up"),
    ("Time", "What time is it"),
]

STEP_ICON = {"queued": ("\u25CB", C["muted"]), "running": ("\u25B6", C["accent"]), "ok": ("\u2713", C["green"]),
             "failed": ("\u2717", C["red"]), "retry": ("\u21BB", C["amber"])}


def _font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)


class GhostHandsApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(CONFIG.app_name)
        self.geometry("920x640")
        self.minsize(760, 520)
        self.configure(fg_color=C["bg"])
        self._listening = False
        self._running = False
        self._orchestrator = None
        self._history: list[str] = []
        self._step_labels: list = []
        self._images: list = []
        self.auto_run_voice = ctk.BooleanVar(value=True)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self.bind("<Escape>", lambda _e: self._on_stop())
        self._refresh_engine_labels()
        self._welcome()

    # ---------------------------------------------------------------- sidebar
    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=200, corner_radius=0, fg_color=C["side"])
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        side.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(side, text="GhostHands", font=_font(18, "bold"), text_color=C["text"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(16, 0))
        ctk.CTkLabel(side, text="PC control by voice", font=_font(10), text_color=C["muted"]).grid(
            row=1, column=0, sticky="w", padx=14, pady=(0, 12))

        ctk.CTkButton(
            side, text="+ New chat", height=32, corner_radius=10, font=_font(12, "bold"),
            fg_color=C["accent"], hover_color=C["accent_hover"], command=self._new_chat,
        ).grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 10))

        ctk.CTkLabel(side, text="QUICK ACTIONS", font=_font(9, "bold"), text_color=C["muted"]).grid(
            row=3, column=0, sticky="w", padx=14, pady=(2, 2))
        quick = ctk.CTkScrollableFrame(side, fg_color="transparent", corner_radius=0)
        quick.grid(row=4, column=0, sticky="nsew", padx=6)
        for label, command in QUICK:
            ctk.CTkButton(
                quick, text=label, anchor="w", height=28, corner_radius=8, font=_font(11),
                fg_color="transparent", hover_color=C["card2"], text_color=C["text"],
                command=lambda c=command: self._use_text(c),
            ).pack(fill="x", padx=4, pady=1)

        ctk.CTkLabel(side, text="RECENT", font=_font(9, "bold"), text_color=C["muted"]).grid(
            row=5, column=0, sticky="w", padx=14, pady=(8, 2))
        self.history_frame = ctk.CTkScrollableFrame(side, fg_color="transparent", corner_radius=0, height=100)
        self.history_frame.grid(row=6, column=0, sticky="ew", padx=6)

        card = ctk.CTkFrame(side, corner_radius=10, fg_color=C["card"])
        card.grid(row=7, column=0, sticky="ew", padx=10, pady=(8, 6))
        self.planner_label = ctk.CTkLabel(card, text="", font=_font(10), text_color=C["text"], anchor="w", justify="left", wraplength=160)
        self.planner_label.pack(fill="x", padx=10, pady=(8, 0))
        self.voice_label = ctk.CTkLabel(card, text="", font=_font(10), text_color=C["muted"], anchor="w", justify="left", wraplength=160)
        self.voice_label.pack(fill="x", padx=10, pady=(2, 0))
        self.screen_label = ctk.CTkLabel(card, text="\u25CF  Watching your screen", font=_font(10), text_color=C["teal"], anchor="w", justify="left", wraplength=160)
        self.screen_label.pack(fill="x", padx=10, pady=(2, 8))

        ctk.CTkButton(
            side, text="Settings / API key", height=30, corner_radius=8, font=_font(11, "bold"),
            fg_color=C["card2"], hover_color=C["line"], text_color=C["text"], command=self._open_settings,
        ).grid(row=8, column=0, sticky="ew", padx=10, pady=(0, 14))

    # ------------------------------------------------------------------- main
    def _build_main(self) -> None:
        main = ctk.CTkFrame(self, corner_radius=0, fg_color=C["bg"])
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(main, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=26, pady=(20, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="What should I do?", font=_font(22, "bold"), text_color=C["text"]).grid(row=0, column=0, sticky="w")
        self.status_pill = ctk.CTkLabel(
            top, text="Ready", width=110, height=30, corner_radius=15, fg_color=STATUS["IDLE"][1],
            text_color="white", font=_font(12, "bold"),
        )
        self.status_pill.grid(row=0, column=1, sticky="e")
        self.status_name = "IDLE"

        self.chat = ctk.CTkScrollableFrame(main, fg_color=C["bg"], corner_radius=0)
        self.chat.grid(row=1, column=0, sticky="nsew", padx=18)

        bar = ctk.CTkFrame(main, corner_radius=20, fg_color=C["card"], border_width=1, border_color=C["line"])
        bar.grid(row=2, column=0, sticky="ew", padx=26, pady=(8, 22))
        bar.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(bar, height=4, corner_radius=2, progress_color=C["teal"], fg_color=C["card2"])
        self.progress.grid(row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(12, 6))
        self.progress.set(0)
        self.input = ctk.CTkTextbox(
            bar, height=58, corner_radius=14, fg_color=C["card2"], text_color=C["text"], font=_font(14),
            wrap="word", border_width=0,
        )
        self.input.grid(row=1, column=0, sticky="ew", padx=(18, 10), pady=(0, 8))
        self.input.bind("<Return>", self._on_enter)

        actions = ctk.CTkFrame(bar, fg_color="transparent")
        actions.grid(row=1, column=1, sticky="e", padx=(0, 16), pady=(0, 8))
        ctk.CTkButton(
            actions, text="Speak", width=84, height=40, corner_radius=12, font=_font(13, "bold"),
            fg_color=C["teal"], hover_color=C["teal_hover"], text_color="#052E2A", command=self._on_voice,
        ).pack(side="left", padx=3)
        ctk.CTkButton(
            actions, text="Run", width=84, height=40, corner_radius=12, font=_font(13, "bold"),
            fg_color=C["accent"], hover_color=C["accent_hover"], command=self._on_run,
        ).pack(side="left", padx=3)

        tools = ctk.CTkFrame(bar, fg_color="transparent")
        tools.grid(row=2, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 12))
        for text, cmd, color, hover in (
            ("Pause", self._on_pause, C["card2"], C["line"]),
            ("Stop", self._on_stop, "#3A1A22", C["red"]),
            ("Screenshot", self._on_capture_screen, C["card2"], C["line"]),
        ):
            ctk.CTkButton(
                tools, text=text, width=92, height=30, corner_radius=10, font=_font(12),
                fg_color=color, hover_color=hover, text_color=C["text"], command=cmd,
            ).pack(side="left", padx=(0, 8))
        ctk.CTkSwitch(
            tools, text="Run voice commands automatically", variable=self.auto_run_voice, font=_font(12),
            text_color=C["muted"], progress_color=C["teal"],
        ).pack(side="right")

    # ------------------------------------------------------------------ chat
    def _scroll_bottom(self) -> None:
        try:
            self.chat._parent_canvas.yview_moveto(1.0)
        except Exception:  # noqa: BLE001
            pass

    def _bubble(self, text: str, kind: str = "bot") -> ctk.CTkLabel:
        """kind: user | bot | success | error | warn | muted"""
        row = ctk.CTkFrame(self.chat, fg_color="transparent")
        row.pack(fill="x", pady=4)
        styles = {
            "user": (C["user"], "white", "e"), "bot": (C["card"], C["text"], "w"),
            "success": ("#12301F", "#86EFAC", "w"), "error": ("#3A1A22", "#FCA5A5", "w"),
            "warn": ("#3A2A0E", "#FCD34D", "w"), "muted": ("transparent", C["muted"], "w"),
        }
        fg, tc, side = styles.get(kind, styles["bot"])
        label = ctk.CTkLabel(
            row, text=text, fg_color=fg, text_color=tc, corner_radius=16, font=_font(13),
            wraplength=620, justify="left", anchor="w", padx=14, pady=10,
        )
        label.pack(anchor=side, padx=10)
        self._scroll_bottom()
        return label

    def _welcome(self) -> None:
        self._bubble(
            "Hi! I can control this computer for you. Type a command or press Speak.\n"
            "Try: 'Open Notepad and write hello', 'Search Google for cats', 'Calculate 125 * 8'.",
            "bot",
        )

    def _new_chat(self) -> None:
        if self._running:
            return
        for child in self.chat.winfo_children():
            child.destroy()
        self._step_labels = []
        self._images = []
        self.progress.set(0)
        self._welcome()

    def _log(self, message: str, level: str = "muted") -> None:
        kind = {"error": "error", "success": "success", "warn": "warn"}.get(level, "muted")
        self._bubble(message, kind)

    # ----------------------------------------------------------------- state
    def _set_status(self, value: str) -> None:
        self.status_name = value
        text, color = STATUS.get(value, STATUS["IDLE"])
        self.status_pill.configure(text=text, fg_color=color)

    def _refresh_engine_labels(self) -> None:
        has_key = bool(os.getenv("LLM_API_KEY")) and os.getenv("LLM_PROVIDER", "mock").lower() != "mock"
        model = os.getenv("LLM_MODEL", "")
        self.planner_label.configure(text=f"AI planner on ({model})" if has_key else "Offline skills (add an API key for more)")
        self.voice_label.configure(text="Voice: Whisper" if pick_engine() == "whisper" else "Voice: Windows dictation")

    def _say(self, text: str) -> None:
        if CONFIG.voice.speak_responses and text:
            threading.Thread(target=speak, args=(text,), daemon=True).start()

    def _use_text(self, text: str) -> None:
        self.input.delete("1.0", "end")
        self.input.insert("1.0", text)
        self.input.focus_set()

    def _remember(self, task: str) -> None:
        if task in self._history:
            self._history.remove(task)
        self._history.insert(0, task)
        del self._history[12:]
        for child in self.history_frame.winfo_children():
            child.destroy()
        for item in self._history:
            short = item if len(item) <= 30 else item[:27] + "..."
            ctk.CTkButton(
                self.history_frame, text=short, anchor="w", height=30, corner_radius=8, font=_font(12),
                fg_color="transparent", hover_color=C["card2"], text_color=C["muted"],
                command=lambda t=item: self._use_text(t),
            ).pack(fill="x", padx=4, pady=1)

    def _on_enter(self, event) -> str | None:
        if getattr(event, "state", 0) & 0x1:  # Shift+Enter inserts a newline
            return None
        self._on_run()
        return "break"

    # ------------------------------------------------------------- plan card
    def _show_plan(self, plan, source: str) -> None:
        card = ctk.CTkFrame(self.chat, corner_radius=16, fg_color=C["card"], border_width=1, border_color=C["line"])
        card.pack(anchor="w", padx=10, pady=4, fill="x")
        tag = "AI plan" if source == "llm" else "Plan"
        ctk.CTkLabel(card, text=f"{tag}: {plan.goal}", font=_font(12, "bold"), text_color=C["text"],
                     wraplength=600, justify="left", anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self._step_labels = []
        for i, action in enumerate(plan.actions):
            detail = (
                action.target.get("name") or action.target.get("title") or action.target.get("url")
                or action.params.get("text") or "+".join(map(str, action.params.get("keys", [])))
                or action.params.get("path")
                or (f"{action.params.get('seconds')}s" if "seconds" in action.params else "")
            )
            icon, color = STEP_ICON["running" if i == 0 else "queued"]
            lab = ctk.CTkLabel(card, text=f"{icon}  {action.type}  {str(detail)[:70]}", font=_font(12),
                               text_color=color, anchor="w", justify="left")
            lab.pack(fill="x", padx=18, pady=1)
            self._step_labels.append((lab, f"{action.type}  {str(detail)[:70]}"))
        ctk.CTkLabel(card, text="", height=4).pack()
        self.progress.set(0)
        self._scroll_bottom()

    def _set_step(self, index: int, state: str) -> None:
        if index >= len(self._step_labels):
            return
        label, text = self._step_labels[index]
        icon, color = STEP_ICON[state]
        label.configure(text=f"{icon}  {text}", text_color=color)

    def _on_progress(self, index: int, total: int, status: str) -> None:
        self._set_step(index, status)
        if status == "ok":
            self.progress.set((index + 1) / max(total, 1))
            self._set_step(index + 1, "running")
        self._scroll_bottom()

    # ------------------------------------------------------------------- run
    def _confirm_from_worker(self, plan) -> bool:
        """Ask for approval on the UI thread while the worker thread waits."""
        answer: dict[str, bool] = {}
        done = threading.Event()

        def ask() -> None:
            lines = "\n".join(f"{i + 1}. {a.type}  {a.target or a.params}"[:110] for i, a in enumerate(plan.actions[:15]))
            answer["ok"] = bool(messagebox.askyesno("Approve this plan?", f"{plan.goal}\n\n{lines}\n\nRun it on your computer?"))
            done.set()

        self.after(0, ask)
        done.wait(300)
        return answer.get("ok", False)

    def _on_run(self) -> None:
        if self._running:
            return
        task = self.input.get("1.0", "end").strip()
        if not task:
            return
        self.input.delete("1.0", "end")
        self._running = True
        self._remember(task)
        self._bubble(task, "user")
        self._set_status("RUNNING")
        self.progress.set(0)

        def worker() -> None:
            try:
                from agent.orchestrator import GhostHandsOrchestrator

                self._orchestrator = GhostHandsOrchestrator()
                # Autonomous ReAct loop: Observe -> Think -> Act -> Observe ...
                result = self._orchestrator.run_autonomous(
                    task,
                    confirm=self._confirm_action_from_worker,
                    on_step=lambda s: self.after(0, lambda m=s: self._bubble(m, "muted")),
                    on_progress=lambda i, n, _a, st: self.after(0, lambda: self._on_progress(i, n, st)),
                )
                self.after(0, lambda: self._handle_run_result(result))
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                self.after(0, lambda m=msg: self._handle_run_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def _confirm_action_from_worker(self, action) -> bool:
        """Ask for approval of a single autonomous action on the UI thread."""
        answer: dict[str, bool] = {}
        done = threading.Event()

        def ask() -> None:
            flag = "  [HIGH RISK]" if action.risk_level == "high" or action.requires_confirmation else ""
            detail = (
                action.target.get("name")
                or action.target.get("title")
                or action.target.get("url")
                or action.params.get("text")
                or action.params.get("url")
                or action.params.get("path")
                or "+".join(map(str, action.params.get("keys", [])))
            )
            answer["ok"] = bool(
                messagebox.askyesno(
                    "Approve this action?",
                    f"{action.type}{flag}\n{detail}\n\nRun it on your computer?",
                )
            )
            done.set()

        self.after(0, ask)
        done.wait(300)
        return answer.get("ok", False)

    def _handle_run_result(self, result) -> None:
        self._running = False
        if result.ok:
            self._set_status("COMPLETED")
            self.progress.set(1)
            extra = ""
            if getattr(result, "steps", None):
                extra = f" ({result.steps} step(s))"
            self._bubble(result.message + extra, "success")
            self._say(result.reply or "Done.")
        else:
            stopped = result.message.startswith("Stopped")
            self._set_status("STOPPED" if stopped else "FAILED")
            self._bubble(result.message, "warn" if stopped else "error")
            if self._orchestrator and not stopped:
                failures = [e for e in self._orchestrator.history.entries() if e.status == "failed"][-3:]
                for e in failures:
                    self._bubble(f"{e.action_type}: {e.message}", "muted")
            self._say("That did not work.")

    def _handle_run_error(self, message: str) -> None:
        self._running = False
        self._set_status("FAILED")
        self._bubble(f"Unexpected error: {message}", "error")

    def _on_pause(self) -> None:
        if not self._orchestrator or not self._running:
            return
        if self.status_name == "PAUSED":
            self._orchestrator.resume()
            self._set_status("RUNNING")
        else:
            self._orchestrator.pause()
            self._set_status("PAUSED")

    def _on_stop(self) -> None:
        if not self._running or not self._orchestrator:
            self._set_status("IDLE")
            return
        self._orchestrator.request_stop()
        self._set_status("STOPPING")

    # ----------------------------------------------------------------- voice
    def _on_voice(self) -> None:
        if self._listening or self._running:
            return
        if not CONFIG.voice.enabled:
            messagebox.showinfo("Voice disabled", "Set GHOSTHANDS_VOICE_ENABLED=true in .env.")
            return
        self._listening = True
        self._set_status("LISTENING")
        self._bubble("Listening... speak your command now.", "muted")

        def worker() -> None:
            result = listen_once(timeout_seconds=10)
            self.after(0, lambda: self._handle_voice_result(result))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_voice_result(self, result) -> None:
        self._listening = False
        self._set_status("IDLE")
        if result.ok and result.text:
            self._use_text(result.text)
            if self.auto_run_voice.get():
                self.after(150, self._on_run)
        else:
            self._bubble(f"I could not hear that: {result.message}", "warn")
            if result.engine in ("windows", ""):
                self._bubble("Tip: add an API key in Settings for much better voice recognition (Whisper).", "muted")

    # ------------------------------------------------------------ screenshot
    def _on_capture_screen(self) -> None:
        def worker() -> None:
            try:
                path = capture_screenshot("preview.png")
                self.after(0, lambda: self._show_image(path))
            except Exception:  # noqa: BLE001
                self.after(0, lambda: self._bubble("Screenshot failed.", "error"))

        threading.Thread(target=worker, daemon=True).start()

    def _show_image(self, path) -> None:
        try:
            from PIL import Image

            img = Image.open(path)
            img.thumbnail((560, 320))
            photo = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self._images.append(photo)
            row = ctk.CTkFrame(self.chat, corner_radius=16, fg_color=C["card"])
            row.pack(anchor="w", padx=10, pady=4)
            ctk.CTkLabel(row, text="", image=photo).pack(padx=8, pady=8)
            self._scroll_bottom()
        except Exception:  # noqa: BLE001
            self._bubble(f"Screenshot saved: {path}", "success")

    # -------------------------------------------------------------- settings
    def _open_settings(self) -> None:
        env = settings_store.read_env()
        win = ctk.CTkToplevel(self)
        win.title("Settings / API key")
        win.geometry("560x640")
        win.configure(fg_color=C["card"])
        win.after(150, win.lift)

        ctk.CTkLabel(win, text="Connect an AI provider", font=_font(20, "bold"), text_color=C["text"]).pack(anchor="w", padx=26, pady=(24, 0))
        ctk.CTkLabel(
            win, text="Optional. Unlocks free-form commands and accurate voice (Whisper).\nYour key is saved only in the .env file on this PC.",
            font=_font(12), text_color=C["muted"], justify="left",
        ).pack(anchor="w", padx=26, pady=(2, 8))

        preset_var = ctk.StringVar(value="Choose a preset...")
        status = ctk.CTkLabel(win, text="", font=_font(12), text_color=C["muted"], wraplength=500, justify="left")

        def field(label: str, value: str, show: str = "") -> ctk.CTkEntry:
            ctk.CTkLabel(win, text=label, font=_font(12), text_color=C["muted"]).pack(anchor="w", padx=26, pady=(10, 2))
            entry = ctk.CTkEntry(win, height=38, corner_radius=10, fg_color=C["card2"], border_color=C["line"], font=_font(13), show=show)
            if value:
                entry.insert(0, value)
            entry.pack(fill="x", padx=26)
            return entry

        def apply_preset(choice: str) -> None:
            values = settings_store.PRESETS.get(choice, {})
            for entry, k in ((model_entry, "LLM_MODEL"), (base_entry, "LLM_BASE_URL"), (stt_entry, "GHOSTHANDS_STT_MODEL")):
                if k in values:
                    entry.delete(0, "end")
                    entry.insert(0, values[k])
            status.configure(text="Preset applied. Paste your key, then Test key and Save.", text_color=C["muted"])

        ctk.CTkOptionMenu(
            win, values=list(settings_store.PRESETS), variable=preset_var, command=apply_preset, height=38,
            corner_radius=10, fg_color=C["card2"], button_color=C["accent"], button_hover_color=C["accent_hover"],
        ).pack(fill="x", padx=26)

        key_entry = field("API key", env.get("LLM_API_KEY", ""), show="\u2022")
        model_entry = field("Chat model", env.get("LLM_MODEL", "gpt-4o-mini"))
        base_entry = field("Base URL (blank = OpenAI)", env.get("LLM_BASE_URL", ""))
        stt_entry = field("Speech model (voice)", env.get("GHOSTHANDS_STT_MODEL", "whisper-1"))

        def collect() -> dict[str, str]:
            key = key_entry.get().strip()
            base = base_entry.get().strip()
            from agent.llm_provider import resolve_model, resolve_stt_model

            return {
                "LLM_PROVIDER": "openai" if key and preset_var.get() != "Offline only" else "mock",
                "LLM_API_KEY": key,
                "LLM_MODEL": resolve_model(base, model_entry.get().strip() or "gpt-4o-mini"),
                "LLM_BASE_URL": base,
                "GHOSTHANDS_STT_MODEL": resolve_stt_model(base, stt_entry.get().strip()),
                "GHOSTHANDS_STT_ENGINE": "auto",
            }

        def save() -> None:
            try:
                settings_store.save_env(collect())
            except OSError as exc:
                status.configure(text=f"Could not save .env: {exc}", text_color=C["red"])
                return
            self._refresh_engine_labels()
            self._bubble("Settings saved. API key: " + settings_store.mask_key(os.getenv("LLM_API_KEY", "")), "success")
            win.destroy()

        def test() -> None:
            values = collect()
            status.configure(text="Testing...", text_color=C["muted"])

            def worker() -> None:
                ok, msg = settings_store.check_connection(values["LLM_BASE_URL"], values["LLM_API_KEY"], values["LLM_MODEL"])
                self.after(0, lambda: status.configure(text=msg, text_color=C["green"] if ok else C["red"]))

            threading.Thread(target=worker, daemon=True).start()

        buttons = ctk.CTkFrame(win, fg_color="transparent")
        buttons.pack(fill="x", padx=26, pady=18)
        ctk.CTkButton(buttons, text="Test key", width=110, height=38, corner_radius=10, fg_color=C["card2"],
                      hover_color=C["line"], command=test).pack(side="left")
        ctk.CTkButton(buttons, text="Save", width=110, height=38, corner_radius=10, fg_color=C["accent"],
                      hover_color=C["accent_hover"], command=save).pack(side="left", padx=8)
        ctk.CTkButton(buttons, text="Cancel", width=90, height=38, corner_radius=10, fg_color="transparent",
                      hover_color=C["card2"], text_color=C["muted"], command=win.destroy).pack(side="left")
        status.pack(anchor="w", padx=26)


def run_app() -> None:
    app = GhostHandsApp()
    app.mainloop()
