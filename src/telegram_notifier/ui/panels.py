"""Form panels shared by the setup wizard and the Settings page."""
from __future__ import annotations

import time

import customtkinter as ctk

from ..domain.errors import NotifierError, OllamaError, TelegramError
from ..domain.models import Settings
from ..i18n import Translator
from ..infrastructure.ollama_client import OllamaClient
from ..infrastructure.telegram_client import TelegramClient
from . import theme
from .components import (labeled_entry, muted, run_async, secondary_button, set_status,
                         status_line, primary_button)

CONTEXT_CHOICES = ["2048", "4096", "8192", "16384", "32768"]
_SEP = "  ·  "


def describe_error(tr: Translator, exc: Exception) -> str:
    """Friendly explanation + the technical detail."""
    if isinstance(exc, OllamaError) and exc.code != "http":
        return f"{tr.t('llm.err.' + exc.code)}\n({exc})"
    if isinstance(exc, TelegramError):
        return f"{tr.t('tg.err.' + exc.code)}\n({exc})"
    return tr.t("set.fail", error=exc)


class OllamaPanel(ctk.CTkFrame):
    """Server URL + model picker + *real* model validation (loads it and asks one question)."""

    def __init__(self, master, tr: Translator, settings: Settings) -> None:
        super().__init__(master, fg_color="transparent")
        self.tr, self.settings = tr, settings
        self._validated_for: tuple | None = (
            self._stamp_of(settings.ollama_url, settings.ollama_model, str(settings.context_tokens))
            if settings.validated_model and settings.validated_model == settings.ollama_model else None)
        self.url = labeled_entry(self, tr.t("set.ollama_url"), settings.ollama_url)
        ctk.CTkLabel(self, text=tr.t("set.model"), font=theme.font(13, "bold")).pack(anchor="w", pady=(10, 0))
        row = ctk.CTkFrame(self, fg_color="transparent"); row.pack(anchor="w", pady=(4, 0))
        self.model = ctk.CTkComboBox(row, values=[settings.ollama_model], width=320)
        self.model.set(settings.ollama_model)
        self.model.pack(side="left")
        secondary_button(row, tr.t("set.refresh_models"), self.refresh_models, width=140).pack(side="left", padx=8)
        muted(self, tr.t("set.model_hint"), font=theme.font(12)).pack(anchor="w")
        ctk.CTkLabel(self, text=tr.t("set.context"), font=theme.font(13, "bold")).pack(anchor="w", pady=(10, 0))
        self.ctx = ctk.CTkOptionMenu(self, values=CONTEXT_CHOICES, width=140)
        self.ctx.set(str(settings.context_tokens) if str(settings.context_tokens) in CONTEXT_CHOICES else "4096")
        self.ctx.pack(anchor="w", pady=(4, 0))
        muted(self, tr.t("set.context_hint"), font=theme.font(12)).pack(anchor="w")
        self.validate_btn = primary_button(self, tr.t("set.validate_model"), self.validate, width=220)
        self.validate_btn.pack(anchor="w", pady=(14, 4))
        self.bar = ctk.CTkProgressBar(self, mode="indeterminate", width=300)
        self.result = status_line(self); self.result.pack(anchor="w")
        self.refresh_models(silent=True)

    # ---- validation state (derived: valid only for the exact url/model/context that was tested) -------
    @staticmethod
    def _stamp_of(url: str, model: str, ctx: str) -> tuple:
        return (url.strip().rstrip("/"), model.strip(), ctx)

    def _stamp(self) -> tuple:
        return self._stamp_of(self.url.get(), self.model_name(), self.ctx.get())

    @property
    def validated(self) -> bool:
        return self._validated_for is not None and self._validated_for == self._stamp()

    # ---- values ---------------------------------------------------------------
    def model_name(self) -> str:
        return self.model.get().split(_SEP)[0].strip()

    def apply(self, s: Settings) -> None:
        s.ollama_url = self.url.get().strip()
        s.ollama_model = self.model_name()
        s.context_tokens = int(self.ctx.get())

    def _client(self) -> OllamaClient:
        return OllamaClient(self.url.get().strip(), self.model_name(), int(self.ctx.get()))

    # ---- actions ------------------------------------------------------------------
    def refresh_models(self, silent: bool = False) -> None:
        client = self._client()

        def done(models, err):
            if err:
                if not silent:
                    set_status(self.result, describe_error(self.tr, err), "error")
                return
            self.model.configure(values=[f"{m.name}{_SEP}{m.size_label}" for m in models] or [""])
            if not silent:
                set_status(self.result, self.tr.t("set.models_found", n=len(models)), "ok")
        run_async(self, client.list_models, done)

    def validate(self) -> None:
        client = self._client()
        set_status(self.result, self.tr.t("set.validating"))
        self.validate_btn.configure(state="disabled")
        self.bar.pack(anchor="w", pady=4); self.bar.start()

        def done(max_ctx, err):
            self.bar.stop(); self.bar.pack_forget()
            self.validate_btn.configure(state="normal")
            if err:
                self._validated_for = None
                text = describe_error(self.tr, err)
                if isinstance(err, OllamaError) and err.code in ("memory", "model_missing"):
                    text += "\n" + self._suggest()
                set_status(self.result, text, "error")
                return
            self.settings.validated_model = self.model_name()
            chosen = int(self.ctx.get())
            if max_ctx and chosen > max_ctx:
                self.ctx.set(min(CONTEXT_CHOICES, key=lambda c: abs(int(c) - max_ctx)))
                self._validated_for = self._stamp()
                set_status(self.result, self.tr.t("set.model_ok_capped", max=max_ctx), "warn")
            else:
                self._validated_for = self._stamp()
                set_status(self.result, self.tr.t("set.model_ok", ctx=chosen, max=max_ctx or "?"), "ok")
        run_async(self, client.preflight, done)

    def _suggest(self) -> str:
        try:
            names = [m.name for m in self._client().list_models()][:3]
        except NotifierError:
            names = []
        return self.tr.t("set.suggest", models=", ".join(names)) if names else self.tr.t("set.suggest_pull")


