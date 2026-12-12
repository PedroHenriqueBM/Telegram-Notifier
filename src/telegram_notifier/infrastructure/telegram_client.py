"""Telegram Bot API client (sendMessage / getMe)."""
from __future__ import annotations

from typing import Protocol

from ..domain.errors import TelegramError
from .http import HttpError, request_json

MAX_LEN = 4096


class Notifier(Protocol):
    def send(self, chat_id: str, text: str) -> None: ...


class TelegramClient:
    API = "https://api.telegram.org"

    def __init__(self, token: str) -> None:
        self.token = token.strip()

    def _url(self, method: str) -> str:
        return f"{self.API}/bot{self.token}/{method}"

    @property
    def bot_id(self) -> str:
        """The numeric id embedded in the token (it identifies the BOT, never a person)."""
        return self.token.split(":", 1)[0]

    def check(self) -> str:
        """Validate the token; returns the bot username."""
        if not self.token:
            raise TelegramError("empty token", "unauthorized")
        try:
            data = request_json(self._url("getMe"), timeout=15)
        except HttpError as exc:
            raise self._classify(exc) from exc
        return data.get("result", {}).get("username", "?")

    def webhook_url(self) -> str:
        """Non-empty when a webhook is set (then getUpdates can never see messages)."""
        try:
            data = request_json(self._url("getWebhookInfo"), timeout=15)
        except HttpError as exc:
            raise self._classify(exc) from exc
        return (data.get("result") or {}).get("url", "")

    def detect_chats(self) -> tuple[list[tuple[str, str]], int]:
        """Chats that recently messaged the bot -> ([(chat_id, name)], number of updates seen)."""
        if not self.token:
            raise TelegramError("empty token", "unauthorized")
        try:
            data = request_json(self._url("getUpdates"), timeout=15)
        except HttpError as exc:
            raise self._classify(exc) from exc
        found: dict[str, str] = {}
        updates = data.get("result", [])
        for upd in updates:
            msg = upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member") or {}
            chat = msg.get("chat") or {}
            if "id" in chat:
                name = chat.get("username") or chat.get("title") or chat.get("first_name") or ""
                found[str(chat["id"])] = name
        return list(found.items()), len(updates)

    def send(self, chat_id: str, text: str) -> None:
        if not self.token:
            raise TelegramError("empty token", "unauthorized")
        for chunk in split_message(text):
            try:
                request_json(self._url("sendMessage"),
                             {"chat_id": chat_id, "text": chunk}, timeout=20)
            except HttpError as exc:
                raise self._classify(exc) from exc

    def _classify(self, exc: HttpError) -> TelegramError:
        msg = self._scrub(str(exc))
        low = msg.lower()
        if exc.status is None:
            code = "unreachable"
        elif exc.status in (401, 404) or "unauthorized" in low:
            code = "unauthorized"
        elif "can't send messages to bots" in low or "cannot send messages to bots" in low:
            code = "to_bot"
        elif "webhook" in low and "getupdates" in low:
            code = "webhook"
        elif "chat not found" in low:
            code = "chat_not_found"
        elif "can't initiate" in low or "cannot initiate" in low:
            code = "cannot_initiate"
        elif "blocked" in low or "kicked" in low:
            code = "blocked"
        else:
            code = "http"
        return TelegramError(msg, code)

    def _scrub(self, message: str) -> str:
        return message.replace(self.token, "***") if self.token else message


def split_message(text: str, limit: int = MAX_LEN) -> list[str]:
    """Split on line boundaries so every chunk respects Telegram's size limit."""
    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) > limit:
            chunks.append(current)
            current = ""
        current += line
    if current.strip():
        chunks.append(current)
    return chunks or [""]
