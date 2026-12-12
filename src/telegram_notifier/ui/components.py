"""Reusable building blocks for the CustomTkinter UI."""
from __future__ import annotations

import re
import threading
import tkinter as tk
from typing import Any, Callable

import customtkinter as ctk

from . import theme


# Glyphs that only exist in colour-emoji fonts can crash Tk on Linux: never hand them to a widget.
_UNSAFE = re.compile(
    "[\U00010000-\U0010FFFF\uFE0F\u231A\u231B\u23E9-\u23FA\u2614\u2615\u26A1\u26AA\u26AB\u26D4"
    "\u2705\u270A\u270B\u2728\u274C\u274E\u2753-\u2755\u2757\u2795-\u2797\u2B1B\u2B1C\u2B50\u2B55]")


def safe(text: object) -> str:
    """Sanitise dynamic text (LLM answers, file names, user input) before showing it."""
    return _UNSAFE.sub("", str(text))


def format_seconds(seconds: float) -> str:
    total = int(seconds + 0.999) if seconds > 0 else 0
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def run_async(widget: tk.Misc, work: Callable[[], Any], done: Callable[[Any, Exception | None], None]) -> None:
    """Run ``work`` in a thread; call ``done(result, error)`` on the UI thread (polling, Tk-safe)."""
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["result"] = work()
        except Exception as exc:  # noqa: BLE001 - forwarded to the callback
            box["error"] = exc
        box["finished"] = True

    def poll() -> None:
        if not box.get("finished"):
            try:
                widget.after(80, poll)
            except tk.TclError:
                pass
            return
        try:
            if widget.winfo_exists():
                done(box.get("result"), box.get("error"))
        except tk.TclError:
            pass

    threading.Thread(target=target, daemon=True).start()
    widget.after(80, poll)


class Tooltip:
    def __init__(self, widget: tk.Misc, text: str) -> None:
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _show(self, _e: object) -> None:
        if self.tip or not self.text:
            return
        x, y = self.widget.winfo_rootx() + 12, self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tk.Label(tw, text=self.text, background="#111827", foreground="#f9fafb", padx=8, pady=4,
                 wraplength=320, justify="left").pack()

    def _hide(self, _e: object = None) -> None:
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Card(ctk.CTkFrame):
    def __init__(self, master: tk.Misc, **kw: Any) -> None:
        kw.setdefault("fg_color", theme.CARD)
        kw.setdefault("corner_radius", 12)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", theme.BORDER)
        super().__init__(master, **kw)


def heading(master: tk.Misc, text: str, size: int = 22) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=text, font=theme.font(size, "bold"), anchor="w")


def muted(master: tk.Misc, text: str, wrap: int = 560, **kw: Any) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=text, text_color=theme.MUTED, anchor="w", justify="left",
                        wraplength=wrap, **kw)


def badge(master: tk.Misc, text: str, colors: tuple) -> ctk.CTkLabel:
    bg, fg = colors
    return ctk.CTkLabel(master, text=f" {text} ", fg_color=bg, text_color=fg, corner_radius=8,
                        font=theme.font(11, "bold"), height=22)


def primary_button(master: tk.Misc, text: str, command: Callable[[], None], **kw: Any) -> ctk.CTkButton:
    return ctk.CTkButton(master, text=text, command=command, fg_color=theme.ACCENT,
                         hover_color=theme.ACCENT_HOVER, height=36, **kw)


def secondary_button(master: tk.Misc, text: str, command: Callable[[], None], **kw: Any) -> ctk.CTkButton:
    return ctk.CTkButton(master, text=text, command=command, fg_color="transparent", border_width=1,
                         border_color=theme.BORDER, text_color=("#111827", "#f9fafb"),
                         hover_color=theme.SURFACE, height=36, **kw)


def labeled_entry(master: tk.Misc, label: str, value: str = "", hint: str = "", show: str = "",
                  width: int = 420) -> ctk.CTkEntry:
    ctk.CTkLabel(master, text=label, font=theme.font(13, "bold"), anchor="w").pack(anchor="w", pady=(10, 0))
    entry = ctk.CTkEntry(master, width=width, show=show)
    entry.insert(0, value)
    entry.pack(anchor="w", pady=(4, 0))
    if hint:
        muted(master, hint, 520, font=theme.font(12)).pack(anchor="w", pady=(2, 0))
    return entry


def status_line(master: tk.Misc) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text="", anchor="w", justify="left", wraplength=520)


def set_status(label: ctk.CTkLabel, text: str, kind: str = "muted") -> None:
    color = {"ok": theme.SUCCESS, "error": theme.DANGER, "warn": theme.WARNING}.get(kind, theme.MUTED)
    label.configure(text=safe(text), text_color=color)


def make_modal(win: ctk.CTkToplevel, master: tk.Misc, w: int, h: int) -> None:
    win.transient(master)
    win.geometry(f"{w}x{h}")
    win.after(150, lambda: (win.winfo_exists() and (win.grab_set(), win.focus_force())))
    win.bind("<Escape>", lambda _e: win.destroy())