class TelegramPanel(ctk.CTkFrame):
    """Bot token validation + chat-id detection + test message."""

    def __init__(self, master, tr: Translator, settings: Settings) -> None:
        super().__init__(master, fg_color="transparent")
        self.tr = tr
        self.bot_username = ""
        self._detecting = False
        self._seen = 0
        self._validated_token = settings.bot_token if settings.bot_token and settings.default_chat else ""
        self.token = labeled_entry(self, tr.t("set.token"), settings.bot_token, tr.t("set.token_hint"), show="•")
        self.show = ctk.CTkSwitch(self, text=tr.t("set.show_token"),
                                  command=lambda: self.token.configure(show="" if self.show.get() else "•"))
        self.show.pack(anchor="w", pady=(6, 0))
        self.bot_btn = primary_button(self, tr.t("set.validate_bot"), self.validate_bot, width=220)
        self.bot_btn.pack(anchor="w", pady=(10, 4))
        self.bot_status = status_line(self); self.bot_status.pack(anchor="w")

        self.chat = labeled_entry(self, tr.t("set.chat_id"), settings.default_chat, tr.t("set.chat_hint"), width=260)
        row = ctk.CTkFrame(self, fg_color="transparent"); row.pack(anchor="w", pady=(8, 0))
        self.detect_btn = secondary_button(row, tr.t("set.detect_chat"), self.detect, width=190)
        self.detect_btn.pack(side="left")
        secondary_button(row, tr.t("set.send_test"), self.send_test, width=190).pack(side="left", padx=8)
        self.chat_status = status_line(self); self.chat_status.pack(anchor="w", pady=(4, 0))

    @property
    def validated(self) -> bool:
        return bool(self._validated_token) and self._validated_token == self.token.get().strip()

    def apply(self, s: Settings) -> None:
        s.bot_token = self.token.get().strip()
        s.default_chat = self.chat.get().strip()

    def validate_bot(self) -> None:
        client = TelegramClient(self.token.get())
        set_status(self.bot_status, self.tr.t("set.testing"))

        def done(name, err):
            self._validated_token = client.token if err is None else ""
            if not err:
                self.bot_username = name
            set_status(self.bot_status, self.tr.t("set.ok_telegram", bot=name) if not err
                       else describe_error(self.tr, err), "ok" if not err else "error")
        run_async(self, client.check, done)

    DETECT_SECONDS = 90

    def detect(self) -> None:
        """Waits (up to 90 s) for the user to message the bot, polling getUpdates with a live countdown."""
        if getattr(self, "_detecting", False):
            self._detecting = False                      # second click = cancel
            set_status(self.chat_status, self.tr.t("set.detect_cancelled"), "warn")
            self.detect_btn.configure(text=self.tr.t("set.detect_chat"))
            return
        client = TelegramClient(self.token.get())
        if not client.token:
            set_status(self.chat_status, self.tr.t("tg.err.unauthorized"), "error")
            return
        self._detecting = True
        self.detect_btn.configure(text=self.tr.t("set.detect_cancel"))
        deadline = time.monotonic() + self.DETECT_SECONDS
        bot = f"@{self.bot_username}" if self.bot_username else self.tr.t("set.your_bot")

        def finish() -> None:
            self._detecting = False
            self.detect_btn.configure(text=self.tr.t("set.detect_chat"))

        def attempt() -> None:
            if not self._detecting or not self.winfo_exists():
                return
            left = int(deadline - time.monotonic())
            if left <= 0:
                finish()
                self._explain_no_chat(client, bot)
                return
            seen = getattr(self, "_seen", 0)
            set_status(self.chat_status, self.tr.t("set.detect_waiting", bot=bot, s=left)
                       + "\n" + self.tr.t("set.detect_seen", n=seen))

            def done(result, err):
                if not self._detecting:
                    return
                chats, self._seen = result if result else ([], 0)
                if err:
                    finish()
                    set_status(self.chat_status, describe_error(self.tr, err), "error")
                elif chats:
                    finish()
                    chat_id, name = chats[-1]
                    self.chat.delete(0, "end"); self.chat.insert(0, chat_id)
                    set_status(self.chat_status, self.tr.t("set.detect_ok", id=chat_id, name=name or "-"), "ok")
                else:
                    self.after(2000, attempt)
            run_async(self, client.detect_chats, done)
        attempt()

    def _explain_no_chat(self, client: TelegramClient, bot: str) -> None:
        """Timed out: find out *why* (webhook? other consumer?) and tell the user what to try."""
        set_status(self.chat_status, self.tr.t("set.detect_none", bot=bot), "warn")

        def done(url, err):
            if url:
                set_status(self.chat_status, self.tr.t("tg.err.webhook"), "error")
        run_async(self, client.webhook_url, done)

    def send_test(self) -> None:
        client, chat = TelegramClient(self.token.get()), self.chat.get().strip()
        if not chat:
            set_status(self.chat_status, self.tr.t("set.chat_missing"), "warn")
            return
        if client.token and chat == client.bot_id:       # classic mistake: pasted the bot's own id
            set_status(self.chat_status, self.tr.t("tg.err.to_bot"), "error")
            return
        set_status(self.chat_status, self.tr.t("set.testing"))
        run_async(self, lambda: client.send(chat, self.tr.t("set.test_message")),
                  lambda _r, err: set_status(self.chat_status,
                                             self.tr.t("set.test_sent") if not err else describe_error(self.tr, err),
                                             "ok" if not err else "error"))
