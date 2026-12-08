"""Builds the classic UI against a stub Tk (no display needed) to catch wiring bugs."""

import sys
import types
from unittest.mock import MagicMock


def _install_stub_tk():
    saved = {k: sys.modules.get(k) for k in ("tkinter", "tkinter.ttk", "tkinter.messagebox", "interface.app_classic")}

    class Tk:
        def __init__(self, *a, **k):
            self._m = MagicMock()

        def __getattr__(self, name):
            return getattr(self.__dict__["_m"], name)

        def after(self, ms, fn=None, *a):
            if fn:
                fn()

    tk = types.ModuleType("tkinter")
    tk.Tk = Tk
    tk.TclError = Exception
    for name in ("Frame", "Label", "Text", "Button", "Canvas", "Entry", "Listbox", "Toplevel", "StringVar", "BooleanVar"):
        setattr(tk, name, MagicMock(name=name))
    ttk = types.ModuleType("tkinter.ttk")
    for name in ("Style", "Treeview", "Progressbar", "Checkbutton", "Combobox"):
        setattr(ttk, name, MagicMock(name=name))
    mb = types.ModuleType("tkinter.messagebox")
    mb.askyesno = lambda *a, **k: True
    mb.showinfo = lambda *a, **k: None
    tk.ttk, tk.messagebox = ttk, mb
    sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": mb})
    sys.modules.pop("interface.app_classic", None)
    return saved


def _restore(saved):
    for key, value in saved.items():
        if value is None:
            sys.modules.pop(key, None)
        else:
            sys.modules[key] = value


def test_ui_builds_and_handles_a_run():
    saved = _install_stub_tk()
    try:
        import interface.app_classic as app

        ui = app.GhostHandsApp()
        ui.task_input.get.return_value = "what time is it"
        ui.status_var = MagicMock()
        ui.status_var.get.return_value = "IDLE"
        ui.history_list = MagicMock()
        ui._on_run()
        import time

        deadline = time.time() + 5
        while ui._running and time.time() < deadline:
            time.sleep(0.05)
        assert ui._running is False
        ui._on_stop()
        ui._on_pause()
        ui._open_settings()
    finally:
        _restore(saved)
