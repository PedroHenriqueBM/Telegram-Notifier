"""Generic step-by-step wizard window."""
from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ..i18n import Translator
from . import theme
from .components import heading, make_modal, muted, primary_button, secondary_button


class Step:
    """One wizard page. Subclasses override build/validate/skip."""
    title_key = ""
    subtitle_key = ""

    def build(self, parent: ctk.CTkFrame) -> None: ...
    def validate(self) -> str | None:
        return None
    def skip(self) -> bool:
        return False
    def on_enter(self) -> None: ...


class Wizard(ctk.CTkToplevel):
    def __init__(self, master, tr: Translator, title: str, steps: list[Step],
                 on_finish: Callable[[], None], finish_key: str = "wiz.finish",
                 size: tuple[int, int] = (680, 640), start: int = 0) -> None:
        super().__init__(master)
        self.tr, self.steps, self.on_finish = tr, steps, on_finish
        self.index = -1
        self.title(title)
        make_modal(self, master, *size)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=28, pady=(22, 0))
        self.counter = muted(top, "", 400)
        self.counter.pack(anchor="w")
        self.bar = ctk.CTkProgressBar(top, height=8)
        self.bar.pack(fill="x", pady=(6, 10))
        self.title_lbl = heading(top, "", 22); self.title_lbl.pack(anchor="w")
        self.sub_lbl = muted(top, "", size[0] - 80); self.sub_lbl.pack(anchor="w", pady=(2, 0))

        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=20, pady=10)
        self.body.grid_columnconfigure(0, weight=1)       # all steps share one grid cell (stacked)

        self.error = ctk.CTkLabel(self, text="", text_color=theme.DANGER, wraplength=size[0] - 60,
                                  justify="left", anchor="w")
        self.error.pack(fill="x", padx=28)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=28, pady=(6, 20))
        self.next_btn = primary_button(foot, "", self.next, width=140)
        self.next_btn.pack(side="right")
        self.back_btn = secondary_button(foot, tr.t("wiz.back"), self.back, width=110)
        self.back_btn.pack(side="right", padx=8)
        secondary_button(foot, tr.t("dlg.cancel"), self.destroy, width=110).pack(side="left")
        self.finish_key = finish_key
        self._frames: dict[int, ctk.CTkFrame] = {}
        if start:
            self._show(start)
        else:
            self.next()

    # ---- navigation -----------------------------------------------------------------
    def _visible(self) -> list[int]:
        return [i for i, s in enumerate(self.steps) if not s.skip()]

    def _show(self, idx: int) -> None:
        if idx not in self._frames:
            frame = ctk.CTkFrame(self.body, fg_color="transparent")
            frame.grid(row=0, column=0, sticky="nsew", padx=8)
            try:
                self.steps[idx].build(frame)
            except Exception as exc:  # noqa: BLE001 - never leave a blank page: show what failed
                import traceback
                traceback.print_exc()
                ctk.CTkLabel(frame, text=f"{type(exc).__name__}: {exc}", text_color=theme.DANGER,
                             wraplength=560, justify="left").pack(anchor="w", pady=20)
            self._frames[idx] = frame
        for i, f in self._frames.items():
            if i != idx:
                f.grid_remove()
        self._frames[idx].grid()
        self._frames[idx].tkraise()
        self.update_idletasks()
        try:
            self.body._parent_canvas.yview_moveto(0)
        except Exception:  # noqa: BLE001 - private CTk attribute; cosmetic only
            pass
        self.index = idx
        self.steps[idx].on_enter()
        vis = self._visible()
        pos = vis.index(idx) + 1 if idx in vis else 1
        self.counter.configure(text=self.tr.t("wiz.step", n=pos, total=len(vis)))
        self.bar.set(pos / len(vis))
        self.title_lbl.configure(text=self.tr.t(self.steps[idx].title_key))
        self.sub_lbl.configure(text=self.tr.t(self.steps[idx].subtitle_key) if self.steps[idx].subtitle_key else "")
        self.back_btn.configure(state="normal" if pos > 1 else "disabled")
        self.next_btn.configure(text=self.tr.t(self.finish_key if idx == vis[-1] else "wiz.next"))
        self.error.configure(text="")

    def next(self) -> None:
        self.error.configure(text="")
        if self.index >= 0:
            problem = self.steps[self.index].validate()
            if problem:
                self.error.configure(text=problem)
                return
        vis = self._visible()
        later = [i for i in vis if i > self.index]
        if not later:
            self.on_finish()
            self.destroy()
            return
        self._show(later[0])

    def back(self) -> None:
        earlier = [i for i in self._visible() if i < self.index]
        if earlier:
            self._show(earlier[-1])
