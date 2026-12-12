"""Image carousel used for the Telegram tutorial."""
from __future__ import annotations

import customtkinter as ctk
from PIL import Image

from ..i18n import Translator
from ..resources import resource_path
from . import theme
from .components import Card, muted, secondary_button

IMG_SIZE = (560, 293)


class TutorialCarousel(ctk.CTkFrame):
    def __init__(self, master, tr: Translator, prefix: str = "tut", count: int = 5) -> None:
        super().__init__(master, fg_color="transparent")
        self.tr, self.prefix, self.count, self.i = tr, prefix, count, 0
        self.images = []
        for n in range(1, count + 1):
            path = resource_path(f"tutorial/slide{n}.png")
            img = Image.open(path)
            self.images.append(ctk.CTkImage(light_image=img, dark_image=img, size=IMG_SIZE))
        card = Card(self); card.pack(fill="x")
        ctk.CTkLabel(card, text=tr.t("tut.title"), font=theme.font(15, "bold"), anchor="w"
                     ).pack(anchor="w", padx=16, pady=(12, 2))
        self.picture = ctk.CTkLabel(card, text="", image=self.images[0])
        self.picture.pack(padx=16, pady=6)
        self.caption = ctk.CTkLabel(card, text="", font=theme.font(15, "bold"), anchor="w")
        self.caption.pack(anchor="w", padx=16)
        self.text = muted(card, "", 540); self.text.pack(anchor="w", padx=16, pady=(2, 6))
        nav = ctk.CTkFrame(card, fg_color="transparent"); nav.pack(fill="x", padx=16, pady=(0, 12))
        self.prev = secondary_button(nav, "◀  " + tr.t("wiz.back"), lambda: self.go(-1), width=110)
        self.prev.pack(side="left")
        self.dots = ctk.CTkLabel(nav, text="", font=theme.font(18))
        self.dots.pack(side="left", expand=True)
        self.next = secondary_button(nav, tr.t("wiz.next") + "  ▶", lambda: self.go(1), width=110)
        self.next.pack(side="right")
        self.render()

    def go(self, delta: int) -> None:
        self.i = max(0, min(self.count - 1, self.i + delta))
        self.render()

    def render(self) -> None:
        n = self.i + 1
        self.picture.configure(image=self.images[self.i])
        self.caption.configure(text=f"{n}. " + self.tr.t(f"{self.prefix}.{n}.title"))
        self.text.configure(text=self.tr.t(f"{self.prefix}.{n}.text"))
        self.dots.configure(text="  ".join("●" if k == self.i else "○" for k in range(self.count)))
        self.prev.configure(state="normal" if self.i else "disabled")
        self.next.configure(state="normal" if self.i < self.count - 1 else "disabled")
