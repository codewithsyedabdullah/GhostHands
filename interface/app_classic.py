"""GhostHands classic Tkinter UI (automatic fallback if customtkinter is missing).

Command center, live plan + progress, activity log, voice input, screenshot
preview, command history and an in-app Settings dialog for the API key.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from config import CONFIG
from interface import settings_store
from interface.voice_input import listen_once, pick_engine, speak
from perception.screen_capture import capture_screenshot

EXAMPLES = [
    "Open Notepad and write 'Hello from GhostHands'",
    "Search Google for latest AI news",
    "Calculate 125 * 8",
    "Take a screenshot",
    "Open YouTube",
    "Create a file named todo with text buy milk",
    "Open Calculator and then take a screenshot",
    "Volume up",
    "What time is it",
]

COLORS = {
    "bg": "#0b1220", "panel": "#121b2f", "panel2": "#17233b", "border": "#26324d",
    "text": "#e6edf7", "muted": "#9fb0cc", "accent": "#7c5cff", "accent2": "#2dd4bf",
    "danger": "#ef4444", "warn": "#f59e0b", "success": "#22c55e",
}

STATUS_COLORS = {
    "IDLE": "accent2", "RUNNING": "accent", "LISTENING": "accent", "PLANNING": "accent",
    "COMPLETED": "success", "FAILED": "danger", "STOPPED": "danger", "STOPPING": "danger",
    "PAUSED": "warn",
}


class GhostHandsApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(CONFIG.app_name)
        self.geometry("1360x880")
        self.minsize(1100, 740)
        self.configure(bg=COLORS["bg"])
        self.colors = COLORS
        self._listening = False
        self._running = False
        self._orchestrator = None
        self._history: list[str] = []
        self._rows: list[str] = []
        self.auto_run_voice = tk.BooleanVar(value=True)
        self._style()
        self._build_ui()
        self.bind("<Control-Return>", lambda _e: self._on_run())
        self.bind("<Escape>", lambda _e: self._on_stop())
        self._refresh_engine_labels()

    # ------------------------------------------------------------------ style
    def _style(self) -> None:
        c = COLORS
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Treeview", background=c["panel2"], fieldbackground=c["panel2"], foreground=c["text"],
            rowheight=26, borderwidth=0, font=("Segoe UI", 10),
        )
        style.configure("Treeview.Heading", background=c["panel"], foreground=c["muted"], font=("Segoe UI", 9, "bold"), borderwidth=0)
        style.map("Treeview", background=[("selected", c["accent"])])
        style.configure("Horizontal.TProgressbar", troughcolor=c["panel2"], background=c["accent2"], borderwidth=0)
        style.configure("TCheckbutton", background=c["panel"], foreground=c["muted"], font=("Segoe UI", 10))

    # ------------------------------------------------------------------ layout
    def _build_ui(self) -> None:
        c = COLORS

        header = tk.Frame(self, bg=c["bg"], padx=24, pady=14)
        header.pack(fill="x")
        title_box = tk.Frame(header, bg=c["bg"])
        title_box.pack(side="left")
        tk.Label(title_box, text="GHOSTHANDS", bg=c["bg"], fg=c["text"], font=("Segoe UI", 26, "bold")).pack(anchor="w")
        tk.Label(
            title_box, text="Tell your computer what to do  |  Observe > Plan > Execute > Verify > Recover",
            bg=c["bg"], fg=c["muted"], font=("Segoe UI", 10),
        ).pack(anchor="w")
        right_box = tk.Frame(header, bg=c["bg"])
        right_box.pack(side="right")
        self._btn(right_box, "Settings / API key", self._open_settings, c["panel2"], c["text"]).pack(side="right", padx=(10, 0))
        self.status_var = tk.StringVar(value="IDLE")
        self.status_badge = tk.Label(
            right_box, textvariable=self.status_var, bg=c["panel2"], fg=c["accent2"],
            font=("Segoe UI", 14, "bold"), padx=18, pady=8, width=11,
        )
        self.status_badge.pack(side="right")
        tk.Frame(self, bg=c["accent"], height=3).pack(fill="x")

        shell = tk.Frame(self, bg=c["bg"], padx=18, pady=12)
        shell.pack(fill="both", expand=True)
        shell.grid_columnconfigure(0, weight=3)
        shell.grid_columnconfigure(1, weight=2)
        shell.grid_rowconfigure(0, weight=1)
        left = tk.Frame(shell, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        right = tk.Frame(shell, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        right.grid(row=0, column=1, sticky="nsew")

        self._build_left(left)
        self._build_right(right)
        self._log("Ready. Type a command or press Speak.")
        self._log("Tip: Ctrl+Enter runs, Esc stops. Slam the mouse into a screen corner for an emergency stop.")

    def _build_left(self, left: tk.Frame) -> None:
        c = COLORS
        self._section(left, "Command Center", "Type or speak. Everything is validated before it runs.")
        box = tk.Frame(left, bg=c["panel"], padx=18)
        box.pack(fill="x")
        self.task_input = tk.Text(
            box, height=3, wrap="word", bg=c["panel2"], fg=c["text"], insertbackground=c["accent"],
            relief="flat", font=("Segoe UI", 12), padx=12, pady=10, highlightthickness=1,
            highlightbackground=c["border"], highlightcolor=c["accent"],
        )
        self.task_input.pack(fill="x")
        self.task_input.insert("1.0", EXAMPLES[0])

        controls = tk.Frame(left, bg=c["panel"], padx=18)
        controls.pack(fill="x", pady=(10, 0))
        self._btn(controls, "Run", self._on_run, c["accent"]).pack(side="left")
        self._btn(controls, "Speak", self._on_voice, c["accent2"], "#06231f").pack(side="left", padx=8)
        self._btn(controls, "Pause / Resume", self._on_pause, "#334155").pack(side="left")
        self._btn(controls, "Stop", self._on_stop, c["danger"]).pack(side="left", padx=8)
        ttk.Checkbutton(controls, text="Auto-run voice commands", variable=self.auto_run_voice).pack(side="left", padx=12)

        tk.Label(left, text="Try one of these:", bg=c["panel"], fg=c["muted"], font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(12, 4))
        chips = tk.Frame(left, bg=c["panel"], padx=18)
        chips.pack(fill="x")
        for i, example in enumerate(EXAMPLES):
            short = example if len(example) <= 34 else example[:31] + "..."
            b = tk.Button(
                chips, text=short, command=lambda e=example: self._use_example(e), bg=c["panel2"], fg=c["text"],
                activebackground=c["accent"], activeforeground="white", relief="flat", font=("Segoe UI", 9),
                padx=8, pady=4, cursor="hand2",
            )
            b.grid(row=i // 3, column=i % 3, sticky="ew", padx=3, pady=3)
        for col in range(3):
            chips.grid_columnconfigure(col, weight=1)

        self._section(left, "Plan & Progress", "Each step is checked, not assumed.", pad_top=14)
        plan_wrap = tk.Frame(left, bg=c["panel"], padx=18)
        plan_wrap.pack(fill="x")
        self.plan_tree = ttk.Treeview(plan_wrap, columns=("action", "detail", "status"), show="headings", height=6)
        self.plan_tree.heading("action", text="Action")
        self.plan_tree.heading("detail", text="Detail")
        self.plan_tree.heading("status", text="Status")
        self.plan_tree.column("action", width=110, anchor="w")
        self.plan_tree.column("detail", width=330, anchor="w")
        self.plan_tree.column("status", width=90, anchor="center")
        self.plan_tree.pack(fill="x")
        self.progress = ttk.Progressbar(plan_wrap, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(8, 0))

        self._section(left, "Activity Log", "What GhostHands is doing, live.", pad_top=14)
        log_wrap = tk.Frame(left, bg=c["panel"], padx=18)
        log_wrap.pack(fill="both", expand=True, pady=(0, 16))
        self.log = tk.Text(
            log_wrap, wrap="word", bg="#0d1628", fg="#d7e3f7", insertbackground=c["text"], relief="flat",
            font=("Consolas", 10), padx=12, pady=10, height=8,
        )
        self.log.pack(fill="both", expand=True)
        for tag, color in (
            ("success", c["success"]), ("muted", c["muted"]), ("error", c["danger"]),
            ("warn", c["warn"]), ("info", c["accent2"]),
        ):
            self.log.tag_configure(tag, foreground=color)

    def _build_right(self, right: tk.Frame) -> None:
        c = COLORS
        self._section(right, "System", "Planner, voice and safety at a glance.")
        info = tk.Frame(right, bg=c["panel2"], padx=14, pady=10)
        info.pack(fill="x", padx=18)
        self.planner_label = self._info_row(info, "Planner")
        self.voice_label = self._info_row(info, "Voice")
        self._info_row(info, "Safety", "Allow-listed apps, validated actions")
        self._info_row(info, "Skills", "Notepad, web, calc, files, volume...")

        self._section(right, "Command History", "Double-click to reuse a command.", pad_top=14)
        hist_wrap = tk.Frame(right, bg=c["panel"], padx=18)
        hist_wrap.pack(fill="x")
        self.history_list = tk.Listbox(
            hist_wrap, height=6, bg=c["panel2"], fg=c["text"], selectbackground=c["accent"], relief="flat",
            font=("Segoe UI", 10), highlightthickness=0, activestyle="none",
        )
        self.history_list.pack(fill="x")
        self.history_list.bind("<Double-Button-1>", self._reuse_history)

        self._section(right, "Live Preview", "Latest screenshot.", pad_top=14)
        prev = tk.Frame(right, bg=c["panel"], padx=18)
        prev.pack(fill="x", pady=(0, 10))
        self.preview_canvas = tk.Canvas(
            prev, width=320, height=180, bg=c["panel2"], highlightbackground=c["border"], highlightthickness=1
        )
        self.preview_canvas.pack()
        self.preview_label = tk.Label(prev, text="No screenshot yet", bg=c["panel"], fg=c["muted"], font=("Segoe UI", 9))
        self.preview_label.pack(pady=(6, 0))
        self._btn(prev, "Capture Screen", self._on_capture_screen, c["panel2"], c["text"]).pack(pady=(8, 0))

        self._section(right, "Safety", "You stay in control.", pad_top=6)
        safety = tk.Frame(right, bg=c["panel"], padx=18)
        safety.pack(fill="x", pady=(0, 12))
        for item in (
            "Stop button, Esc key, mouse-corner fail-safe",
            "AI plans are shown for approval first",
            "Only allow-listed apps can be launched",
            "Files only inside the runs/ folder",
        ):
            tk.Label(safety, text=f"- {item}", bg=c["panel"], fg=c["text"], font=("Segoe UI", 10), anchor="w").pack(anchor="w", pady=2)

    # ---------------------------------------------------------------- widgets
    def _section(self, parent: tk.Frame, title: str, subtitle: str, pad_top: int = 0) -> None:
        c = COLORS
        wrap = tk.Frame(parent, bg=c["panel"], padx=18, pady=4)
        wrap.pack(fill="x", pady=(pad_top, 0))
        tk.Label(wrap, text=title, bg=c["panel"], fg=c["text"], font=("Segoe UI", 13, "bold")).pack(anchor="w")
        tk.Label(wrap, text=subtitle, bg=c["panel"], fg=c["muted"], font=("Segoe UI", 9)).pack(anchor="w")

    def _info_row(self, parent: tk.Frame, label: str, value: str = "") -> tk.Label:
        c = COLORS
        row = tk.Frame(parent, bg=c["panel2"])
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label, bg=c["panel2"], fg=c["muted"], font=("Segoe UI", 10), width=9, anchor="w").pack(side="left")
        value_label = tk.Label(row, text=value, bg=c["panel2"], fg=c["text"], font=("Segoe UI", 10, "bold"), anchor="w", justify="left")
        value_label.pack(side="left")
        return value_label

    def _btn(self, parent: tk.Frame, text: str, command, bg: str, fg: str = "white") -> tk.Button:
        return tk.Button(
            parent, text=text, command=command, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
            relief="flat", font=("Segoe UI", 10, "bold"), padx=14, pady=8, cursor="hand2",
        )

    def _refresh_engine_labels(self) -> None:
        has_key = bool(os.getenv("LLM_API_KEY")) and os.getenv("LLM_PROVIDER", "mock").lower() != "mock"
        model = os.getenv("LLM_MODEL", "")
        self.planner_label.config(text=f"AI ({model}) + offline skills" if has_key else "Offline skills (add API key for more)")
        engine = pick_engine()
        self.voice_label.config(text="Whisper (accurate)" if engine == "whisper" else "Windows dictation (free)")

    # ------------------------------------------------------------------- state
    def _log(self, message: str, level: str = "muted") -> None:
        self.log.insert("end", f"{message}\n", level)
        self.log.see("end")

    def _set_status(self, value: str) -> None:
        self.status_var.set(value)
        self.status_badge.configure(fg=COLORS[STATUS_COLORS.get(value, "accent2")])

    def _say(self, text: str) -> None:
        if CONFIG.voice.speak_responses and text:
            threading.Thread(target=speak, args=(text,), daemon=True).start()

    def _use_example(self, text: str) -> None:
        self.task_input.delete("1.0", "end")
        self.task_input.insert("1.0", text)

    def _remember(self, task: str) -> None:
        if task in self._history:
            self._history.remove(task)
        self._history.insert(0, task)
        del self._history[30:]
        self.history_list.delete(0, "end")
        for item in self._history:
            self.history_list.insert("end", item)

    def _reuse_history(self, _event=None) -> None:
        sel = self.history_list.curselection()
        if sel:
            self._use_example(self._history[sel[0]])

    # ------------------------------------------------------------- plan view
    def _show_plan(self, plan, source: str) -> None:
        self.plan_tree.delete(*self.plan_tree.get_children())
        self._rows = []
        for i, action in enumerate(plan.actions):
            detail = (
                action.target.get("name") or action.target.get("title") or action.target.get("url")
                or action.params.get("text") or "+".join(map(str, action.params.get("keys", [])))
                or action.params.get("path")
                or (f"{action.params.get('seconds')}s" if "seconds" in action.params else "")
            )
            iid = self.plan_tree.insert("", "end", values=(action.type, str(detail)[:60], "queued" if i else "running"))
            self._rows.append(iid)
        self.progress.configure(value=0)
        self._log(f"Plan ({'AI' if source == 'llm' else 'offline'}): {plan.goal}", "info")

    def _on_progress(self, index: int, total: int, status: str) -> None:
        if index >= len(self._rows):
            return
        label = {"ok": "done", "retry": "retrying", "failed": "FAILED"}.get(status, status)
        action_type, detail, _ = self.plan_tree.item(self._rows[index], "values")
        self.plan_tree.item(self._rows[index], values=(action_type, detail, label))
        if status == "ok":
            self.progress.configure(value=100.0 * (index + 1) / max(total, 1))
            if index + 1 < len(self._rows):
                nxt_type, nxt_detail, _ = self.plan_tree.item(self._rows[index + 1], "values")
                self.plan_tree.item(self._rows[index + 1], values=(nxt_type, nxt_detail, "running"))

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
        task = self.task_input.get("1.0", "end").strip()
        if not task:
            return
        self._running = True
        self._remember(task)
        self._set_status("RUNNING")
        self._log(f"> {task}", "info")
        self.plan_tree.delete(*self.plan_tree.get_children())
        self.progress.configure(value=0)

        def worker() -> None:
            try:
                from agent.orchestrator import GhostHandsOrchestrator

                self._orchestrator = GhostHandsOrchestrator()
                result = self._orchestrator.run_instruction(
                    task,
                    on_step=lambda msg: self.after(0, lambda m=msg: self._log(m)),
                    confirm=self._confirm_from_worker,
                    on_plan=lambda plan, src: self.after(0, lambda p=plan, s=src: self._show_plan(p, s)),
                    on_progress=lambda i, n, _a, st: self.after(0, lambda: self._on_progress(i, n, st)),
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
            self._log(f"Done: {result.message}", "success")
            if result.output_path:
                self._log(f"File: {result.output_path}", "muted")
            self._say(result.reply or "Done.")
        else:
            self._set_status("STOPPED" if result.message.startswith("Stopped") else "FAILED")
            self._log(f"Failed: {result.message}", "error")
            self._say("That did not work. Check the log.")
        if self._orchestrator:
            for e in self._orchestrator.history.entries()[-12:]:
                self._log(f"  [{e.action_type}] {e.status}: {e.message}", "muted")

    def _handle_run_error(self, message: str) -> None:
        self._running = False
        self._set_status("FAILED")
        self._log(f"Error: {message}", "error")

    def _on_pause(self) -> None:
        if not self._orchestrator or not self._running:
            self._log("No running task to pause.", "warn")
            return
        if self.status_var.get() == "PAUSED":
            self._orchestrator.resume()
            self._set_status("RUNNING")
            self._log("Resumed.")
        else:
            self._orchestrator.pause()
            self._set_status("PAUSED")
            self._log("Paused.", "warn")

    def _on_stop(self) -> None:
        if not self._running or not self._orchestrator:
            self._set_status("IDLE")
            return
        self._orchestrator.request_stop()
        self._set_status("STOPPING")
        self._log("Stop requested.", "warn")

    # ------------------------------------------------------------------ voice
    def _on_voice(self) -> None:
        if self._listening or self._running:
            return
        if not CONFIG.voice.enabled:
            messagebox.showinfo("Voice disabled", "Set GHOSTHANDS_VOICE_ENABLED=true in .env.")
            return
        self._listening = True
        self._set_status("LISTENING")
        self._log("Listening... speak your command now.", "info")

        def worker() -> None:
            result = listen_once(timeout_seconds=10)
            self.after(0, lambda: self._handle_voice_result(result))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_voice_result(self, result) -> None:
        self._listening = False
        self._set_status("IDLE")
        if result.ok and result.text:
            self._use_example(result.text)
            self._log(f'Heard ({result.engine}): "{result.text}"', "success")
            if self.auto_run_voice.get():
                self.after(200, self._on_run)
        else:
            self._log(f"Voice: {result.message}", "warn")
            if result.engine == "windows" or not result.engine:
                self._log("Tip: for much better recognition add an API key in Settings (Whisper).", "muted")

    # ----------------------------------------------------------------- screen
    def _on_capture_screen(self) -> None:
        def worker() -> None:
            try:
                path = capture_screenshot("preview.png")
                self.after(0, lambda: self._show_preview(path))
            except Exception:  # noqa: BLE001
                self.after(0, lambda: self._log("Screenshot failed.", "error"))

        threading.Thread(target=worker, daemon=True).start()

    def _show_preview(self, path) -> None:
        try:
            from PIL import Image, ImageTk  # type: ignore

            img = Image.open(path)
            img.thumbnail((320, 180))
            photo = ImageTk.PhotoImage(img)
            self.preview_canvas.create_image(160, 90, image=photo)
            self.preview_canvas.image = photo
            self.preview_label.config(text=f"Preview: {path.name}", fg=COLORS["success"])
        except Exception:  # noqa: BLE001
            self.preview_label.config(text=f"Saved: {path}", fg=COLORS["muted"])
        self._log(f"Screenshot saved: {path}", "success")

    # --------------------------------------------------------------- settings
    def _open_settings(self) -> None:
        c = COLORS
        env = settings_store.read_env()
        win = tk.Toplevel(self)
        win.title("Settings / API key")
        win.configure(bg=c["panel"])
        win.geometry("620x560")
        win.transient(self)

        def field(label: str, value: str, show: str = "") -> tk.Entry:
            tk.Label(win, text=label, bg=c["panel"], fg=c["muted"], font=("Segoe UI", 10)).pack(anchor="w", padx=22, pady=(12, 2))
            entry = tk.Entry(win, bg=c["panel2"], fg=c["text"], insertbackground=c["text"], relief="flat", font=("Segoe UI", 11), show=show)
            entry.insert(0, value)
            entry.pack(fill="x", padx=22, ipady=6)
            return entry

        tk.Label(win, text="Connect an AI provider", bg=c["panel"], fg=c["text"], font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=22, pady=(18, 0))
        tk.Label(
            win,
            text="Optional. Needed for free-form commands and accurate voice (Whisper).\n"
            "Your key is saved only in the local .env file on this PC.",
            bg=c["panel"], fg=c["muted"], font=("Segoe UI", 9), justify="left",
        ).pack(anchor="w", padx=22)

        preset_var = tk.StringVar(value="Choose a preset...")
        preset = ttk.Combobox(win, textvariable=preset_var, values=list(settings_store.PRESETS), state="readonly")
        preset.pack(fill="x", padx=22, pady=(12, 0))

        key_entry = field("API key", env.get("LLM_API_KEY", ""), show="*")
        model_entry = field("Chat model", env.get("LLM_MODEL", "gpt-4o-mini"))
        base_entry = field("Base URL (blank = OpenAI)", env.get("LLM_BASE_URL", ""))
        stt_entry = field("Speech model (voice)", env.get("GHOSTHANDS_STT_MODEL", "whisper-1"))
        status = tk.Label(win, text="", bg=c["panel"], fg=c["muted"], font=("Segoe UI", 10), wraplength=560, justify="left")

        def apply_preset(_e=None) -> None:
            values = settings_store.PRESETS.get(preset_var.get(), {})
            for entry, k in ((model_entry, "LLM_MODEL"), (base_entry, "LLM_BASE_URL"), (stt_entry, "GHOSTHANDS_STT_MODEL")):
                if k in values:
                    entry.delete(0, "end")
                    entry.insert(0, values[k])
            status.config(text="Preset applied. Paste your key and press Save.", fg=c["muted"])

        preset.bind("<<ComboboxSelected>>", apply_preset)

        def collect() -> dict[str, str]:
            key = key_entry.get().strip()
            provider = "openai" if key and preset_var.get() != "Offline only" else "mock"
            return {
                "LLM_PROVIDER": provider,
                "LLM_API_KEY": key,
                "LLM_MODEL": model_entry.get().strip() or "gpt-4o-mini",
                "LLM_BASE_URL": base_entry.get().strip(),
                "GHOSTHANDS_STT_MODEL": stt_entry.get().strip() or "whisper-1",
                "GHOSTHANDS_STT_ENGINE": "auto",
            }

        def save() -> None:
            try:
                settings_store.save_env(collect())
            except OSError as exc:
                status.config(text=f"Could not save .env: {exc}", fg=c["danger"])
                return
            self._refresh_engine_labels()
            self._log("Settings saved. Key: " + settings_store.mask_key(os.getenv("LLM_API_KEY", "")), "success")
            win.destroy()

        def test() -> None:
            values = collect()
            status.config(text="Testing...", fg=c["muted"])

            def worker() -> None:
                ok, msg = settings_store.check_connection(values["LLM_BASE_URL"], values["LLM_API_KEY"])
                self.after(0, lambda: status.config(text=msg, fg=c["success"] if ok else c["danger"]))

            threading.Thread(target=worker, daemon=True).start()

        buttons = tk.Frame(win, bg=c["panel"])
        buttons.pack(fill="x", padx=22, pady=16)
        self._btn(buttons, "Test key", test, "#334155").pack(side="left")
        self._btn(buttons, "Save", save, c["accent"]).pack(side="left", padx=8)
        self._btn(buttons, "Cancel", win.destroy, c["panel2"], c["text"]).pack(side="left")
        status.pack(anchor="w", padx=22)


def run_app() -> None:
    app = GhostHandsApp()
    app.mainloop()
