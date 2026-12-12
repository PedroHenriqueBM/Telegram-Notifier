"""First-run guided setup: Ollama → Telegram → first item."""
from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ..domain.models import Settings
from ..i18n import Translator
from .carousel import TutorialCarousel
from .components import Card, muted, primary_button, secondary_button
from .panels import OllamaPanel, TelegramPanel
from .wizard import Step, Wizard


class LanguageStep(Step):
    title_key, subtitle_key = "setup.language", "setup.language_sub"

    def __init__(self, tr: Translator, on_language: Callable[[str], None]) -> None:
        self.tr, self.on_language = tr, on_language

    def build(self, p) -> None:
        for code, name, hint in (("pt", "Português", "Usar a interface em português"),
                                 ("en", "English", "Use the interface in English")):
            active = self.tr.language == code
            card = Card(p, border_color=("#2563eb", "#3b82f6") if active else ("#e5e7eb", "#374151"),
                        border_width=2 if active else 1)
            card.pack(fill="x", pady=8)
            btn = (primary_button if active else secondary_button)(
                card, name, lambda c=code: self.on_language(c) if c != self.tr.language else None, width=220)
            btn.pack(side="left", padx=16, pady=16)
            muted(card, hint, 300).pack(side="left", padx=8)


class WelcomeStep(Step):
    title_key, subtitle_key = "setup.welcome", "setup.welcome_sub"
    def __init__(self, tr: Translator) -> None: self.tr = tr
    def build(self, p) -> None:
        for n in (1, 2, 3):
            card = Card(p); card.pack(fill="x", pady=6)
            ctk.CTkLabel(card, text=self.tr.t(f"setup.s{n}_title"), font=ctk.CTkFont(size=15, weight="bold")
                         ).pack(anchor="w", padx=16, pady=(12, 0))
            muted(card, self.tr.t(f"setup.s{n}_desc"), 540).pack(anchor="w", padx=16, pady=(0, 12))


class OllamaStep(Step):
    title_key, subtitle_key = "setup.ollama", "setup.ollama_sub"
    def __init__(self, tr: Translator, settings: Settings) -> None:
        self.tr, self.settings, self.panel = tr, settings, None
    def build(self, p) -> None:
        self.panel = OllamaPanel(p, self.tr, self.settings); self.panel.pack(fill="x")
    def validate(self):
        if not self.panel.validated:
            return self.tr.t("setup.need_model")
        self.panel.apply(self.settings)


class TelegramStep(Step):
    title_key, subtitle_key = "setup.telegram", "setup.telegram_sub"
    def __init__(self, tr: Translator, settings: Settings) -> None:
        self.tr, self.settings, self.panel = tr, settings, None
    def build(self, p) -> None:
        TutorialCarousel(p, self.tr).pack(fill="x", pady=(0, 10))
        self.panel = TelegramPanel(p, self.tr, self.settings); self.panel.pack(fill="x")
    def validate(self):
        if not self.panel.validated:
            return self.tr.t("setup.need_bot")
        self.panel.apply(self.settings)


class DoneStep(Step):
    title_key, subtitle_key = "setup.done", ""
    def __init__(self, tr: Translator) -> None: self.tr = tr
    def build(self, p) -> None:
        muted(p, self.tr.t("setup.done_text"), 540, font=ctk.CTkFont(size=14)).pack(anchor="w", pady=10)


def open_setup_wizard(master, tr: Translator, settings: Settings,
                      on_finish: Callable[[], None], on_language: Callable[[str], None],
                      start: int = 0) -> Wizard:
    steps = [LanguageStep(tr, on_language), WelcomeStep(tr), OllamaStep(tr, settings), TelegramStep(tr, settings), DoneStep(tr)]
    return Wizard(master, tr, tr.t("setup.title"), steps, on_finish, finish_key="setup.create_item",
                  size=(700, 760), start=start)
