"""Builds the modern customtkinter UI against stubs (no display, no install needed)."""

import sys
import time
import types
from unittest.mock import MagicMock

KEYS = ("tkinter", "tkinter.messagebox", "customtkinter", "interface.app")


def _install_stubs():
    saved = {k: sys.modules.get(k) for k in KEYS}

    class CTk:
        def __init__(self, *a, **k):
            self._m = MagicMock()

        def __getattr__(self, name):
            return getattr(self.__dict__["_m"], name)

        def after(self, ms, fn=None, *a):
            if fn:
                fn()

    ctk = types.ModuleType("customtkinter")
    ctk.CTk = CTk
    for name in (
        "CTkFrame", "CTkLabel", "CTkButton", "CTkTextbox", "CTkScrollableFrame", "CTkProgressBar",
        "CTkSwitch", "CTkEntry", "CTkOptionMenu", "CTkToplevel", "CTkImage", "CTkFont",
        "BooleanVar", "StringVar", "set_appearance_mode", "set_default_color_theme",
    ):
        setattr(ctk, name, MagicMock(name=name))
    tk = types.ModuleType("tkinter")
    mb = types.ModuleType("tkinter.messagebox")
    mb.askyesno = lambda *a, **k: True
    mb.showinfo = lambda *a, **k: None
    tk.messagebox = mb
    sys.modules.update({"tkinter": tk, "tkinter.messagebox": mb, "customtkinter": ctk})
    sys.modules.pop("interface.app", None)
    return saved


def _restore(saved):
    for key, value in saved.items():
        if value is None:
            sys.modules.pop(key, None)
        else:
            sys.modules[key] = value


def test_modern_ui_builds_runs_and_opens_settings(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    saved = _install_stubs()
    try:
        import interface.app as app
        from agent.action_schema import Action, ActionPlan
        from interface.voice_input import VoiceResult

        ui = app.GhostHandsApp()
        ui.input.get.return_value = "what time is it"
        ui._on_run()
        deadline = time.time() + 5
        while ui._running and time.time() < deadline:
            time.sleep(0.05)
        assert ui._running is False

        plan = ActionPlan(goal="demo", actions=[Action(id="a0", type="wait"), Action(id="a1", type="capture")])
        ui._show_plan(plan, "skill")
        assert len(ui._step_labels) == 2
        ui._on_progress(0, 2, "ok")
        ui._on_progress(1, 2, "failed")
        ui._handle_voice_result(VoiceResult("open notepad"))
        ui._handle_voice_result(VoiceResult("", ok=False, message="nothing", engine="windows"))
        ui._on_pause()
        ui._on_stop()
        ui._new_chat()
        ui._open_settings()
    finally:
        _restore(saved)
